"""MT2: thermal model against its analytic solution (P4), abc against dq and the open phase (P5),
determinism (P6) and the size of each non-ideal effect. Run: python -m experiments.motor_twin.mt2_effects"""

from __future__ import annotations

import hashlib

import numpy as np

from driveflow.twin.plant import inverter, pmsm, pmsm_abc, thermal
from driveflow.twin.plant.faults import Fault
from driveflow.twin.plant.twin_plant import Conditions, TwinOptions, TwinPlant
from driveflow.twin.profile import MotorProfile
from experiments.motor_twin import common
from experiments.motor_twin.mt1_plant import CURRENTS, DT, OMEGAS, STEPS, nrms

PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()


def p4() -> dict:
    out = {}
    for dt in (1e-4, 0.1, 10.0):
        m = thermal.ThermalModel(SI, dt)
        n = 200 if dt < 1 else 400
        t_w = t_h = np.array([SI["temp_ambient"]])
        rows = []
        for _ in range(n):
            t_w, t_h = m.step(t_w, t_h, 1500.0)
            rows.append([t_w[0], t_h[0]])
        ref = m.analytic(dt * np.arange(1, n + 1), 1500.0).T
        out[f"dt={dt:g}s"] = float(np.abs(np.array(rows) - ref).max() / (ref - SI["temp_ambient"]).max())
    return out


def p5_healthy() -> tuple[float, int]:
    base = {k: float(v[0]) for k, v in pmsm.params_from_si(SI).items()}
    cases = []
    from driveflow.twin.control.mtpa import mtpa_id_iq

    for w in OMEGAS:
        for i_s in CURRENTS:
            for sign in (1, -1):
                i_d, i_q = mtpa_id_iq(i_s, SI)
                u = pmsm.steady_voltage_dq(i_d, sign * i_q, w, base)
                if np.hypot(*u) < 165.0:
                    cases.append((w, *u))
    n = len(cases)
    w0, ud, uq = (np.array(v) for v in zip(*cases))
    p = pmsm.params_from_si(SI, n, t_load_nm=10.0)
    a = b = (np.zeros(n), np.zeros(n), w0, np.zeros(n))
    r = p["r_s"][:, None] * np.ones(3)
    ra, rb = [], []
    for _ in range(STEPS):
        u_ab = pmsm.dq_to_ab(ud, uq, a[3])
        a = pmsm.rk4_step(a, u_ab, p, DT)
        b, _ = pmsm_abc.step(b[:2], b[2], b[3], u_ab, p, r, DT)
        ra.append(np.stack(a[:3], -1)), rb.append(np.stack(b[:3], -1))
    ra, rb = np.array(ra), np.array(rb)
    return max(max(nrms(rb[:, k, :2] - ra[:, k, :2], ra[:, k, :2]), nrms(rb[:, k, 2:] - ra[:, k, 2:], ra[:, k, 2:])) for k in range(n)), n


def run(options=None, faults=None, steps=1500, seed=5, omega=150.0, i=(-60.0, 100.0), **cond):
    """Open loop at a constant speed (large inertia) with the voltage of a steady operating point."""
    n = len(faults) if faults else 1
    plant = TwinPlant(options)
    c = Conditions(n, plant={"j": 1e6}, omega0_rad_s=omega, faults=faults, **cond)
    plant.reset(PROFILE, c, seed)
    one = {k: float(v[0]) for k, v in pmsm.params_from_si(SI).items()}
    ud, uq = pmsm.steady_voltage_dq(*i, omega, one)
    rows, abc, meas = [], [], []
    for _ in range(steps):
        th = plant.x[3] + 1.5 * DT * omega * SI["pole_pairs"]
        o = plant.step(pmsm.dq_to_ab(ud, uq, th))
        rows.append(np.stack([o.true.i_d_a, o.true.i_q_a, o.true.torque_nm], -1)), abc.append(o.true.i_abc_a), meas.append(o.measured.i_abc_a)
    return np.array(rows), np.array(abc), np.array(meas), plant


def main():
    r4 = p4()
    healthy, n5 = p5_healthy()
    open_i, worst_wait = 0.0, 0.0
    faults = [Fault("open_phase", 0.05, phase=k) for k in range(3)]
    _, abc, _, _ = run(faults=faults)
    for k in range(3):
        tail = np.abs(abc[:, k, k]) <= 1e-9
        first = int(np.argmax(tail[500:])) + 500
        worst_wait = max(worst_wait, (first - 500) * DT)
        open_i = max(open_i, float(np.abs(abc[first:, k, k]).max()))
    other = float(np.abs(abc[-300:, 0, 1]).max())

    cond = dict(current_noise_a=1.0, current_offset_a=3.0, current_gain=0.01, dead_time_s=1e-6, encoder_offset_rad=0.02)
    digest = [hashlib.sha256(b"".join(np.ascontiguousarray(v).tobytes() for v in run(steps=600, **cond)[:3])).hexdigest() for _ in range(2)]

    base = run(TwinOptions.ideal())[0][-500:, 0]
    effects = {}
    off = dict(hold="ab", limit=True, delay=False, dead_time=False, sensor_errors=False, thermal=False)
    for name, opt, c in (("SVPWM and limit only", off, {}), ("one-period delay", {**off, "delay": True}, {}), ("dead time 2 µs", {**off, "dead_time": True}, {"dead_time_s": 2e-6}),
                         ("temperature (40 °C at start)", {**off, "thermal": True}, {})):
        r = run(TwinOptions(**opt), **c)[0][-500:, 0]
        effects[name] = {"mean_i_d_a": float(r[:, 0].mean()), "mean_i_q_a": float(r[:, 1].mean()), "std_i_q_a": float(r[:, 1].std())}
    effects["ideal"] = {"mean_i_d_a": float(base[:, 0].mean()), "mean_i_q_a": float(base[:, 1].mean()), "std_i_q_a": float(base[:, 1].std())}
    ftab = {}
    for f in (None, Fault("resistance_asymmetry", 0.05, 0.5, 0), Fault("demagnetization", 0.05, 0.8), Fault("mechanical_ripple", 0.05, 0.05), Fault("current_gain", 0.05, 0.1, 1), Fault("current_offset", 0.05, 0.02, 2), Fault("open_phase", 0.05, 1.0, 0)):
        r, _, m, _ = run(TwinOptions(**{**off, "sensor_errors": True}), faults=[f])
        ma = np.stack(pmsm.abc_to_ab(*m[-500:, 0].T), -1)
        ftab[f.kind if f else "healthy"] = {"mean_torque_nm": float(r[-500:, 0, 2].mean()), "std_torque_nm": float(r[-500:, 0, 2].std()), "measured_current_modulus_std_a": float(np.hypot(*ma.T).std())}

    v, w4, same = common.verdict, max(r4.values()), digest[0] == digest[1]
    ok5 = healthy <= 1e-6 and open_i <= 1e-9
    data = {"P4": {"relative_error": r4, "limit": 1e-3, "pass": w4 <= 1e-3, "label": "uncalibrated"},
            "P5": {"healthy_nrms": healthy, "cases": n5, "open_phase_current_a": open_i, "limits": [1e-6, 1e-9], "pass": ok5, "longest_wait_for_zero_crossing_s": worst_wait},
            "P6": {"sha256": digest, "pass": same}, "effects": effects, "faults": ftab}
    body = f"""
| ID | Measured | Limit | Result |
|---|---|---|---|
| P4 | {w4 * 100:.1e} % of the temperature rise, worst of three step sizes (100 µs, 0.1 s, 10 s) | 0.1 % | {v(w4 <= 1e-3)} |
| P5, healthy | NRMS {healthy:.1e}, abc against dq, {n5} cases of the P1 grid | 1e-6 | {v(healthy <= 1e-6)} |
| P5, open phase | {open_i:.1e} A in the open phase, each of the three phases; the other two still carry up to {other:.0f} A | 1e-9 A | {v(open_i <= 1e-9)} |
| P6 | two runs with every error on: SHA-256 {digest[0][:12]}… and {digest[1][:12]}… | identical | {v(same)} |

The phase opens at the first zero crossing after the fault (here at most {worst_wait * 1e3:.1f} ms later).

## Size of each effect

Open loop at 150 rad/s, voltage of the point i_d = −60 A, i_q = 100 A, last 50 ms. Thermal values are **uncalibrated**.

| Effect | mean i_d (A) | mean i_q (A) | std i_q (A) |
|---|---|---|---|
""" + "\n".join(f"| {k} | {e['mean_i_d_a']:.1f} | {e['mean_i_q_a']:.1f} | {e['std_i_q_a']:.2f} |" for k, e in effects.items()) + """

The delay row differs because the voltage angle is compensated for 1.5 periods: without the delay that is one period too much.

| Fault at the F1 severity | mean torque (N·m) | std torque (N·m) | std of the measured current modulus (A) |
|---|---|---|---|
""" + "\n".join(f"| {k} | {e['mean_torque_nm']:.1f} | {e['std_torque_nm']:.2f} | {e['measured_current_modulus_std_a']:.2f} |" for k, e in ftab.items()) + """

`demagnetization` and `mechanical_ripple` are synthetic-only, uncalibrated amplitude. The torque ripple acts on the shaft, not on the electromagnetic torque, and at this imposed speed it is not visible."""
    common.write("mt2_effects", "MT2 — inverter, sensors, thermal model and faults", data, body, "python -m experiments.motor_twin.mt2_effects")


if __name__ == "__main__":
    main()
