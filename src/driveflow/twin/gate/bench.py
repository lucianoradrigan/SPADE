"""What the bench can measure, how it absorbs the braking energy, and what each missing part blocks (Gate 4). The file is
``configs/motor_twin/bench/sensors.yaml``; while it is a TEMPLATE none of its checks can pass."""

from __future__ import annotations

from pathlib import Path

import yaml

from driveflow.twin.profile import REPO_ROOT

SENSORS = REPO_ROOT / "configs" / "motor_twin" / "bench" / "sensors.yaml"
SCHEMA = "spade.motor_twin.bench_sensors/2"
NAMES = ("phase_current", "voltage", "accelerometer_triaxial", "rotor_position", "temperature")
FIELDS = ("model", "range", "bandwidth_hz", "channel")
RESISTOR = ("activation_v", "resistance_ohm", "power_w")
MEASURES = {"voltage": (None, "bus", "phase", "bus and phase"), "temperature": (None, "winding", "housing")}


class BenchError(ValueError):
    pass


def load(path=None) -> dict:
    path = Path(path or SENSORS)
    try:
        d = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise BenchError(f"{path.name} cannot be read: {exc}") from None
    if not isinstance(d, dict) or d.get("schema") != SCHEMA or d.get("status") not in ("TEMPLATE", "BENCH"):
        raise BenchError(f"{path.name}: wrong schema or status")
    if set(d.get("sensors") or {}) != set(NAMES):
        raise BenchError(f"{path.name}: the sensors must be {', '.join(NAMES)}")
    for name, s in d["sensors"].items():
        if s.get("state") not in ("declared", "not_declared") or (s["state"] == "declared") != bool(s.get("source")):
            raise BenchError(f"{name}: a declared sensor names who declared it, and only a declared one does")
        if s["state"] == "not_declared" and any(s.get(f) is not None for f in FIELDS):
            raise BenchError(f"{name}: it has data but it is not declared")
    for name, allowed in MEASURES.items():
        if d["sensors"][name].get("measures") not in allowed:
            raise BenchError(f"{name}: `measures` must be one of {', '.join(a for a in allowed if a)}, or null")
    _supply(d.get("supply"))
    n = d["sensors"]["rotor_position"].get("counts_per_turn")
    if n is not None and (isinstance(n, bool) or not isinstance(n, int) or n < 4):
        raise BenchError(f"rotor_position: counts_per_turn must be a whole number of at least 4, got {n!r}")
    return d


def _positive(name: str, x) -> None:
    if x is not None and (isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 < x < float("inf")):
        raise BenchError(f"{name} must be a positive number or null, got {x!r}")


def _supply(s) -> None:
    b = (s or {}).get("braking_resistor")
    if not isinstance(b, dict) or s.get("absorbs_energy") not in (None, True, False):
        raise BenchError("supply: it needs `absorbs_energy` (true, false or null) and a `braking_resistor`")
    if b.get("state") not in ("declared", "not_declared") or (b["state"] == "declared") != bool(b.get("source")):
        raise BenchError("braking_resistor: a declared part names who declared it, and only a declared one does")
    if b["state"] == "not_declared" and any(b.get(f) is not None for f in RESISTOR):
        raise BenchError("braking_resistor: it has data but it is not declared")
    _positive("bus_capacitance_f", s.get("bus_capacitance_f"))
    for f in (*RESISTOR, "acts_below_overvoltage_pct"):
        _positive(f"braking_resistor.{f}", b.get(f))


def encoder_counts(path=None) -> int:
    """Counts per turn of the bench's encoder. While it is not known nothing is assumed: it raises."""
    n = load(path)["sensors"]["rotor_position"].get("counts_per_turn")
    if n is None:
        raise BenchError("the encoder of the bench is not chosen: counts_per_turn is null in sensors.yaml")
    return n


def missing(d: dict, name: str) -> list[str]:
    """What is still unknown of a sensor. Empty only for a complete one in a BENCH file."""
    s = d["sensors"][name]
    if s["state"] != "declared":
        return ["not declared"]
    out = [f.replace("_hz", "") for f in FIELDS if s.get(f) is None]
    if name == "voltage" and s.get("measures") not in ("bus", "bus and phase"):
        out.insert(0, "whether it measures the bus (mandatory) or only a phase" if s.get("measures") is None else "the bus voltage")
    if name == "temperature" and s.get("measures") != "winding":
        out.insert(0, "whether it measures the winding or the housing" if s.get("measures") is None else "the winding temperature: it measures the housing, which is colder, and the trip limit is the one of the winding")
    if name == "rotor_position" and s.get("counts_per_turn") is None:
        out.insert(0, "counts per turn")
    return out + (["the file is a TEMPLATE"] if d["status"] != "BENCH" else [])


def rows(path=None) -> list[tuple[str, str, str, str, bool]]:
    """(check id, text, value, limit, complete) of every sensor the controller or its protections need."""
    text = {"G4-current": ("phase_current", "phase currents: current loop, overcurrent and open phase"),
            "G4-voltage": ("voltage", "bus voltage: modulation, over- and undervoltage, braking limit"),
            "G4-position": ("rotor_position", "rotor position: the FOC does not work without it"),
            "G4-temperature": ("temperature", "temperature: overtemperature protection")}
    try:
        d = load(path)
    except BenchError as exc:
        return [(k, t, str(exc), "declared and complete", False) for k, (_, t) in text.items()]
    absent = {"rotor_position": "not declared: it needs an encoder, a resolver or a sensorless estimator, and SPADE has no estimator",
              "temperature": "protection not available: no temperature sensor is declared"}
    out = []
    for cid, (name, t) in text.items():
        gaps, s = missing(d, name), d["sensors"][name]
        kind = f": {s['type']}" if s.get("type") else ""
        value = absent.get(name, "not declared") if s["state"] != "declared" else (f"declared{kind} ({s['source']}); not known: {', '.join(gaps)}" if gaps else f"{s['model']}, {s['channel']}")
        if name == "temperature" and gaps and s["state"] == "declared":
            value = "protection not available yet: " + value
        out.append((cid, t, value, "declared and complete", not gaps))
    return out


def bus_row(v_brake_lo: float, path=None) -> tuple[str, str, bool]:
    """(value, limit, complete) of the supply. ``v_brake_lo`` is where the controller of the artifact starts to limit the
    braking torque: the resistor must act below it, or the drive loses its holding torque first (S-27)."""
    limit = f"absorbs the braking energy, or a braking resistor that acts under {v_brake_lo:.0f} V; capacitance known"
    try:
        d = load(path)
    except BenchError as exc:
        return str(exc), limit, False
    s, b = d["supply"], d["supply"]["braking_resistor"]
    gaps = [] if s.get("bus_capacitance_f") else ["bus capacitance"]
    if s.get("absorbs_energy") is not True:
        if b["state"] != "declared":
            gaps.append("whether the supply absorbs energy" if s.get("absorbs_energy") is None else "a braking resistor: the supply absorbs nothing")
        else:
            gaps += [text for f, text in zip(RESISTOR, ("activation voltage", "resistance", "power")) if b.get(f) is None]
            if b.get("activation_v") is not None and b["activation_v"] >= v_brake_lo:
                gaps.append(f"a lower activation voltage: {b['activation_v']:g} V is not under {v_brake_lo:.0f} V")
    if d["status"] != "BENCH":
        gaps.append("the file is a TEMPLATE")
    head = f"braking resistor declared ({b['source']})" if b["state"] == "declared" else ("the supply absorbs energy" if s.get("absorbs_energy") else "not declared")
    return head + (f"; not known: {', '.join(gaps)}" if gaps else ""), limit, not gaps


def alignment_row(path=None) -> tuple[str, str] | None:
    """(value, limit) when the position comes from an incremental encoder: at power-on it does not know the angle."""
    try:
        kind = load(path)["sensors"]["rotor_position"].get("type") or ""
    except BenchError:
        return None
    return ("not implemented: the dry-run project does not read the index and has no alignment procedure; the twin starts with the angle known", "implemented and tested on the board") if "incremental" in kind else None
