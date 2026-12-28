"""One run at a chosen operating point, for the command line and the GUI. SIMULATED."""

from __future__ import annotations

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.envelope import mtpa_envelope
from driveflow.twin.plant.faults import KINDS, Fault
from driveflow.twin.plant.sensors import SensorConfig
from driveflow.twin.plant.twin_plant import BUS_CAPACITANCE_F, PERIOD_S, Conditions, TwinOptions, TwinPlant

#: typical non-idealities: the middle of the pre-registered ranges
NOISE_A, OFFSET_A, GAIN, DEAD_TIME_S, ENCODER_DEG = 1.0, (2.0, -1.0, 1.0), (0.005, -0.005, 0.0), 1e-6, 0.5
DEFAULT_SEVERITY = {"open_phase": 1.0, "resistance_asymmetry": 0.5, "demagnetization": 0.8, "mechanical_ripple": 0.05, "current_gain": 0.10, "current_offset": 0.02, "encoder_offset": 10.0}
SIGNALS = ("t_s", "omega_rad_s", "omega_ref_rad_s", "torque_nm", "load_nm", "i_d_a", "i_q_a", "i_d_ref_a", "i_q_ref_a", "i_a_a", "i_b_a", "i_c_a", "theta_m_rad", "temp_winding_c", "v_dc_v", "voltage_use", "tripped")


def feasible_torque(si: dict, speed: float) -> float:
    return float(mtpa_envelope(si, abs(speed), si["i_max"], 0.95 * si["v_dc"] / np.sqrt(3.0))[0])


def simulate(artifact, profile, speed: float, load: float, duration: float, seed: int = 0, engine: str = "python", fault: str | None = None, severity: float | None = None, phase: int = 0,
             bus: str = "stiff", bus_capacitance_f: float = BUS_CAPACITANCE_F, brake: bool = False, encoder_counts: int | None = None) -> dict:
    """``{"signals": arrays, "metrics": dict}``. ``artifact`` is a folder, a loaded artifact or ``None``
    (the FOC designed from the profile). With ``engine="c"`` the C core runs, with its protections. The load
    enters at 30 % of the run and the fault at 65 %; with ``brake`` the reference goes to zero at 65 % too.
    ``bus`` is an option of :class:`TwinOptions`; the capacitance is ``assumed``.
    ``encoder_counts``: per mechanical turn, after quadrature; ``None`` keeps the twin's default (16,384, ``assumed``)."""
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
    steps, load_at, on = int(round(duration / PERIOD_S)), 0.3 * duration, 0.65 * duration
    c = Conditions(1, current_noise_a=NOISE_A, current_offset_a=np.array([OFFSET_A]), current_gain=np.array([GAIN]), encoder_offset_rad=np.deg2rad(ENCODER_DEG), dead_time_s=DEAD_TIME_S, omega_ref_rad_s=float(speed), load_nm=float(load), t_load_s=load_at,
                   faults=[Fault(fault, on, DEFAULT_SEVERITY[fault] if severity is None else severity, phase)] if fault else None)
    sensor = SensorConfig() if encoder_counts is None else SensorConfig(encoder_counts=encoder_counts)
    plant = TwinPlant(TwinOptions(bus=bus, bus_capacitance_f=bus_capacitance_f), sensor)
    out = plant.reset(profile, c, seed)
    foc, residual = reference(values)
    ctrl = cbridge.CoreBatch(values, 1) if engine == "c" else FocController(foc, 1, residual)
    rows, theta_m, first_trip = np.empty((steps, len(SIGNALS))), 0.0, None
    for k in range(steps):
        m, tripped = out.measured, 0.0
        ref = 0.0 if brake and k * PERIOD_S >= on else float(speed)
        if engine == "c":
            duty, enable = ctrl.step(m, ref)
            tripped = float((enable[0] & cbridge.OUT_VALID) == 0)
            if tripped and first_trip is None:
                first_trip = (k * PERIOD_S, cbridge.trip_names(ctrl.field("trips")[0]))
            ref_d, ref_q = float(ctrl.ctrl[0].i_d_ref), float(ctrl.ctrl[0].i_q_ref)
            out = plant.step_duty(duty, enable & cbridge.OUT_VALID)
        else:
            u = ctrl.step(m, ref)
            ref_d, ref_q = float(ctrl.i_d_ref[0]), float(ctrl.i_q_ref[0])
            out = plant.step(u)
        s = out.true
        theta_m += float(s.omega_rad_s[0]) * PERIOD_S
        use = 0.0 if tripped else float(np.hypot(*s.u_ab_v[0]) / (s.v_dc_v[0] / np.sqrt(3.0)))
        rows[k] = ((k + 1) * PERIOD_S, s.omega_rad_s[0], ref, s.torque_nm[0], load if k * PERIOD_S >= load_at else 0.0, s.i_d_a[0], s.i_q_a[0], ref_d, ref_q, *s.i_abc_a[0], theta_m, s.temp_winding_c[0], s.v_dc_v[0], use, tripped)
    sig = dict(zip(SIGNALS, rows.T))
    tail = slice(-min(500, steps // 2), None)
    modulus = np.hypot(sig["i_d_a"], sig["i_q_a"])
    limit = feasible_torque(si, speed)
    metrics = {"label": "SIMULATED", "controller": art["manifest"]["id"] if art else "FOC designed from the profile", "engine": engine, "profile": profile.id, "speed_error_rad_s": float(np.abs(sig["omega_ref_rad_s"][tail] - sig["omega_rad_s"][tail]).mean()),
               "peak_current_a": float(modulus.max()), "i_q_ripple_a": float(sig["i_q_a"][tail].std()), "tracking_rms_a": float(np.sqrt(np.mean((sig["i_d_ref_a"] - sig["i_d_a"]) ** 2 + (sig["i_q_ref_a"] - sig["i_q_a"]) ** 2))),
               "winding_c": float(sig["temp_winding_c"][-1]), "winding_note": "uncalibrated", "feasible_torque_nm": limit, "feasible": bool(abs(load) + si["b_viscous"] * abs(speed) <= limit), "fault": fault, "bus": bus, "bus_capacitance_f": bus_capacitance_f if bus == "one_quadrant" else None, "encoder_counts": sensor.encoder_counts, "peak_bus_v": float(sig["v_dc_v"].max()), "brake_at_s": on if brake else None, "load_at_s": load_at, "fault_at_s": on if fault else None,
               "first_trip_s": first_trip[0] if first_trip else None, "trips": first_trip[1] if first_trip else []}
    return {"signals": sig, "metrics": metrics}


def diagnose(artifact: dict, speed: float, load: float, fault: str | None, severity: float | None = None, phase: int = 0, seed: int = 0, windows_after: int = 6) -> dict:
    """The residual detector (C code) on one machine that runs at a constant point: healthy reference first,
    then the fault. ``{"scores": [(t_s, score)], "kind", "f1", "thresholds", "alarm_s", "fault_at_s"}``, or
    ``{"unavailable": reason}``. ``i_q_a`` is the mean reference of i_q in each scored window. ``kind`` says which detector answered; ``thresholds`` is the backup's score.
    Above 1 is an alarm; it is a suggestion that requires verification and never trips the inverter."""
    from driveflow.twin.gate.evidence import reference
    from driveflow.twin.train import detector as det

    if not artifact["manifest"]["detector"]["fitted"]:
        return {"unavailable": "this artifact has no fitted detector"}
    if fault is not None and fault not in KINDS:
        raise ValueError(f"unknown fault {fault!r}")
    window_s = det.WINDOW * PERIOD_S
    on = (det.SETTLE + det.REFERENCE + 1) * window_s
    steps = int(round((on + windows_after * window_s) / PERIOD_S))
    c = Conditions(1, current_noise_a=NOISE_A, current_offset_a=np.array([OFFSET_A]), current_gain=np.array([GAIN]), encoder_offset_rad=np.deg2rad(ENCODER_DEG), dead_time_s=DEAD_TIME_S, omega0_rad_s=float(speed), omega_ref_rad_s=float(speed), load_nm=float(load),
                   faults=[Fault(fault, on, DEFAULT_SEVERITY[fault] if severity is None else severity, phase)] if fault else None)
    plant, (foc, net) = TwinPlant(), reference(artifact["controller"])
    out, ctrl = plant.reset(artifact["profile"], c, seed), FocController(foc, 1, net)
    residual, detector, scores = cbridge.ResidualC(artifact["detector"]), cbridge.DetectorC(artifact["detector"]), []
    backup, i_q, summed, count = [], [], 0.0, 0
    for k in range(steps):
        packed, u = cbridge.pack_measured(out.measured), ctrl.step(out.measured, float(speed))
        w = residual.step(packed, (u[0][0], u[1][0]), float(speed), (ctrl.i_d_ref[0], ctrl.i_q_ref[0]))
        summed, count = summed + float(ctrl.i_q_ref[0]), count + 1
        if w is not None:
            i_q.append(summed / count)
            summed, count = 0.0, 0
            s = detector.window(w)
            if s >= 0:
                scores.append(((k + 1) * PERIOD_S, s))
                backup.append(detector.last.thresholds)
        out = plant.step(u)
    alarms = [t for t, s in scores if s > 1.0]
    info = artifact["manifest"]["detector"]
    return {"scores": scores, "kind": info["kind"], "macs": info["macs"], "f1": info["f1"], "thresholds": backup, "i_q_a": i_q[-len(scores):] if scores else [], "i_q_reference_a": float(np.mean(i_q[det.SETTLE: det.SETTLE + det.REFERENCE])), "alarm_s": alarms[0] if alarms else None, "fault_at_s": on if fault else None, "window_s": window_s}
