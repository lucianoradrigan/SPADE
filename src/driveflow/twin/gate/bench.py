"""What the bench can measure, and what each missing sensor blocks (Gate 4). The file is
``configs/motor_twin/bench/sensors.yaml``; while it is a TEMPLATE no sensor check can pass."""

from __future__ import annotations

from pathlib import Path

import yaml

from driveflow.twin.profile import REPO_ROOT

SENSORS = REPO_ROOT / "configs" / "motor_twin" / "bench" / "sensors.yaml"
SCHEMA = "spade.motor_twin.bench_sensors/1"
NAMES = ("phase_current", "voltage", "accelerometer_triaxial", "rotor_position", "winding_temperature")
FIELDS = ("model", "range", "bandwidth_hz", "channel")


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
    n = d["sensors"]["rotor_position"].get("counts_per_turn")
    if n is not None and (isinstance(n, bool) or not isinstance(n, int) or n < 4):
        raise BenchError(f"rotor_position: counts_per_turn must be a whole number of at least 4, got {n!r}")
    return d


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
    return out + (["the file is a TEMPLATE"] if d["status"] != "BENCH" else [])


def rows(path=None) -> list[tuple[str, str, str, str, bool]]:
    """(check id, text, value, limit, complete) of every sensor the controller or its protections need."""
    text = {"G4-current": ("phase_current", "phase currents: current loop, overcurrent and open phase"),
            "G4-voltage": ("voltage", "bus voltage: modulation, over- and undervoltage, braking limit"),
            "G4-position": ("rotor_position", "rotor position: the FOC does not work without it"),
            "G4-temperature": ("winding_temperature", "winding temperature: overtemperature protection")}
    try:
        d = load(path)
    except BenchError as exc:
        return [(k, t, str(exc), "declared and complete", False) for k, (_, t) in text.items()]
    absent = {"rotor_position": "not declared: it needs an encoder, a resolver or a sensorless estimator, and SPADE has no estimator",
              "winding_temperature": "protection not available: no temperature sensor is declared"}
    out = []
    for cid, (name, t) in text.items():
        gaps, s = missing(d, name), d["sensors"][name]
        value = absent.get(name, "not declared") if s["state"] != "declared" else (f"declared ({s['source']}); not known: {', '.join(gaps)}" if gaps else f"{s['model']}, {s['channel']}")
        out.append((cid, t, value, "declared and complete", not gaps))
    return out
