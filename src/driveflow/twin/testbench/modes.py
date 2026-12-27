"""Operating modes of the test bench (``configs/motor_twin/testbench/modes.yaml``) and whether the motor can follow them.

Inspired by the duty types of IEC 60034-1; nothing is certified. SIMULATED."""

from __future__ import annotations

import functools
import math

import yaml

from driveflow.twin.experiment import feasible_torque
from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.testbench import engine

PATH = REPO_ROOT / "configs" / "motor_twin" / "testbench" / "modes.yaml"
INSPIRED = "The letters S are inspired by the duty types of IEC 60034-1; nothing is certified."
AGEING_NOTE = "synthetic ageing, not a life prediction"


class ModeError(ValueError):
    pass


@functools.lru_cache(maxsize=1)
def config() -> dict:
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))


def names() -> list[str]:
    return list(config()["modes"])


def get(name: str) -> dict:
    """A mode by name, with or without capitals: ``{"name", "title", "text", "total_s", "segments"}``."""
    key = str(name).lower()
    if key not in config()["modes"]:
        raise ModeError(f"unknown mode {name!r}; the modes are {', '.join(names())}")
    return {"name": key, **config()["modes"][key]}


def _number(v, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ModeError(f"{what} must be a number, got {v!r}")
    return float(v)


def check(segments: list[dict]) -> list[dict]:
    """The segments with every field, or a :class:`ModeError` that says which one is wrong."""
    if len(segments) > engine.MAX_SEGMENTS:
        raise ModeError(f"a mode has at most {engine.MAX_SEGMENTS} segments, got {len(segments)}")
    out = []
    for i, g in enumerate(segments, 1):
        s, kind = _number(g.get("s"), f"the duration of segment {i}"), g.get("kind", "opposing")
        if s < 0.01:
            raise ModeError(f"segment {i} must last at least 0.01 s, got {s:g}")
        if kind not in engine.LOAD_TYPES:
            raise ModeError(f"segment {i}: unknown kind of load {kind!r}; the kinds are {', '.join(engine.LOAD_TYPES)}")
        ramp = _number(g.get("ramp_s", 0.0), f"the ramp of segment {i}")
        out.append({"name": str(g.get("name", i)), "s": s, "speed": _number(g.get("speed"), f"the value of segment {i}"), "load": _number(g.get("load", 0.0), f"the load of segment {i}"), "kind": kind, "ramp_s": min(max(ramp, 0.0), s)})
    return out


def load_at(kind: str, load: float, speed: float) -> float:
    """Torque the load asks for at a speed, N m (its size)."""
    m = engine.rig()["load_machine"]
    if kind == "quadratic":
        return abs(load) * (speed / m["quadratic_base_rad_s"]) ** 2
    if kind == "table":
        t = m["table"]
        pos = min(abs(speed) / m["table_w_max_rad_s"], 1.0) * (len(t) - 1)
        k = min(int(pos), len(t) - 2)
        return abs(load) * (t[k] + (pos - k) * (t[k + 1] - t[k]))
    return abs(load)


def feasibility(si: dict, segments: list[dict]) -> list[dict]:
    """For each segment, the torque it needs in steady state and the torque there is at that speed."""
    out = []
    for g in segments:
        need, limit = load_at(g["kind"], g["load"], g["speed"]) + si["b_viscous"] * abs(g["speed"]), feasible_torque(si, g["speed"])
        out.append({"name": g["name"], "needed_nm": need, "available_nm": limit, "feasible": need <= limit})
    return out


def warnings(si: dict, segments: list[dict]) -> list[str]:
    return [f"Segment {f['name']}: it needs {f['needed_nm']:.0f} N·m and there are {f['available_nm']:.0f} N·m at that speed. The motor will not hold the speed." for f in feasibility(si, segments) if not f["feasible"]]


def program(segments: list[dict], total_s: float) -> dict:
    """What :func:`engine.configure` takes. ``total_s`` 0: until somebody stops it."""
    return {"total_s": float(total_s), "segments": [{"duration_s": g["s"], "value": g["speed"], "load_nm": g["load"], "ramp_s": g["ramp_s"], "load_type": g["kind"]} for g in check(segments)]}
