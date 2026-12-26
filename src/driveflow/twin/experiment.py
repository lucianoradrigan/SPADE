"""One run at a chosen operating point, for the command line and the GUI. SIMULATED."""

from __future__ import annotations

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.envelope import mtpa_envelope
from driveflow.twin.plant.faults import KINDS, Fault
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinPlant

#: typical non-idealities: the middle of the pre-registered ranges
NOISE_A, OFFSET_A, GAIN, DEAD_TIME_S, ENCODER_DEG = 1.0, (2.0, -1.0, 1.0), (0.005, -0.005, 0.0), 1e-6, 0.5
DEFAULT_SEVERITY = {"open_phase": 1.0, "resistance_asymmetry": 0.5, "demagnetization": 0.8, "mechanical_ripple": 0.05, "current_gain": 0.10, "current_offset": 0.02, "encoder_offset": 10.0}
SIGNALS = ("t_s", "omega_rad_s", "omega_ref_rad_s", "torque_nm", "load_nm", "i_d_a", "i_q_a", "i_d_ref_a", "i_q_ref_a", "i_a_a", "i_b_a", "i_c_a", "theta_m_rad", "temp_winding_c", "v_dc_v", "voltage_use", "tripped")


def feasible_torque(si: dict, speed: float) -> float:
    return float(mtpa_envelope(si, abs(speed), si["i_max"], 0.95 * si["v_dc"] / np.sqrt(3.0))[0])


def simulate(artifact, profile, speed: float, load: float, duration: float, seed: int = 0, engine: str = "python", fault: str | None = None, severity: float | None = None, phase: int = 0) -> dict:
    """``{"signals": arrays, "metrics": dict}``. ``artifact`` is a folder, a loaded artifact or ``None``
    (the FOC designed from the profile). With ``engine="c"`` the C core runs, with its protections."""
    from driveflow.twin.export import artifact as art_mod
    from driveflow.twin.gate.evidence import reference

    if fault is not None and fault not in KINDS:
        raise ValueError(f"unknown fault {fault!r}; one of {', '.join(sorted(KINDS))}")
    if not 0.05 <= duration <= 10.0:
        raise ValueError("the duration must be between 0.05 and 10 s")
    art = artifact if isinstance(artifact, dict) or artifact is None else art_mod.load(artifact)
    profile = art["profile"] if art else profile
    si = profile.si()
    values = art["controller"] if art else cbridge.params_values(design(profile), si)
    steps, on = int(round(duration / PERIOD_S)), 0.5 * duration
    c = Conditions(1, current_noise_a=NOISE_A, current_offset_a=np.array([OFFSET_A]), current_gain=np.array([GAIN]), encoder_offset_rad=np.deg2rad(ENCODER_DEG), dead_time_s=DEAD_TIME_S, omega_ref_rad_s=float(speed), load_nm=float(load), t_load_s=on,
                   faults=[Fault(fault, on, DEFAULT_SEVERITY[fault] if severity is None else severity, phase)] if fault else None)
    plant = TwinPlant()
    out = plant.reset(profile, c, seed)
    foc, residual = reference(values)
    ctrl = cbridge.CoreBatch(values, 1) if engine == "c" else FocController(foc, 1, residual)
    rows, theta_m, first_trip = np.empty((steps, len(SIGNALS))), 0.0, None
    for k in range(steps):
        m, tripped = out.measured, 0.0
        if engine == "c":
            duty, enable = ctrl.step(m, float(speed))
            tripped = float((enable[0] & cbridge.OUT_VALID) == 0)
            if tripped and first_trip is None:
                first_trip = (k * PERIOD_S, cbridge.trip_names(ctrl.field("trips")[0]))
            ref_d, ref_q = float(ctrl.ctrl[0].i_d_ref), float(ctrl.ctrl[0].i_q_ref)
            out = plant.step_duty(duty, enable & cbridge.OUT_VALID)
        else:
            u = ctrl.step(m, float(speed))
            ref_d, ref_q = float(ctrl.i_d_ref[0]), float(ctrl.i_q_ref[0])
            out = plant.step(u)
        s = out.true
        theta_m += float(s.omega_rad_s[0]) * PERIOD_S
        use = 0.0 if tripped else float(np.hypot(*s.u_ab_v[0]) / (s.v_dc_v[0] / np.sqrt(3.0)))
        rows[k] = ((k + 1) * PERIOD_S, s.omega_rad_s[0], speed, s.torque_nm[0], load if k * PERIOD_S >= on else 0.0, s.i_d_a[0], s.i_q_a[0], ref_d, ref_q, *s.i_abc_a[0], theta_m, s.temp_winding_c[0], s.v_dc_v[0], use, tripped)
    sig = dict(zip(SIGNALS, rows.T))
    tail = slice(-min(500, steps // 2), None)
    modulus = np.hypot(sig["i_d_a"], sig["i_q_a"])
    limit = feasible_torque(si, speed)
    metrics = {"label": "SIMULATED", "controller": art["manifest"]["id"] if art else "FOC designed from the profile", "engine": engine, "profile": profile.id, "speed_error_rad_s": float(np.abs(speed - sig["omega_rad_s"][tail]).mean()),
               "peak_current_a": float(modulus.max()), "i_q_ripple_a": float(sig["i_q_a"][tail].std()), "tracking_rms_a": float(np.sqrt(np.mean((sig["i_d_ref_a"] - sig["i_d_a"]) ** 2 + (sig["i_q_ref_a"] - sig["i_q_a"]) ** 2))),
               "winding_c": float(sig["temp_winding_c"][-1]), "winding_note": "uncalibrated", "feasible_torque_nm": limit, "feasible": bool(abs(load) + si["b_viscous"] * abs(speed) <= limit), "fault": fault, "fault_at_s": on if fault else None,
               "first_trip_s": first_trip[0] if first_trip else None, "trips": first_trip[1] if first_trip else []}
    return {"signals": sig, "metrics": metrics}
