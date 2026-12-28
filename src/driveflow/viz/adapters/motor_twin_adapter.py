"""What the Motor Twin page asks from ``driveflow.twin``. No numerics here, only selection and shape."""

from __future__ import annotations

import json

import numpy as np

from driveflow.runs.schemas import ExperimentSpec
from driveflow.twin import cbridge, library, opinion
from driveflow.twin.experiment import DEFAULT_SEVERITY, diagnose, feasible_torque, simulate
from driveflow.twin.export.artifact import ArtifactError, load
from driveflow.twin.gate import checks
from driveflow.twin.plant.faults import KINDS, SYNTHETIC_LABEL
from driveflow.twin.profile import MotorProfile
from driveflow.twin.targets import levels

PROFILE = "spade_pmsm_stock"
DESIGNED = "FOC designed from the profile"
NO_FAULT = "none"
BUS_TEXT = {"stiff": "Stiff — absorbs all the braking energy", "one_quadrant": "Capacitor + source that absorbs nothing"}
BUS_MF = (1.0, 5.0, 20.0)         # assumed: no supply is defined
EVERY = 10                       # the charts and the 3D scene show one of every ten control periods
FAULT_LABELS = {"open_phase": "Open phase", "resistance_asymmetry": "Phase resistance asymmetry", "demagnetization": "Partial demagnetization", "mechanical_ripple": "Mechanical ripple at 1x speed",
                "current_gain": "Current sensor gain", "current_offset": "Current sensor offset", "encoder_offset": "Encoder offset"}
WITH_PHASE = {k for k, v in KINDS.items() if v[1]}
SYNTHETIC = {k for k, v in KINDS.items() if v[2]}
BOARDS = {"c2000": ("T1", "current and speed loop", "100 µs"), "esp32s3": ("T2", "speed reference and residual detector", "1 ms and 100 ms"), "rpi5": ("T3", "supervision", "10 ms")}


def profile() -> MotorProfile:
    return MotorProfile.load(PROFILE)


def controllers() -> dict:
    """{label: folder or None}. The FOC designed from the profile is always there; artifacts are candidates."""
    out = {DESIGNED: None}
    for folder in library.folders():
        try:
            m = load(folder)["manifest"]
        except (ArtifactError, OSError, ValueError, KeyError):
            continue             # a damaged artifact is reported by the gate, not offered here
        if m["profile"]["id"] == PROFILE:
            out[f"{folder.name} — {m['controller']['kind']} ({m['controller']['macs']} MAC), candidate"] = folder
    return out


def scales() -> dict:
    si = profile().si()
    return {"current_a": si["i_max"], "temp_c": [si["temp_ambient"], si["temp_limit"]]}


def limits() -> dict:
    si = profile().si()
    return {"speed": si["omega_nominal"], "torque": lambda w: feasible_torque(si, w)}


def missing_core() -> str | None:
    """Why the C core cannot run on this computer (no compiler, Windows), or ``None``."""
    ok, why = cbridge.available()
    return None if ok else why


def run(folder, speed, load, duration, fault=None, severity=None, phase=0, seed=0, bus="stiff", bus_mf=5.0, brake=False) -> dict:
    """One simulated run, decimated for the screen: with the C core and its protections, or with the Python
    reference controller, which has no protections, where the core cannot be compiled (``metrics["engine"]``)."""
    r = simulate(folder, profile(), speed, load, duration, seed=seed, engine="python" if missing_core() else "c", fault=fault, severity=severity, phase=phase, bus=bus, bus_capacitance_f=1e-3 * bus_mf, brake=brake)
    r["signals"] = {k: np.asarray(v[EVERY - 1:: EVERY]) for k, v in r["signals"].items()}
    return r


def topologies(folder, speed, duration) -> dict:
    """The same controller alone (T1), under an ESP32-S3 (T2) and under a Raspberry Pi 5 too (T3)."""
    import tempfile

    from driveflow.twin import sil
    from driveflow.twin.control.foc import design
    from driveflow.twin.export import artifact
    from driveflow.twin.plant.twin_plant import Conditions

    with tempfile.TemporaryDirectory() as tmp:
        art = load(folder) if folder else load(artifact.create(tmp, profile(), design(profile()), name="foc"))
        out = {}
        for t in sil.TOPOLOGIES:
            r = sil.run(art, t, Conditions(1, omega_ref_rad_s=float(speed), load_nm=20.0, t_load_s=0.0, duration_s=float(duration)))
            out[t] = {"t_s": r["t_s"][EVERY - 1:: EVERY], "omega_rad_s": r["omega"][EVERY - 1:: EVERY], "ref": r["ref"][EVERY - 1:: EVERY], "i_q_a": r["i_q"][EVERY - 1:: EVERY], "trips": r["trips"], "lost": r["messages"]["lost"], "sent": r["messages"]["sent"]}
    return out


def detector(folder, speed, load_nm, fault, severity=None, phase=0) -> dict:
    if missing_core():
        return {"unavailable": f"the detector is C code and {missing_core()}"}
    if folder is None:
        return {"unavailable": "choose a candidate artifact: the designed FOC has no fitted detector"}
    return with_limits(diagnose(load(folder), speed, load_nm, fault, severity, phase), speed)


def with_limits(d: dict, speed: float) -> dict:
    """The rule of the screen on a result of ``diagnose``: the windows without an opinion are not shown, and ``not_evaluated``
    says why. As in the test bench, a healthy reference learned below the limit is worth nothing."""
    if "unavailable" in d:
        return d
    first = opinion.refusal(d["i_q_reference_a"], speed)
    why = [first or opinion.refusal(i, speed) for i in d["i_q_a"]]
    keep = next((n for n, w in enumerate(why) if w), len(why))
    scores = d["scores"][:keep]
    return {**d, "scores": scores, "thresholds": d["thresholds"][:keep], "alarm_s": next((t for t, s in scores if s > 1.0), None),
            "not_evaluated": why[keep] if keep < len(why) else None, "weak": next((w for w in map(opinion.weak, [d["i_q_reference_a"], *d["i_q_a"][:keep]]) if w), None) if keep else None}


def detector_by_current() -> list[dict]:
    """What the detector finds, and its false alarms, in each band of i_q where it has an opinion: criterion K18, % on simulated machines."""
    c = opinion.limits()
    first = next(n for n, b in enumerate(c["bands"]) if b.startswith(f"{c['min_iq_a']:g}–"))
    rows = [("False alarms, healthy windows", c["false_alarms_pct"]), *[(f"Detected: {FAULT_LABELS[k].lower()}", c["detected_pct"][k]) for k in FAULT_LABELS]]
    return [{"%": name, **dict(zip(c["bands"][first:], values[first:]))} for name, values in rows]


def cards() -> list[dict]:
    return [{**levels.card(t), "computed": levels.level(t)} for t in levels.FILES]


def level(board: str) -> str:
    return levels.level(board)["level"]


def gate(folder, topology: str, bus: str = "stiff", bus_mf: float = 5.0) -> dict:
    return checks.run(folder, topology, bus=bus, bus_capacitance_f=1e-3 * bus_mf)


def saved_gate(folder, topology: str) -> dict | None:
    path = folder / f"gate_{topology}" / "gate_report.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def sweep_spec(folder, conditions: int) -> ExperimentSpec:
    return ExperimentSpec.create("twin_sweep", params={"artifact": library.name(folder), "conditions": int(conditions), "partition": "validation"})


def gate_spec(folder, topology: str, measure: bool, bus: str = "stiff", bus_mf: float = 5.0) -> ExperimentSpec:
    return ExperimentSpec.create("twin_gate", params={"artifact": library.name(folder), "topology": topology, "measure": bool(measure), "bus": bus, "bus_mf": float(bus_mf)})


__all__ = ["DEFAULT_SEVERITY", "DESIGNED", "SYNTHETIC_LABEL"]
