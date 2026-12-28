"""One run of the test bench from Python: its setup, the run, its record and whether it repeats bit by bit. SIMULATED.

A *setup* is a small dictionary that a person, the browser or a job can write; with the list of commands it defines the
run completely. :func:`reproduce` runs it again and compares the hash of the final state."""

from __future__ import annotations

import math

from driveflow.twin.export import artifact
from driveflow.twin.library import SHIPPED, find
from driveflow.twin.plant.twin_plant import PERIOD_S
from driveflow.twin.testbench import engine, modes

SCHEMA = "spade.motor_twin.testbench_run/1"
SETUP = {"artifact": "foc", "mode": "manual", "total_s": None, "segments": None, "topology": "T2", "bus": "one_quadrant", "resistor": True, "control": "speed", "noise": True, "seed": 0, "source": 1.0, "load_type": "opposing", "ageing": {"kind": "none"}, "alignment": False, "board": "c2000"}
BOARDS = {"c2000": "TI C2000", "esp32s3": "ESP32-S3", "rpi5": "Raspberry Pi 5"}      # which one is the only controller in the set-up `one`; the numbers are the same
MAX_HOURS = 24.0
NO_COMPILER = "Long runs from Python need gcc. On this computer run them in the browser: Motor Twin, tab Test bench."
NOT_MODELLED = ("vibration (the accelerometer of the bench shows \"not modelled\")", "switching of the inverter and its ripple: the model is averaged", "axial and radial forces, and the flexibility of the shaft", "alignment of the encoder: the absolute angle is assumed known, except in a run with the start with alignment, which is a study and is not in the firmware",
                "time each board needs for its steps: not measured here")
ASSUMED = ("the whole bench: supply, capacitance, braking resistor, load machine, holding brake and links (configs/motor_twin/testbench/rig.yaml)", "the thermal parameters of the motor: every temperature is uncalibrated", "sensor offsets, gains and noise")


class SetupError(ValueError):
    pass


def setup(**values) -> dict:
    """A complete and checked setup."""
    unknown = sorted(set(values) - set(SETUP))
    if unknown:
        raise SetupError(f"unknown field of the setup: {', '.join(unknown)}")
    s = {**SETUP, **{k: v for k, v in values.items() if v is not None}}
    for key, allowed in (("topology", engine.TOPOLOGIES), ("bus", ("stiff", "one_quadrant")), ("control", ("speed", "torque")), ("load_type", engine.LOAD_TYPES), ("board", tuple(BOARDS))):
        if s[key] not in allowed:
            raise SetupError(f"{key} must be one of {', '.join(allowed)}; got {s[key]!r}")
    if isinstance(s["seed"], bool) or not isinstance(s["seed"], int) or not 0 <= s["seed"] < 2**53:
        raise SetupError("seed must be an integer from 0")
    tolerance = engine.rig()["bus"]["source_tolerance"]
    if not isinstance(s["source"], (int, float)) or not abs(s["source"] - 1.0) <= tolerance + 1e-9:
        raise SetupError(f"source must be from {1 - tolerance:g} to {1 + tolerance:g} times the nominal voltage")
    if not isinstance(s["alignment"], bool):
        raise SetupError("alignment must be true or false")
    a = s["ageing"]
    if a.get("kind") not in engine.AGEING:
        raise SetupError(f"ageing must be one of {', '.join(engine.AGEING)}")
    if a["kind"] != "none":
        top = modes.config()["ageing"][a["kind"]]["highest"]
        if not (0 <= float(a.get("final", -1)) <= top and 0 < float(a.get("hours", 0)) <= MAX_HOURS and a.get("phase", 0) in (0, 1, 2)):
            raise SetupError(f"ageing by {a['kind']} needs final from 0 to {top:g}, hours up to {MAX_HOURS:g} and phase 0, 1 or 2")
    m = modes.get(s["mode"])
    s["mode"] = m["name"]
    s["segments"] = modes.check(s["segments"] if s["segments"] is not None and m["name"] == "custom" else m["segments"])
    if s["control"] == "torque" and m["name"] not in ("manual", "custom"):
        raise SetupError("torque control has the modes manual and custom: the others ask for speeds")
    s["total_s"] = float(m["total_s"] if s["total_s"] is None else s["total_s"])
    if not (math.isfinite(s["total_s"]) and 0 <= s["total_s"] <= 3600 * MAX_HOURS):
        raise SetupError(f"a run lasts at most {MAX_HOURS:g} h")
    return s


def configure(s: dict, art: dict | None = None) -> engine.CConfig:
    art = art or _artifact(s["artifact"])
    si = art["profile"].si()
    return engine.configure(art["profile"], art, mode=modes.program(s["segments"], s["total_s"]) if s["segments"] else {"total_s": s["total_s"]}, topology=s["topology"], bus=s["bus"], resistor=s["resistor"], control=s["control"], noise=s["noise"], seed=s["seed"],
                            v_source=s["source"] * si["v_dc"], load_type=s["load_type"], ageing=s["ageing"], alignment=s["alignment"])


def _artifact(name: str) -> dict:
    return artifact.load(SHIPPED / name if (SHIPPED / name).is_dir() else find(name))


def warnings(s: dict, si: dict) -> list[str]:
    return modes.warnings(si, s["segments"]) if s["control"] == "speed" else []


def run(s: dict, progress=None, cancelled=lambda: False, slice_s: float = 20.0, extra=()) -> dict:
    """Power on, run the mode to its end and stop. ``extra``: more commands, ``(seconds after Run, name, a, b, c)``."""
    if not engine.available()[0]:
        raise RuntimeError(NO_COMPILER)
    if s["total_s"] <= 0:
        raise SetupError("a run from Python needs a duration")
    b, wait = engine.Bench(configure(s)), 1.5
    b.command("power", 1)
    b.run(wait)
    if s["mode"] == "manual":
        raise SetupError("the manual mode is for the browser")
    b.command("run")
    while s["alignment"] and b.phase == "aligning":      # the clock of the mode starts when the angle is known
        b.run_periods(1000)
    start = b.k
    for t, name, *v in sorted(extra):
        b.schedule(start + round(t / PERIOD_S), engine.COMMANDS[name], *(list(v) + [0.0, 0.0, 0.0])[:3])
    left = round(s["total_s"] / PERIOD_S)
    end = start + left
    while b.k < end and not cancelled():
        b.run_periods(min(round(slice_s / PERIOD_S), end - b.k))
        if progress:
            progress(b.k - start, left)
        if b.phase in ("tripped", "estop") or s["alignment"] and b.phase == "ready":
            break
    complete = b.k >= end
    if not complete and b.phase == "running":  # cancelled
        b.command("stop")
    for _ in range(100):                      # the controlled stop, at most 20 s
        b.run(0.2)
        if b.phase not in ("running", "stopping"):
            break
    return {**result(b, s), "complete": complete, "bench": b}


def result(b: engine.Bench, s: dict) -> dict:
    """What identifies and describes a run. Everything but ``bench`` and ``overview`` is plain JSON."""
    r, o = b.read(), b.overview()
    return {"schema": SCHEMA, "label": "SIMULATED", "setup": s, "commands": b.commands(), "periods": b.k, "state_hash": b.hash(), "engine_sha256": engine.sources_sha256(), "core_sha256": artifact.core_sha256(), "events": b.events(), "summary": summary(r, o, b.phase), "overview": o}


def _extreme(o: dict, name: str, which: str = "hi") -> float | None:
    v = o["signals"][name][which]
    return float(v.max() if which == "hi" else v.min()) if len(v) else None


def summary(r: dict, o: dict, phase: str) -> dict:
    from driveflow.twin.cbridge import trip_names

    return {"phase": phase, "seconds": r["t"], "trips": trip_names(int(r["trips"])), "first_trip": trip_names(int(r["first_trip"])), "speed_max_rad_s": _extreme(o, "omega"), "speed_min_rad_s": _extreme(o, "omega", "lo"), "current_peak_a": _extreme(o, "current"), "torque_peak_nm": _extreme(o, "torque"),
            "bus_max_v": _extreme(o, "v_dc"), "winding_max_c": _extreme(o, "t_winding"), "housing_max_c": _extreme(o, "t_housing"), "resistor_max_c": _extreme(o, "t_resistor"),
            "energy_j": {k: r[f"e_{k}"] for k in ("source", "returned", "resistor", "copper", "load", "friction")}, "detector_windows": int(r["windows_scored"]), "detector_windows_over": int(r["windows_over"]), "detector_alarm": bool(r["det_alarm"])}


def overview_csv(o: dict) -> str:
    """The overview as a table: time and the lowest, mean and highest value of each signal in each stretch."""
    names = list(o["signals"])
    head = ",".join(["time_s", *(f"{n}_{w}" for n in names for w in ("min", "mean", "max"))])
    columns = [o["t_s"], *(o["signals"][n][w] for n in names for w in ("lo", "mean", "hi"))]
    return "\n".join([head, *(",".join(f"{float(v):.6g}" for v in row) for row in zip(*columns))]) + "\n"


def reproduce(record: dict) -> dict:
    """The same setup and commands again. ``status``: ``reproduced on this computer``, ``different`` or ``not checked here``."""
    if not engine.available()[0]:
        return {"status": "not checked here", "why": engine.available()[1]}
    if record["engine_sha256"] != engine.sources_sha256():
        return {"status": "not checked here", "why": "the run was made with another version of the engine"}
    b = engine.Bench(configure(setup(**record["setup"])))
    for c in record["commands"]:
        b.schedule(*c)
    left = int(record["periods"])
    while left > 0:
        n = min(left, 200000)
        b.run_periods(n)
        left -= n
    return {"status": "reproduced on this computer" if b.hash() == record["state_hash"] else "different", "state_hash": b.hash(), "bench": b}
