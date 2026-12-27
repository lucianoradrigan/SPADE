"""The go/no-go checks of an artifact. A check is ``pass`` only with evidence of *this* artifact and of the
present C sources; ``estimated`` and ``not_executed`` never count as ``pass``.

The limits come from the pre-registered criteria (docs/audit/motor_twin/criteria.md). Values are compared
here again: the ``pass`` flag of an evidence file is not trusted. SIMULATED."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from driveflow.twin.control.limits import safe_state
from driveflow.twin.export import artifact as art_mod
from driveflow.twin.gate import approval as approval_mod
from driveflow.twin.gate import bench, braking
from driveflow.twin.gate import evidence as ev
from driveflow.twin.gate.injections import INJECTIONS
from driveflow.twin.plant.twin_plant import BUS_CAPACITANCE_F, BUSES
from driveflow.twin.profile import REPO_ROOT, MotorProfile, ProfileError
from driveflow.twin.targets import levels

AUDIT = REPO_ROOT / "docs" / "audit" / "motor_twin"
STATUS = ("pass", "fail", "not_executed", "estimated")
TOPOLOGIES = ("T1", "T2", "T3")
SIMULATION = {"P1", "P2", "P3", "P4", "P5", "P6", "E1", "E2", "E3", "E4", "E5", "M1", "M2", "C1", "C2", "S1", "B1", "ART", "PROF"}  # decision D13; B1 since 2026-12-26
WORST_CYCLES_PER_MAC = 81.1       # measured on the C2000 with SPADE's classifiers (round document, H8)
CLOCK_HZ, PERIOD_S = 200e6, 1e-4
_OF = f"{ev.C_CONDITIONS:,} conditions of `{ev.C_PARTITION}`"
C1_TEXT, C1_LIMIT = f"C core against Python, same inputs, {_OF}", f"≤ {ev.C1_LIMITS[0]:.0e} in {100 * ev.C_SHARE:.0f} % and ≤ {ev.C1_LIMITS[1]:.1e} in 100 %"
C2_TEXT = f"closed loop, C against Python, encoder not quantized, {_OF}"
C2_LIMIT = f"i_q ≤ {ev.C2_IQ_LIMITS_PCT[0]:g} % in {100 * ev.C_SHARE:.0f} % and ≤ {ev.C2_IQ_LIMITS_PCT[1]:g} % in 100 %; ω ≤ {ev.C2_OMEGA_LIMIT_PCT:g} % in 100 %"


@dataclasses.dataclass
class Check:
    id: str
    gate: int
    text: str
    value: str
    limit: str
    status: str
    evidence: str = ""
    sha256: str = ""

    def __post_init__(self):
        if self.status not in STATUS:
            raise ValueError(f"bad status {self.status!r}")

    @property
    def simulation(self) -> bool:
        return self.id in SIMULATION or self.id == "B2"


def _ok(x: bool) -> str:
    return "pass" if x else "fail"


def _file(path: Path) -> tuple[str, str]:
    try:
        shown = path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        shown = path.name if path.parent.name != "evidence" else f"evidence/{path.name}"
    return shown, art_mod.sha256(path.read_bytes()) if path.is_file() else ""


def plant_checks(folder: Path = AUDIT) -> list[Check]:
    """Gate 0: the twin itself (P1–P6)."""
    out = []
    spec = [("P1", "mt1_plant", "twin against pmsm_v1 with RK45", lambda d: d["worst_nrms"], 1e-6, "NRMS"), ("P2", "mt1_plant", "RK4 against DOP853", lambda d: d["worst_nrms"], 1e-5, "NRMS"),
            ("P3", "mt1_plant", "energy balance", lambda d: max(d["relative_residual"].values()), 1e-3, "of the input energy"), ("P4", "mt2_effects", "thermal network against the analytic solution, uncalibrated", lambda d: max(d["relative_error"].values()), 1e-3, "relative"),
            ("P5", "mt2_effects", "abc model against dq; open-phase current", lambda d: (d["healthy_nrms"], d["open_phase_current_a"]), (1e-6, 1e-9), "NRMS; A"), ("P6", "mt2_effects", "same seed, same result", lambda d: d["sha256"], None, "")]
    for cid, name, text, get, lim, unit in spec:
        path = folder / f"{name}.json"
        shown, h = _file(path)
        try:
            v = get(json.loads(path.read_text(encoding="utf-8"))[cid])
        except (OSError, KeyError, ValueError, TypeError):
            out.append(Check(cid, 0, text, "—", "" if lim is None else str(lim), "not_executed", shown, h))
            continue
        if cid == "P6":
            out.append(Check(cid, 0, text, "identical hash" if len(v) > 1 and len(set(v)) == 1 else "different", "bit by bit", _ok(len(v) > 1 and len(set(v)) == 1), shown, h))
        elif cid == "P5":
            out.append(Check(cid, 0, text, f"{v[0]:.1e}; {v[1]:.1e}", f"{lim[0]:g}; {lim[1]:g} {unit}", _ok(v[0] <= lim[0] and v[1] <= lim[1]), shown, h))
        else:
            out.append(Check(cid, 0, text, f"{v:.1e}", f"{lim:g} {unit}", _ok(v <= lim), shown, h))
    return out


def _missing(art, name):
    d, why = ev.read(art, name)
    path = art["folder"] / "evidence" / f"{name}.json"
    return d, why, *_file(path)


def controller_checks(art: dict) -> list[Check]:
    """Gate 1 (E1–E5), on the evidence of the single run on ``test``, or on ``test_b`` for a controller tuned after it."""
    si, (d, why, shown, h) = art["profile"].si(), _missing(art, "gate1")
    text = {"E1": "divergences or NaN", "E2": "largest true current", "E3": "speed error in steady state", "E4": "i_q ripple", "E5": "winding temperature, uncalibrated"}
    if d is None or d.get("partition") not in ("test", "test_b") or d["evaluation"].get("conditions") != 2000:
        why = why or "the evidence is not a complete test partition"
        return [Check(k, 1, t, why, "", "not_executed", shown, h) for k, t in text.items()]
    e, n = d["evaluation"], 2000
    i_lim = 1.15 * si["i_max"]
    return [Check("E1", 1, text["E1"], f"{e['E1']['value']} of {n:,}", "0", _ok(e["E1"]["value"] == 0), shown, h),
            Check("E2", 1, text["E2"], f"{e['E2']['value']:.1f} A", f"{i_lim:.0f} A in 100 %", _ok(e["E2"]["value"] <= i_lim), shown, h),
            Check("E3", 1, text["E3"], f"{100 * e['E3']['value']:.2f} % inside max(2 %, 2 rad/s)", "≥ 99 %", _ok(0.99 <= e["E3"]["value"] <= 1), shown, h),
            Check("E4", 1, text["E4"], f"{100 * e['E4']['value']:.2f} % under 5 % of I_max", "≥ 99 %", _ok(0.99 <= e["E4"]["value"] <= 1), shown, h),
            Check("E5", 1, text["E5"], f"{e['E5']['value']:.0f} °C", f"{si['temp_limit']:.0f} °C in 100 %", _ok(e["E5"]["value"] <= si["temp_limit"]), shown, h)]


def code_checks(art: dict, topology: str, evidence: Path) -> list[Check]:
    """Gates 2 and 3: the code and its parity."""
    d, why, shown, h = _missing(art, "parity")
    macs = _macs(art["controller"])
    out = []
    if d is None:
        out += [Check(k, g, t, why, lim, "not_executed", shown, h) for k, g, t, lim in (("M1", 2, "malloc, free, printf or recursion", "none"), ("C1", 3, C1_TEXT, C1_LIMIT), ("C2", 3, C2_TEXT, C2_LIMIT))]
    else:
        bad = d["static"]["forbidden"] + d["static"]["recursion"]
        out.append(Check("M1", 2, "malloc, free, printf or recursion", ", ".join(bad) or "none", "none", _ok(not bad), shown, h))
        n = ev.C_CONDITIONS
        if not ev.present_definition(d):
            old = "measured with a definition used before 2026-12-27 or on other conditions"
            out += [Check("C1", 3, C1_TEXT, old, C1_LIMIT, "not_executed", shown, h), Check("C2", 3, C2_TEXT, old, C2_LIMIT, "not_executed", shown, h)]
        else:
            r, quantized = ev.judge(d), d.get("C2_quantized")
            seen = f"; with the quantized encoder, no limit: {quantized['i_q_rmse_pct_of_i_max']:.3f} %; {quantized['omega_rmse_pct_of_nominal']:.4f} %" if quantized else ""
            out += [Check("C1", 3, C1_TEXT, f"{r['C1'][1]} of {n:,} inside {ev.C1_LIMITS[0]:.0e}; worst {r['C1'][2]:.1e}", C1_LIMIT, _ok(r["C1"][0]), shown, h),
                    Check("C2", 3, C2_TEXT, f"i_q: {r['C2'][1]} of {n:,} inside {ev.C2_IQ_LIMITS_PCT[0]:g} %, worst {r['C2'][2]:.3f} %; ω worst {r['C2'][3]:.4f} %{seen}", C2_LIMIT, _ok(r["C2"][0]), shown, h)]
    out.insert(1, Check("M2", 2, "network inside the interrupt", f"{macs} MAC", "100 MAC", _ok(macs <= 100), "params.json", art["manifest"]["files"]["params.json"]))
    board = _board(art, "c2000", evidence)
    if board is None:
        out.insert(2, Check("M3", 2, "worst time measured on the C2000", "no board measurement of this artifact", "50 µs", "not_executed"))
        out.insert(3, Check("M3e", 2, "network time on the C2000, from 81.1 cycles per MAC; the FOC itself is not included", f"network {1e6 * macs * WORST_CYCLES_PER_MAC / CLOCK_HZ:.1f} µs + FOC unknown" if macs else "no network; FOC time unknown", "50 µs", "estimated", "round document 2026-12-26, H8"))
    else:
        us = 1e6 * board["max_cycles"] / CLOCK_HZ
        out.insert(2, Check("M3", 2, "worst time measured on the C2000", f"{us:.1f} µs", "50 µs", _ok(us <= 50.0), *_file(levels.evidence_path("c2000", "Board-measured", evidence))))
    if topology != "T1":
        path = levels.evidence_path("esp32s3", "Emulated", evidence)
        p = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        valid = p.get("params_sha256") == art["manifest"]["files"]["params.json"] and p.get("core_sha256") == art_mod.core_sha256()
        out.append(Check("C3", 3, "ESP32-S3 binary in QEMU against the PC, emulated firmware (QEMU)", f"{p['C3']:.1e}" if valid else "no evidence of this artifact", "1e-5 per unit", _ok(p["C3"] <= 1e-5) if valid else "not_executed", *_file(path)))
    s, why, shown, h = _missing(art, "sil")
    row = (s or {}).get("topologies", {}).get(topology)
    out.append(Check("SIL", 3, f"multirate software-in-the-loop, {topology}: steady speed inside the E3 limit and no trip", f"{row['worst_ratio']:.2f} of the limit, {row['trips']} trips in {row['conditions']} conditions" if row else why or "not run", "1; 0", _ok(row["worst_ratio"] <= 1 and row["trips"] == 0) if row else "not_executed", shown, h))
    for t in {"T1": (), "T2": ("esp32s3",), "T3": ("esp32s3", "rpi5")}[topology]:
        out.append(Check(f"B-{t}", 2, f"{levels.card(t)['name']}: measured on the board", f"level {levels.level(t, evidence)['level']}", "Board-measured", _ok(True) if levels.level(t, evidence)["level"] == "Board-measured" else "not_executed"))
    return out


def braking_checks(art: dict, bus: str, capacitance_f: float) -> list[Check]:
    """B1 always; B2 only for the chosen capacitance: a stiff bus absorbs everything and cannot fail it."""
    d, why, shown, h = _missing(art, "braking")
    limit = art["controller"]["limits"]["ramp_periods"] * PERIOD_S + braking.MARGIN_S
    t1, t2 = "link lost: time until the output is cut, inertia × 1 and × 10", f"braking to zero, one-quadrant bus of {1e3 * capacitance_f:g} mF (assumed)"
    b1 = (d or {}).get("B1")
    out = [Check("B1", 1, t1, f"worst {b1['worst_s']:.3f} s in {b1['runs']:,} runs" if b1 else why, f"{limit:.3f} s in 100 % of 4,000", _ok(0 < b1["worst_s"] <= limit + 1e-9 and b1["late"] == 0) if b1 and b1["runs"] >= 4000 else "not_executed", shown, h)]
    if bus == "one_quadrant":
        b2 = (d or {}).get("B2", {}).get(f"{1e3 * capacitance_f:g} mF")
        out.append(Check("B2", 1, t2, f"{b2['overvoltage_trips']} overvoltage trips in {b2['runs']:,} runs{_other_trips(b2)}" if b2 else why or "this capacitance was not run", "0 in 2,000", _ok(b2["overvoltage_trips"] == 0) if b2 and b2["runs"] >= 2000 else "not_executed", shown, h))
    return out


def _other_trips(b2: dict) -> str:
    """The criterion counts overvoltage only; what else stopped the drive must be visible next to it (S-27)."""
    n = sum(sum(c["other_trips"].values()) for c in b2.get("cells", ()))
    return f"; {n:,} runs with other trips (S-27)" if n else ""


def bus_text(bus: str, capacitance_f: float) -> str:
    if bus == "stiff":
        return "stiff: constant voltage that absorbs all the braking energy; B2 is not judged"
    return f"one-quadrant source with {1e3 * capacitance_f:g} mF (assumed): B2 is judged; the other closed-loop checks ran on the stiff bus"


def _macs(values: dict) -> int:
    n, total = 6, 0
    for units in values["net_width"][: values["net_layers"]]:
        total, n = total + n * units, units
    return total


def _board(art, target, evidence) -> dict | None:
    path = levels.evidence_path(target, "Board-measured", evidence)
    if not path.is_file():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    return d if d.get("params_sha256") == art["manifest"]["files"]["params.json"] and d.get("core_sha256") == art_mod.core_sha256() and "max_cycles" in d else None


def safety_checks(art: dict, profile: MotorProfile, approval_path=None, sensors=None) -> list[Check]:
    """Gate 4: protections, profile, safe state, build mode and approval."""
    out, (d, why, shown, h), (f, why_f, shown_f, h_f) = [], _missing(art, "trips"), _missing(art, "false_trips")
    if d is None or f is None:
        out.append(Check("S1", 4, "every trip provoked in the twin; no false trip", why or why_f, "100 %; 0", "not_executed", shown, h))
    else:
        rows = {r["name"]: r for r in d["injections"]}
        failed = [k for k in INJECTIONS if k not in rows or not _injection_ok(rows[k])]
        healthy = f["conditions"] >= 1000 and f["false_trips"] == 0
        out.append(Check("S1", 4, "every trip provoked in the twin; no false trip", f"{len(INJECTIONS) - len(failed)} of {len(INJECTIONS)} injections{' (' + ', '.join(failed) + ')' if failed else ''}; {f['false_trips']} false trips in {f['conditions']:,} healthy conditions",
                         "100 %; 0 in 1,000", _ok(not failed and healthy) if f["conditions"] >= 1000 or f["false_trips"] else "not_executed", shown, h))
    assumed = profile.assumed(electrical_only=True) if not profile.is_template else []
    out.append(Check("G4-electrical", 4, "no assumed electrical parameter", ", ".join(assumed) or "none", "none", _ok(not assumed) if not profile.is_template else "fail"))
    real = profile.status == "BENCH"
    out.append(Check("G4-motor", 4, "the profile is a real, measured motor", f"status {profile.status}", "status BENCH", "pass" if real else "not_executed"))
    if profile.is_template:
        out.append(Check("G4-safe-state", 4, "safe state after a trip", "the profile is empty", "", "fail"))
        return out
    s = safe_state(profile.si())
    lim = art["controller"]["limits"]
    agrees = bool(lim["safe_state_asc"]) == (s["state"] == "active_short_circuit")
    text = f"{s['state'].replace('_', ' ')}: back-EMF {s['emf_line_to_line_v']:.0f} V at top speed, bus {s['v_dc_v']:.0f} V" + ("" if s["state"] == "coast" else f"; short circuit {s['short_circuit_current_a']:.0f} A, up to {s['short_circuit_transient_a']:.0f} A")
    out.append(Check("G4-safe-state", 4, "safe state after a trip, computed from the back-EMF and the bus", text, "coast only under V_dc; short circuit under i_abs", _ok(s["ok"] and agrees), "params.json", art["manifest"]["files"]["params.json"]))
    si = profile.si()
    coherent = si["i_max"] < lim["i_trip"] <= si["i_abs"] and lim["omega_trip"] <= si["omega_max"] * (1 + 1e-9) and lim["temp_trip"] <= si["temp_limit"] and lim["v_dc_min"] < si["v_dc"] < lim["v_dc_max"]
    out.append(Check("G4-limits", 4, "trip limits inside the profile's own limits", f"{lim['i_trip']:.0f} A, {lim['v_dc_min']:.0f}–{lim['v_dc_max']:.0f} V, {lim['omega_trip']:.0f} rad/s, {lim['temp_trip']:.0f} °C", f"{si['i_abs']:.0f} A, {si['omega_max']:.0f} rad/s, {si['temp_limit']:.0f} °C", _ok(coherent), "params.json", art["manifest"]["files"]["params.json"]))
    out.append(Check("G4-build", 4, "build mode of the artifact", art["manifest"]["build_mode"], "DRY_RUN", _ok(art["manifest"]["build_mode"] == "DRY_RUN")))
    path = Path(sensors or bench.SENSORS)
    value, limit, done = bench.bus_row(lim["v_brake_lo"], path)
    out.append(Check("G4-bus", 4, "supply of the bench: where the braking energy goes", value, limit, "pass" if done else "not_executed", *_file(path)))
    out += [Check(cid, 4, text, value, lim, "pass" if done else "not_executed", *_file(path)) for cid, text, value, lim, done in bench.rows(path)]
    row = bench.alignment_row(path)
    if row:
        out.append(Check("G4-alignment", 4, "initial rotor angle with an incremental encoder: search of the index", row[0], row[1], "not_executed", *_file(path)))
    out.append(Check("G4-hardware", 4, "watchdog and hardware trip (comparator to trip zone) tested on the board", "configured in dryrun, not executed on the board", "tested", "not_executed", "src/driveflow/twin/targets/c2000/main_dryrun.c"))
    bad = approval_mod.check(approval_mod.read(approval_path), art["manifest"])
    out.append(Check("G4-approval", 4, "approval file of the responsible person", "; ".join(bad) or "valid", "valid", _ok(not bad) if approval_path and Path(approval_path).is_file() else "not_executed"))
    return out


def _injection_ok(r: dict) -> bool:
    timed = r["worst_electrical_periods"] <= 1.5 if r["limit_periods"] is None else 0 < r["worst_periods"] <= INJECTIONS[r["name"]].limit_periods
    return bool(r["n"] > 0 and r["all_disabled"] and r["latched"] and timed)


def run(artifact, topology: str = "T1", profile=None, approval_path=None, evidence: Path = levels.EVIDENCE, plant: Path = AUDIT,
        bus: str = "stiff", bus_capacitance_f: float = BUS_CAPACITANCE_F, sensors=None) -> dict:
    """All the checks and the two verdicts. Never raises for a bad artifact: that is a NO-GO."""
    if topology not in TOPOLOGIES:
        raise ValueError(f"topology must be one of {TOPOLOGIES}")
    if bus not in BUSES:
        raise ValueError(f"bus must be one of {BUSES}")
    checks, art, prof = plant_checks(plant), None, None
    try:
        art = art_mod.load(artifact)
        checks.append(Check("ART", 1, "artifact complete and equal to its hashes", art["manifest"]["id"], "every hash", "pass", "manifest.json"))
    except (art_mod.ArtifactError, ProfileError, KeyError, OSError, ValueError) as exc:
        checks.append(Check("ART", 1, "artifact complete and equal to its hashes", str(exc), "every hash", "fail"))
    try:
        prof = MotorProfile.load(profile) if profile else (art["profile"] if art else None)
    except (ProfileError, OSError, ValueError, KeyError) as exc:
        checks.append(Check("PROF", 4, "motor profile complete and the one of the artifact", str(exc), "complete", "fail"))
    if prof is not None:
        same = art is not None and prof.sha256 == art["manifest"]["profile"]["sha256"]
        value = "TEMPLATE: it has no values" if prof.is_template else (f"{prof.id}" if same else f"{prof.id} is not the profile of the artifact")
        checks.append(Check("PROF", 4, "motor profile complete and the one of the artifact", value, "complete, same hash", _ok(same and not prof.is_template)))
    if art is not None:
        checks += controller_checks(art) + code_checks(art, topology, evidence) + braking_checks(art, bus, bus_capacitance_f)
        checks += safety_checks(art, prof or art["profile"], approval_path, sensors)
    sim, bring = verdicts(checks)
    return {"schema": "spade.motor_twin.gate/1", "label": "SIMULATED", "topology": topology, "artifact": art["manifest"]["id"] if art else str(Path(artifact).name), "profile": prof.id if prof else None,
            "bus": {"option": bus, "capacitance_f": bus_capacitance_f if bus == "one_quadrant" else None, "text": bus_text(bus, bus_capacitance_f)},
            "core_sha256": art_mod.core_sha256(), "checks": [dataclasses.asdict(c) for c in sorted(checks, key=lambda c: c.gate)], "verdicts": {"simulation": sim, "bring_up": bring}}


def verdicts(checks: list[Check]) -> tuple[str, str]:
    """D13. Simulation: gates 0 and 1, M1, M2, C1, C2, S1 and B1, and B2 on a one-quadrant bus; it is the only one that can reach GO, and that
    GO is for simulation only. Bring-up: everything, and there is no GO for a real motor."""
    have = {c.id for c in checks if c.id in SIMULATION}
    sim = [c for c in checks if c.simulation]
    if any(c.status == "fail" for c in sim):
        a = "NO-GO"
    elif have != SIMULATION or any(c.status != "pass" for c in sim):
        a = "INCOMPLETE"
    else:
        a = "GO — SIMULATION ONLY"
    return a, "NO-GO" if any(c.status == "fail" for c in checks) else "INCOMPLETE"
