"""MT1: the PMSM of the twin against pmsm_v1 (P1), against a converged solution (P2), its energy balance
(P3), NumPy against TensorFlow, and its cost per step. Run: python -m experiments.motor_twin.mt1_plant"""

from __future__ import annotations

import time
import warnings

import numpy as np
from scipy.integrate import solve_ivp

from driveflow.control.classical import pmsm_foc
from driveflow.sim.solvers import ScipySolveIvpSolver
from driveflow.twin.plant import pmsm
from driveflow.twin.profile import MotorProfile
from experiments.motor_twin import common

DT, STEPS = 1e-4, 300
OMEGAS, CURRENTS = (0.0, 100.0, 200.0, 300.0, 400.0), (50.0, 120.0, 200.0, 280.0, 390.0)


def nrms(err, ref) -> float:
    return float(np.sqrt(np.mean(np.sum(np.square(err), axis=-1))) / np.sqrt(np.mean(np.sum(np.square(ref), axis=-1))))


def grid(p1: dict):
    """(omega, i_s, sign, u_d, u_q) with the modulus under 165 V, and the combinations left out."""
    ok, out = [], []
    for w in OMEGAS:
        for i_s in CURRENTS:
            for sign in (1, -1):
                i_d, i_q = pmsm_foc.mtpa_id_iq(i_s)
                u_d, u_q = pmsm.steady_voltage_dq(i_d, sign * i_q, w, {k: float(v[0]) for k, v in p1.items()})
                (ok if np.hypot(u_d, u_q) < 165.0 else out).append((w, i_s, sign, float(u_d), float(u_q)))
    return ok, out


def share_rhs(system):
    shared = {}

    def rhs(t, y, *args):
        new = system._system_equation(t, y, *args)
        out = shared.setdefault("array", new)
        out[:] = new
        return out

    system._ode_solver.set_system_equation(rhs, None)


def spade_run(w0, u_d, u_q, shared_rhs=False):
    """pmsm_v1's own system with RK45 at 1e-9, from zero current at speed w0.

    ``shared_rhs`` reproduces finding S-26: until 2026-12-27 SCMLSystem returned one shared array from every
    right-hand-side call, and SciPy's RK45 keeps a reference to it as its stored derivative, so the step
    control was corrupted. By default the solver runs as SPADE calls it."""
    system = pmsm_foc.build_pmsm_system(ode_solver=ScipySolveIvpSolver(method="RK45", rtol=1e-9, atol=1e-9))
    if shared_rhs:
        share_rhs(system)
    system.seed(np.random.SeedSequence(0))
    system.reset()
    system._ode_solver.set_initial_value(np.array([w0, 0.0, 0.0, 0.0]), 0)
    half = pmsm_foc.U_SUPPLY / 2
    rows = []
    for _ in range(STEPS):
        s = system.simulate(np.array([u_d, u_q]) / half) * system.limits
        rows.append([s[system.CURRENTS_IDX[3]], s[system.CURRENTS_IDX[4]], s[system.OMEGA_IDX]])
    return np.array(rows)


def twin_run(p, x0, u, hold):
    x, rows = x0, []
    for _ in range(STEPS):
        x = pmsm.rk4_step(x, u, p, DT, hold=hold)
        rows.append(np.stack(x, -1))
    return np.array(rows)  # (steps, n, 4)


def main():
    si = MotorProfile.load("spade_pmsm_stock").si()
    base = pmsm.params_from_si(si)
    ok, out = grid(base)
    n = len(ok)
    w0, u_d, u_q = np.array([g[0] for g in ok]), np.array([g[3] for g in ok]), np.array([g[4] for g in ok])
    zero = np.zeros(n)

    # P1: pmsm_v1 has 5 kg·m² of load inertia, no friction and a dq hold
    p = pmsm.params_from_si(si, n, j=si["j_rotor"] + pmsm_foc.LOAD_INERTIA, b=0.0)
    twin = twin_run(p, (zero, zero, w0, zero), (u_d, u_q), "dq")
    rows1 = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for k, g in enumerate(ok):
            ref = spade_run(g[0], g[3], g[4])
            rows1.append({"omega_rad_s": g[0], "i_s_a": g[1], "sign": g[2], "nrms_current": nrms(twin[:, k, :2] - ref[:, :2], ref[:, :2]),
                          "nrms_omega": nrms(twin[:, k, 2:3] - ref[:, 2:3], ref[:, 2:3]), "peak_current_a": float(np.hypot(ref[:, 0], ref[:, 1]).max())})
            raw = spade_run(g[0], g[3], g[4], shared_rhs=True)
            rows1[-1]["nrms_current_shared_array"] = nrms(raw[:, :2] - ref[:, :2], ref[:, :2])
            rows1[-1]["nrms_omega_shared_array"] = nrms(raw[:, 2:3] - ref[:, 2:3], ref[:, 2:3])
    worst1 = max(max(r["nrms_current"], r["nrms_omega"]) for r in rows1)
    worst_shared = max(max(r["nrms_current_shared_array"], r["nrms_omega_shared_array"]) for r in rows1)

    # P2: the twin as it is used (stator-frame hold, its own inertia and friction) against DOP853 at 1e-11
    rows2 = []
    for hold in ("ab", "dq"):
        p2 = pmsm.params_from_si(si, n)
        u = pmsm.dq_to_ab(u_d, u_q, 0.0) if hold == "ab" else (u_d, u_q)
        tw = twin_run(p2, (zero, zero, w0, zero), u, hold)
        for k, g in enumerate(ok):
            pk = {a: float(b[k]) for a, b in p2.items()}
            uk = (float(u[0][k]), float(u[1][k]))
            sol = solve_ivp(lambda t, x: pmsm.f(tuple(x), uk, pk, np, hold), (0, DT * STEPS), [0.0, 0.0, g[0], 0.0], method="DOP853", rtol=1e-11, atol=1e-11,
                            t_eval=DT * np.arange(1, STEPS + 1))
            ref = sol.y.T
            rows2.append({"hold": hold, "omega_rad_s": g[0], "i_s_a": g[1], "sign": g[2], "nrms_current": nrms(tw[:, k, :2] - ref[:, :2], ref[:, :2]), "nrms_omega": nrms(tw[:, k, 2:3] - ref[:, 2:3], ref[:, 2:3])})
    worst2 = max(max(r["nrms_current"], r["nrms_omega"]) for r in rows2)

    # P3: driven run, braking run, free run-down (no voltage applied: terminals shorted; and open terminals = zero current)
    p3 = pmsm.params_from_si(si, 3, t_load_nm=[40.0, -40.0, 0.0])
    x = tuple(np.array(v) for v in ([0.0] * 3, [0.0] * 3, [50.0, 250.0, 200.0], [0.0] * 3)) + tuple(np.zeros(3) for _ in range(5))
    e0 = sum(pmsm.stored_energy_j(x, p3))
    for _ in range(3000):
        ud, uq = pmsm.steady_voltage_dq(np.array([-90.0, -60.0, 0.0]), np.array([120.0, -90.0, 0.0]), x[2], p3)
        ud, uq = ud * [1, 1, 0], uq * [1, 1, 0]
        x = pmsm.rk4_step(x, pmsm.dq_to_ab(ud, uq, x[3]), p3, DT, rhs=pmsm.f_energy)
    e1 = sum(pmsm.stored_energy_j(x, p3))
    residual = np.abs(x[4] - x[5] - x[6] - x[7] - (e1 - e0))
    throughput = np.maximum(x[8], np.abs(x[5]) + np.abs(x[6]) + np.abs(x[7]))  # the run-down has no input energy
    p3_rel = residual / throughput
    coast_monotone = bool(e1[2] < e0[2])

    # NumPy against TensorFlow, one period, and the gradient against finite differences
    import tensorflow as tf

    rng = np.random.default_rng(7)
    m = 256
    xr = (rng.uniform(-300, 100, m), rng.uniform(-300, 300, m), rng.uniform(-400, 400, m), rng.uniform(-3, 3, m))
    ur = (rng.uniform(-190, 190, m), rng.uniform(-190, 190, m))
    pr = pmsm.params_from_si(si, m, t_load_nm=rng.uniform(-50, 50, m))
    a = np.stack(pmsm.rk4_step(xr, ur, pr, DT))
    tp = {k: tf.constant(v) for k, v in pr.items()}
    b = np.stack([v.numpy() for v in pmsm.rk4_step(tuple(tf.constant(v) for v in xr), tuple(tf.constant(v) for v in ur), tp, DT, xp=tf)])
    tf_rel = float(np.max(np.abs(a - b) / np.maximum(np.abs(a), 1e-9 * np.max(np.abs(a), axis=1, keepdims=True))))
    ut = tf.constant(ur[0])
    with tf.GradientTape() as tape:
        tape.watch(ut)
        loss = tf.reduce_sum(pmsm.rk4_step(tuple(tf.constant(v) for v in xr), (ut, tf.constant(ur[1])), tp, DT, xp=tf)[1])
    g = tape.gradient(loss, ut).numpy()
    h = 1e-2
    fd = (pmsm.rk4_step(xr, (ur[0] + h, ur[1]), pr, DT)[1] - pmsm.rk4_step(xr, (ur[0] - h, ur[1]), pr, DT)[1]) / (2 * h)
    grad_rel = float(np.max(np.abs(g - fd)) / np.max(np.abs(fd)))

    cost = {}
    for m in (1, 1000, 2000):
        pc = pmsm.params_from_si(si, m)
        x = tuple(np.zeros(m) for _ in range(4))
        u = (np.full(m, 5.0), np.full(m, 5.0))
        reps = 300
        best = np.inf
        for _ in range(3):
            t0 = time.perf_counter()
            for _ in range(reps):
                x = pmsm.rk4_step(x, u, pc, DT)
            best = min(best, time.perf_counter() - t0)
        cost[m] = best / reps / m * 1e6

    data = {
        "P1": {"worst_nrms": worst1, "first_run_worst_nrms_with_shared_array": 3.39e-05, "spade_rk45_own_error_shared_array": worst_shared, "limit": 1e-6, "pass": worst1 <= 1e-6, "cases": rows1},
        "P2": {"worst_nrms": worst2, "limit": 1e-5, "pass": worst2 <= 1e-5, "cases": rows2},
        "P3": {"relative_residual": dict(zip(("driven", "braking", "shorted_run_down"), p3_rel.tolist())), "limit": 1e-3, "pass": bool(p3_rel.max() <= 1e-3), "run_down_loses_energy": coast_monotone},
        "tensorflow": {"max_relative_difference": tf_rel, "limit": 1e-12, "pass": tf_rel <= 1e-12, "gradient_vs_finite_differences": grad_rel},
        "left_out_of_grid": [{"omega_rad_s": o[0], "i_s_a": o[1], "sign": o[2], "voltage_modulus_v": float(np.hypot(o[3], o[4]))} for o in out],
        "cost_us_per_step_and_env": cost,
    }
    v = common.verdict
    left = "; ".join(f"{o[0]:.0f} rad/s, {o[1]:.0f} A, {'+' if o[2] > 0 else '−'} ({np.hypot(o[3], o[4]):.0f} V)" for o in out)
    body = f"""
| ID | Measured (worst case) | Limit | Result |
|---|---|---|---|
| P1 | NRMS {worst1:.2e} against `pmsm_v1` with RK45 at 1e-9, {n} cases | 1e-6 | {v(worst1 <= 1e-6)} |
| P2 | NRMS {worst2:.2e} against DOP853 at 1e-11, {n} cases × 2 holds | 1e-5 | {v(worst2 <= 1e-5)} |
| P3 | {p3_rel.max() * 100:.2e} % (driven {p3_rel[0]:.1e}, braking {p3_rel[1]:.1e}, shorted run-down {p3_rel[2]:.1e}) | 0.1 % | {v(p3_rel.max() <= 1e-3)} |
| TensorFlow | relative difference {tf_rel:.1e} per step; gradient against finite differences {grad_rel:.1e} | 1e-12 per step | {v(tf_rel <= 1e-12)} |

- **P1, declared:** the first run failed (NRMS 3.39e-05). The cause was the reference, not the twin: `SCMLSystem` returned one shared array from its right-hand side, which corrupted the step control of SciPy's RK45 (finding **S-26**). Corrected on 2026-12-27: the table uses the solver as SPADE calls it. With the shared array, RK45 at 1e-9 is off by up to {worst_shared:.1e} from itself without the defect.
- **Grid:** {n} of {n + len(out)} combinations fit under 165 V of modulus. Left out: {left}.
- **Run-down:** the energy of the unpowered motor only falls ({'yes' if coast_monotone else 'NO'}). Its residual is relative to the dissipated energy, because it has no input energy.
- **Cost:** {cost[1]:.0f} µs per step for one motor; {cost[1000]:.2f} µs per step and motor in a batch of 1,000; {cost[2000]:.2f} µs in a batch of 2,000 (NumPy, shared machine).
"""
    common.write("mt1_plant", "MT1 — PMSM plant", data, body, "python -m experiments.motor_twin.mt1_plant")


if __name__ == "__main__":
    main()
