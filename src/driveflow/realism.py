"""Are these values like those of a real machine or converter? Warnings and suggestions, never a refusal.

Two kinds of rule, both in ``configs/realistic_values.yaml`` with their sources: one value against its usual range, and a
combination of values that is unusual even when each one looks normal (the voltage lost in the winding, the speed that the
supply allows, the ripple of an inductor). Every rule is a number computed here and compared with a range; no language
model takes part, so the numbers of a warning are always the ones of the configuration.

    check("dc_motor", params) -> Report      # falsy: nothing unusual

Each finding says which quantity is unusual and its usual range. The report adds one set of usual values: they are found
one after another, each with the previous ones applied, so accepting all of them leaves nothing to warn about (tested).
"""

from __future__ import annotations

import dataclasses
import functools
import math
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parents[2] / "configs" / "realistic_values.yaml"
LANGS = ("en", "es")
RPM = 30 / math.pi


@dataclasses.dataclass(frozen=True)
class Finding:
    rule: str
    level: str                 # "unusual", or "unrealistic" when it is far outside the range
    fields: tuple              # the values that take part
    value: float               # the quantity of the rule, in its unit
    usual: tuple               # (low, high); None = no bound on that side
    unit: str
    sources: tuple


@dataclasses.dataclass(frozen=True)
class Report:
    findings: tuple            # empty: nothing unusual
    suggested: dict            # field -> value (SI): accepting all of them leaves no finding

    def __bool__(self) -> bool:
        return bool(self.findings)


@functools.lru_cache(maxsize=2)
def rules(path: Path = CONFIG) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


# -- the quantities. Each one takes the parameters in SI units and returns None when it cannot be computed.
def _dc_power(p):
    return p["u_n"] * p["i_n"]


def _dc_reach(p):
    current = p.get("load_torque", 0.0) / p["psi_e"]
    return 100 * (p["psi_e"] * p["omega_ref"] + p["r_a"] * current) / p["supply"] if p.get("omega_ref") else None


def _pm_volts(p):
    return p["supply"] / math.sqrt(3)              # the largest phase voltage (peak) that this DC link gives without overmodulation


def _buck_ripple(p):
    d = p["vout"] / p["vin"]
    return (p["vin"] - p["vout"]) * d / (p["l"] * p["f_sw"]) if 0 < d < 1 else None


def _buck_load(p):
    return min(p["r"], p.get("r_step") or p["r"])


QUANTITIES = {
    "dc_motor": {
        "emf_share": lambda p: 100 * p["psi_e"] * p["omega_n"] / p["u_n"],
        "torque_per_ampere": lambda p: 100 * p["torque_n"] / (p["psi_e"] * p["i_n"]),
        "resistance_drop": lambda p: 100 * p["r_a"] * p["i_n"] / p["u_n"],
        "electrical_time_constant": lambda p: 1e3 * p["l_a"] / p["r_a"],
        "mechanical_time_constant": lambda p: 1e3 * p["j_rotor"] * p["r_a"] / p["psi_e"] ** 2,
        "supply_ratio": lambda p: 100 * p["supply"] / p["u_n"],
        "load_share": lambda p: 100 * p["load_torque"] / p["torque_n"] if p.get("load_torque") else None,
        "torque_ref_share": lambda p: 100 * p["torque_ref"] / p["torque_n"] if p.get("torque_ref") else None,
        "speed_reach": _dc_reach,
    },
    "buck": {
        "duty": lambda p: 100 * p["vout"] / p["vin"],
        "current_share": lambda p: 100 * p["vout"] / p["r"] / p["i_max"],
        "step_current_share": lambda p: 100 * p["vout"] / p["r_step"] / p["i_max"] if p.get("r_step") else None,
        "ripple_current": lambda p: None if _buck_ripple(p) is None else 100 * _buck_ripple(p) / p["i_max"],
        "ripple_voltage": lambda p: None if _buck_ripple(p) is None else 100 * _buck_ripple(p) / (8 * p["c"] * p["f_sw"]) / p["vout"],
        "resonance_ratio": lambda p: p["f_sw"] * 2 * math.pi * math.sqrt(p["l"] * p["c"]),
        "inductor_loss": lambda p: 100 * p["r_l"] / _buck_load(p) if p["r_l"] else None,
    },
    "vsc": {
        "grid_frequency": lambda p: abs(p["omega"]) / (2 * math.pi),
        "modulation": lambda p: 100 * p["v_ref"] / (p["v_dc"] / math.sqrt(3)),
    },
    "pmsm": {
        "pole_pairs": lambda p: p["p"],
        "no_load_speed": lambda p: RPM * _pm_volts(p) / (p["p"] * p["psi_p"]),
        "resistance_share": lambda p: 100 * p["r_s"] * p["psi_p"] / p["l_d"] / _pm_volts(p),
        "electrical_time_constant": lambda p: 1e3 * p["l_d"] / p["r_s"],
        "saliency": lambda p: p["l_q"] / p["l_d"],
        "size": lambda p: 1.5e-3 * _pm_volts(p) * p["psi_p"] / p["l_d"],
        "mechanical_time_constant": lambda p: 1e3 * p["j_rotor"] * p["r_s"] / (1.5 * (p["p"] * p["psi_p"]) ** 2),
    },
    "ac_drive": {"switching_frequency": lambda p: p.get("switching_khz")},
}


def quantity(plant: str, name: str, p: dict) -> float | None:
    try:
        v = QUANTITIES[plant][name](p)
        return float(v) if v is not None and math.isfinite(v) else None
    except (KeyError, TypeError, ZeroDivisionError, ValueError, OverflowError):
        return None


def _band(rule: dict, plant: str, p: dict) -> dict:
    """The range that applies: some ranges depend on the size of the machine (rated volts times amperes)."""
    if "bands" not in rule:
        return rule
    size = _dc_power(p) if p.get("u_n") and p.get("i_n") else math.inf
    return next((b for b in rule["bands"] if size < b.get("below_va", math.inf)), rule["bands"][-1])


def _level(value: float, band: dict) -> str | None:
    lo, hi = band.get("warn", band["usual"])
    if (lo is None or value >= lo) and (hi is None or value <= hi):
        return None
    above = hi is not None and value > hi
    far = band.get("far", 3.0)
    far = far[1 if above else 0] if isinstance(far, list) else far
    beyond = value / hi if above else (lo / value if value > 0 else math.inf)
    return "unrealistic" if beyond >= far else "unusual"


def nice(x: float, up: bool | None = None) -> float:
    """Two significant digits: a suggestion, not a design. ``up`` rounds away from the forbidden side."""
    if x == 0 or not math.isfinite(x):
        return x
    k = 1 - math.floor(math.log10(abs(x)))
    y = x * 10.0**k
    return round((round(y) if up is None else math.ceil(y - 1e-9) if up else math.floor(y + 1e-9)) / 10.0**k, max(k, 0) + 1)


def _solve(plant: str, name: str, field: str, p: dict, target: float) -> float | None:
    """The value of ``field`` that gives ``target``: bisection in logarithm (every quantity is monotonic in its field)."""
    x0 = p.get(field) or 1.0
    lo, hi = math.log(abs(x0)) - 25, math.log(abs(x0)) + 25
    f = lambda z: quantity(plant, name, {**p, field: math.exp(z)})  # noqa: E731
    a, b = f(lo), f(hi)
    if a is None or b is None or (a - target) * (b - target) > 0:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        v = f(mid)
        if v is None:
            return None
        if (v - target) * (a - target) > 0:
            lo = mid
        else:
            hi = mid
    return math.exp((lo + hi) / 2)


def _field(plant: str, rule: dict, p: dict, touched: set) -> str:
    """Which value to change when several could be: the one furthest from the stock plant, among those not suggested yet."""
    options = [rule["field"]] if isinstance(rule["field"], str) else [f for f in rule["field"] if p.get(f)]
    options = [f for f in options if f not in touched] or options
    ref = rules().get("reference", {}).get(plant, {})
    return max(options, key=lambda f: abs(math.log(p[f] / ref[f])) if len(options) > 1 and ref.get(f) and p[f] > 0 else 0.0)


def _suggest(plant: str, name: str, field: str, rule: dict, band: dict, value: float, p: dict) -> float | None:
    if "suggest" in rule:
        return float(rule["suggest"])
    lo, hi = band["usual"]
    # the middle of the usual range (geometric), so the other values still fit; the limit itself when there is only one
    target = rule.get("target") or (math.sqrt(lo * hi) if lo and hi else hi if hi is not None else lo)
    x = _solve(plant, name, field, p, target)
    if x is None:
        return None
    if rule.get("integer"):
        return float(max(round(x), 1))
    for candidate in (nice(x), nice(x, True), nice(x, False)):       # the rounded value must be inside the range
        v = quantity(plant, name, {**p, field: candidate})
        if v is not None and (lo is None or v >= lo * (1 - 1e-9)) and (hi is None or v <= hi * (1 + 1e-9)):
            return candidate
    return x


def check(plant: str, params: dict) -> Report:
    """What is unusual in ``params`` (SI units), and one coherent set of usual values for it."""
    table = rules()["plants"].get(plant, {})
    found, fixed, touched = [], dict(params), set()
    for name, rule in table.items():
        before, after = quantity(plant, name, params), quantity(plant, name, fixed)
        band = _band(rule, plant, params)
        first = _level(before, band) if before is not None else None
        second = _level(after, band) if after is not None else None
        if first:
            found.append((name, rule, band, before, first))
        if second and "field" in rule:       # a rule about a result has no value to change: its text says what to do
            field = _field(plant, rule, fixed, touched)
            x = _suggest(plant, name, field, rule, band, after, fixed)
            if x is not None:
                fixed[field] = x
                touched.add(field)
    if not found:
        return Report((), {})
    ref = {k: v for k, v in rules().get("reference", {}).get(plant, {}).items() if params.get(k) is not None}
    for fallback in (touched, set(ref)):          # the suggestions contradict each other: the values of the stock plant instead
        if not _violations(plant, fixed):
            break
        fixed = {**params, **{k: ref[k] for k in fallback if k in ref}}
    changed = {k: v for k, v in fixed.items() if v != params.get(k)}
    return Report(tuple(Finding(rule=n, level=lv, fields=tuple(r["fields"]), value=v, usual=tuple(bd["usual"]), unit=r["unit"], sources=tuple(r["sources"]))
                        for n, r, bd, v, lv in found), changed)


def _violations(plant: str, p: dict) -> list:
    out = []
    for name, rule in rules()["plants"].get(plant, {}).items():
        v = quantity(plant, name, p) if "field" in rule else None
        if v is not None and _level(v, _band(rule, plant, p)):
            out.append(name)
    return out


# -- words
def number(x: float) -> str:
    if x and (abs(x) >= 1e7 or abs(x) < 1e-6):
        return f"{x:.2g}"
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:.3g}" if abs(x) >= 1e-3 or x == 0 else f"{x:.8f}".rstrip("0")


def usual_text(f: Finding, lang: str = "en") -> str:
    (lo, hi), u = f.usual, f" {f.unit}" if f.unit else ""
    if lo is None:
        return {"en": f"up to {number(hi)}{u}", "es": f"hasta {number(hi)}{u}"}[lang]
    if hi is None:
        return {"en": f"{number(lo)}{u} or more", "es": f"{number(lo)}{u} o más"}[lang]
    return {"en": f"{number(lo)} to {number(hi)}{u}", "es": f"{number(lo)} a {number(hi)}{u}"}[lang]


def show(plant: str, field: str, x: float) -> str:
    fd = rules()["fields"][plant][field]
    return f"{number(x * fd.get('scale', 1))}{' ' + fd['unit'] if fd.get('unit') else ''}"


def describe(plant: str, report: Report, params: dict, lang: str = "en") -> dict:
    """The words of a report: what is unusual, why, the usual range and the values suggested. All of them come from the
    configuration and from the numbers computed here."""
    lang = lang if lang in LANGS else "en"
    cfg = rules()
    items, sources = [], {}
    for f in report.findings:
        r = cfg["plants"][plant][f.rule]
        items.append({"rule": f.rule, "level": f.level, "what": f"{r['label'][lang]}: {number(f.value)}{' ' + f.unit if f.unit else ''}",
                      "usual": usual_text(f, lang), "why": r["why"][lang]})
        sources.update({s: cfg["sources"][s] for s in f.sources})
    return {"items": items, "sources": [{"text": s["text"], "url": s.get("url")} for s in sources.values()],
            "suggested": [{"field": k, "label": cfg["fields"][plant][k]["label"][lang], "current": show(plant, k, params.get(k) or 0.0), "suggested": show(plant, k, v)}
                          for k, v in report.suggested.items()]}


# -- a simulation request (the keywords of Scenario), for the assistant's proposals and the examples
_PLANT = {"dc_perm_ex_v1": "dc_motor", "dc_perm_ex_v2": "dc_motor", "dc_pmg132_v1": "dc_motor", "dc_pmg132_v2": "dc_motor", "pmsm_v1": "pmsm", "buck_v1": "buck", "vsc_dpc_v1": "vsc"}


def from_condition(plant_config_id: str, kw: dict) -> tuple[str, dict] | None:
    """(plant, values) of a simulation request, with the stock values where it gives none; None for a plant without rules."""
    plant = _PLANT.get(plant_config_id)
    if plant is None:
        return None
    if plant == "dc_motor":
        from driveflow.datagen.plant_catalog import describe_plant

        sm = describe_plant(plant_config_id)["stock_motor"]
        motor, n = {**sm["motor_parameter"], **(kw.get("motor_parameter_overrides") or {})}, {**sm["nominal_values"], **(kw.get("dc_nominal_overrides") or {})}
        p = {**{k: motor[k] for k in ("r_a", "l_a", "psi_e", "j_rotor")}, "u_n": n["u"], "i_n": n["i"], "omega_n": n["omega"], "torque_n": n["torque"],
             "supply": kw.get("dc_supply_v") or sm["supply_v"], "load_torque": kw.get("load_torque_nm") or 0.0}
        p.update({"torque_ref": kw["torque_ref_nm"]} if kw.get("torque_ref_nm") is not None else {"omega_ref": kw.get("omega_ref_rad_s")})
        return plant, p
    ref = dict(rules()["reference"][plant])
    if plant == "pmsm":
        mp = dict(kw.get("pmsm_motor_parameters") or {})
        return plant, {**ref, **{("supply" if k == "u_supply" else k): v for k, v in mp.items()}}
    if plant == "buck":
        from driveflow.sim.buck_system import TAU, BuckParams

        b = {**dataclasses.asdict(BuckParams()), **(kw.get("buck_parameter_overrides") or {})}
        return plant, {"vin": kw.get("buck_vin_v") or b["v_in_v"], "vout": kw.get("buck_vout_ref_v") or ref["vout"], "r": kw.get("load_resistance_ohm") or b["load_resistance_ohm"],
                       "r_step": kw.get("buck_load_step_ohm"), "l": b["l_h"], "c": b["c_f"], "r_l": b["r_l_ohm"], "i_max": b["i_max_a"], "f_sw": 1 / TAU}
    limited = kw.get("vsc_voltage_limit_v") is not None
    return plant, {"omega": kw.get("reference_omega_rad_s") or ref["omega"], "v_ref": None if limited else kw.get("reference_magnitude_v") or ref["v_ref"], "v_dc": 200.0}
