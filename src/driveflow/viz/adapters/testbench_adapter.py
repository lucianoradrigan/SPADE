"""What the test bench of the Motor Twin page sends to the browser and what it does with a saved run. No physics here:
the numbers come from the profile, the artifact, the bench configuration and the engine. SIMULATED."""

from __future__ import annotations

import base64
import json
import re
from functools import lru_cache

import numpy as np
import yaml

from driveflow.twin import cbridge, opinion
from driveflow.twin.experiment import DEFAULT_SEVERITY, feasible_torque
from driveflow.twin.export import artifact
from driveflow.twin.plant.faults import KINDS, SYNTHETIC_LABEL
from driveflow.twin.plant.twin_plant import PERIOD_S
from driveflow.twin.targets import levels
from driveflow.twin.testbench import engine, modes, runner
from driveflow.viz.adapters.motor_twin_adapter import FAULT_LABELS, PROFILE

SCENE = engine.RIG.with_name("scene.yaml")
CONTROLLER = cbridge.CSRC / "spade_ctrl.c"
TOPOLOGY_TEXT = {"T1": "T1 — C2000 alone", "T2": "T2 — C2000 + ESP32-S3", "T3": "T3 — C2000 + ESP32-S3 + Raspberry Pi 5"}
FAULT_RANGE = {"open_phase": (1.0, 1.0), "resistance_asymmetry": (0.0, 2.0), "demagnetization": (0.5, 1.0), "mechanical_ripple": (0.0, 0.3), "current_gain": (-0.5, 0.5), "current_offset": (-0.05, 0.05), "encoder_offset": (-30.0, 30.0)}
SIGNALS = {"omega": "Speed (rad/s)", "torque_shaft": "Shaft torque (N·m)", "load": "Load torque (N·m)", "current": "Current amplitude (A)", "v_dc": "Bus voltage (V)", "t_winding": "Winding, uncalibrated (°C)", "t_housing": "Housing, uncalibrated (°C)", "t_resistor": "Braking resistor (°C)", "p_source": "Power from the source (W)", "score": "Score of the detector"}
EVENT_TEXT = {"power_on": "Power on", "ready": "Bus charged", "run": "Run", "stop": "Stop", "stopped": "Stopped, output open", "segment": "Segment", "trip": "TRIP", "emergency_stop": "EMERGENCY STOP", "rearm": "Rearm", "fault_injected": "Fault injected", "fault_removed": "Fault removed",
              "link_cut": "Link cut", "link_restored": "Link restored", "link_lost": "Link lost: the C2000 ramps the motor down", "resistor_on": "Braking resistor on", "setpoint": "Setpoint", "load": "Load", "mode_complete": "Mode complete", "detector_alarm": "Detector: unusual behaviour, three windows in a row (AI suggestion, requires verification)",
              "refused": "Refused", "power_off": "Power off", "resistor_connected": "Braking resistor connected", "resistor_removed": "Braking resistor disconnected", "detector_reference": "Detector: it starts to learn the healthy reference of this point",
              "alignment": "Looking for the angle", "angle_found": "Angle found", "angle_not_found": "Angle not found, output open"}
SUGGESTION = "AI SUGGESTION — REQUIRES VERIFICATION"
SAME_C = "Same C sources as the board. Compiled here for this computer, not running on the board."
#: what exists today for each board: in the bench each one does everything, and no firmware of SPADE does
FIRMWARE = {"c2000": "Today the firmware of SPADE for this board has the control, the protections and the accumulator. The ramp and the detector network are only here, in the simulation.",
            "esp32s3": "Today the firmware of SPADE for this board has the ramp and the detector network. The control was compared for it only in an emulator, without its timing.",
            "rpi5": "Today SPADE has only a supervisor in Python for this board: the control and the detector are only here, in the simulation. A common Linux does not guarantee a period of 100 µs."}


def scene() -> dict:
    return yaml.safe_load(SCENE.read_text(encoding="utf-8"))


def code_regions(text: str) -> dict:
    """First and last line of the functions the card marks in ``spade_ctrl.c``."""
    lines, out = text.splitlines(), {}
    for name in ("speed_loop", "current_loop"):
        start = next(i for i, x in enumerate(lines, 1) if re.match(rf"static void {name}\(", x))
        out[name] = [start, next(i for i, x in enumerate(lines[start:], start + 1) if x == "}")]
    return out


def _faults() -> list[dict]:
    out = [{"code": 0, "name": "None", "severity": 0, "min": 0, "max": 0, "phase": False, "text": "The machine is healthy."}]
    for code, kind in enumerate(engine.FAULTS[1:], 1):
        what, phase, synthetic = KINDS[kind]
        lo, hi = FAULT_RANGE[kind]
        out.append({"code": code, "name": FAULT_LABELS[kind], "severity": DEFAULT_SEVERITY[kind], "min": lo, "max": hi, "phase": phase, "text": f"Severity: {what}." + (f" This fault is {SYNTHETIC_LABEL}." if synthetic else "")})
    return out


@lru_cache(maxsize=2)
def _fixed(name: str) -> dict:
    s = runner.setup(artifact=name)
    a = runner._artifact(name)
    si, rig = a["profile"].si(), engine.rig()
    c = engine.configure(a["profile"], a, resistor=True)
    res, text = rig["braking_resistor"], CONTROLLER.read_text(encoding="utf-8")
    ageing = {k: {**v, "final": v.get("final", 0), "highest": v.get("highest", 0), "unit": v.get("unit", "")} for k, v in modes.config()["ageing"].items()}
    ageing["none"]["title"] = "None"
    listed = {k: {**m, "segments": modes.check(m["segments"])} for k, m in modes.config()["modes"].items()}
    speeds = np.linspace(0.0, 314.0, 64)
    return {
        "config": base64.b64encode(engine.config_bytes(c)).decode(), "fields": engine.fields(), "layout": engine.layout(), "engine_sha256": engine.sources_sha256(),
        "tables": {"v_dc": si["v_dc"], "topologies": engine.TOPOLOGIES, "load_types": engine.LOAD_TYPES, "ageing": list(engine.AGEING), "detector": bool(c.detector), "initial_angle": float(np.deg2rad(rig["encoder"]["initial_angle_deg_e"]))}, "align_reasons": list(engine.ALIGN_REASONS), "commands": engine.COMMANDS, "max_segments": engine.MAX_SEGMENTS,
        "setup": {**s, "topology": "one", "mode": "manual", "segments": [], "total_s": 0.0}, "modes": listed, "ageing": ageing, "load_machine": rig["load_machine"], "load_types": engine.LOAD_TYPES, "envelope": [[float(w), feasible_torque(si, float(w)) - si["b_viscous"] * float(w)] for w in speeds],
        "faults": _faults(), "trips": {str(b): n for b, n in cbridge.TRIPS.items()}, "link_loss": next(b for b, n in cbridge.TRIPS.items() if n == "link_loss"), "limits": {"i_max_a": si["i_max"]}, "map": {**scene()["map"], "motor": {k: si[k] for k in ("l_d", "l_q", "pole_pairs")}},
        "scene": scene(), "topology_text": TOPOLOGY_TEXT, "signals": SIGNALS, "event_text": EVENT_TEXT, "suggestion": SUGGESTION, "detector": {"min_iq": opinion.limits()["min_iq_a"], "weak_below": opinion.limits()["weak_below_iq_a"], "speeds": opinion.limits()["speed_rad_s"], "low": opinion.LOW_CURRENT, "speed": opinion.out_of_range(), "weak": opinion.weak_text()},
        "artifact": f"{name} {a['manifest'].get('version', '')}".strip(), "code": {"speed_divider": int(c.ctrl.speed_divider), "regions": code_regions(text)},
        "motor_note": f"Profile {PROFILE}: {si['v_dc']:g} V, {si['i_max']:g} A at most. The thermal parameters are assumed: every temperature is uncalibrated. The model of the motor is illustrative.",
        "resistor_note": f"{res['resistance_ohm']:g} Ω, on at {res['turn_on'] * si['v_dc']:.0f} V and off at {res['turn_off'] * si['v_dc']:.0f} V: before the voltage at which the controller starts to brake less ({1.13 * si['v_dc']:.0f} V). All its values are assumed.",
        "note": "Everything is simulated; no motor and no board is connected. The bench, its supply, its braking resistor and its load machine are assumed and generic. The wiring is a drawing: no pin of any board is defined. The absolute angle is assumed known, because the firmware has no alignment yet; the set-up offers a start that finds it, as a study. Vibration and switching ripple are not modelled.",
    }


def boards() -> dict:
    """Support level and what was not measured, from the evidence files."""
    out = {}
    for b in ("c2000", "esp32s3", "rpi5"):
        got, timing = levels.level(b), "not measured on the board"
        if got["level"] == "Board-measured":              # only a measurement of the present C sources reaches this level
            e = json.loads(levels.evidence_path(b, "Board-measured").read_text(encoding="utf-8"))
            timing = f"{e.get('summary') or 'measured'} (on the board, {e['written_utc'][:10]})"
        out[b] = {"level": got["level"], "timing": timing, "fixed": SAME_C, "firmware": FIRMWARE[b]}
    return out


def data(name: str = "foc") -> dict:
    return {**_fixed(name), "boards": boards(), "core_sha256": artifact.core_sha256()}


# ---------------------------------------------------------------------------------------------- a saved run
class SavedRunError(ValueError):
    pass


def check_saved(d: dict) -> dict:
    """The record the browser sent, checked: it is data from outside. Everything else is computed again in Python."""
    try:
        periods = int(d["periods"])
        commands = [[int(c[0]), int(c[1]), *(float(x) for x in c[2:5])] for c in d["commands"]]
        s = runner.setup(**{k: v for k, v in d["setup"].items() if k in runner.SETUP})
        o, state = d["overview"], str(d["state_hash"])
        n, signals = int(o["n"]), list(o["signals"])
        table = np.asarray(o["data"], dtype=np.float32).reshape(n, len(signals), 3)
        events = [{"t_s": float(e["t_s"]), "event": str(e["event"]), "a": float(e["a"]), "b": float(e["b"])} for e in d["events"]]
        values = {str(k): float(np.nan if v is None else v) for k, v in d["values"].items()}
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise SavedRunError(f"the run could not be read: {exc}") from exc
    if not (0 <= periods <= 3600 * runner.MAX_HOURS / PERIOD_S + 10**6 and len(commands) <= 4096 and all(0 <= c[0] <= periods and c[1] in engine.COMMANDS.values() and np.isfinite(c[2:]).all() for c in commands) and re.fullmatch(r"[0-9a-f]{16}", state)):
        raise SavedRunError("the run has values out of range")
    if tuple(signals) != engine.SIGNALS or not np.isfinite(table).all():
        raise SavedRunError("the run has another list of signals")
    if len(events) > 2048 or not all(e["event"] in EVENT_TEXT and np.isfinite([e["t_s"], e["a"], e["b"]]).all() for e in events):
        raise SavedRunError("the run has unknown events")
    bin_s = float(o["bin_s"])
    overview = {"t_s": (np.arange(n) + 0.5) * bin_s, "bin_s": bin_s, "signals": {k: {"lo": table[:, i, 0], "hi": table[:, i, 1], "mean": table[:, i, 2]} for i, k in enumerate(signals)}}
    try:
        summary = runner.summary(values, overview, engine.PHASES[int(values["phase"])])
    except (KeyError, ValueError, IndexError, OverflowError) as exc:
        raise SavedRunError(f"the last values of the run could not be read: {exc}") from exc
    if not np.isfinite([summary["seconds"], *summary["energy_j"].values()]).all():
        raise SavedRunError("the last values of the run are not numbers")
    return {"schema": runner.SCHEMA, "label": "SIMULATED", "setup": s, "commands": commands, "periods": periods, "state_hash": state, "engine_sha256": str(d["engine_sha256"]), "core_sha256": artifact.core_sha256(),
            "events": events, "summary": summary, "overview": overview}


def opening(record: dict, name: str, count: int) -> dict:
    """What the browser needs to open a run: it computes it again from the setup and the commands."""
    return {"id": f"{record['state_hash']}-{count}", "name": name, **{k: record[k] for k in ("setup", "commands", "periods", "state_hash")}}


def to_json(record: dict) -> str:
    return json.dumps(record, default=lambda x: np.round(x, 6).tolist() if isinstance(x, np.ndarray) else str(x), ensure_ascii=False)
