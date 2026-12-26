"""T3.4: why the C core of ``foc_tuned`` failed C1 and C2. Twenty `validation` conditions (seeds 20000-20019).

    python -m experiments.motor_twin.t3_parity

C1: the float64 controller is repeated with one float32 piece at a time. C2: two *Python*
controllers are compared with each other, as C2 compares C with Python; one of them has its voltage rounded
to float32."""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.gate import evidence
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import PERIOD_S, Measured, TwinPlant
from experiments.motor_twin import common
from experiments.motor_twin.mt4_gate1 import PROFILE, SI

STEPS = 4000
TUNED = tuple(json.loads((common.HEAVY / "mt6" / "chosen_a.json").read_text(encoding="utf-8"))["multipliers"])
CASES = {"designed": (1, 1, 1, 1, 1), "foc_tuned": TUNED, "only its ki": (1, 1, TUNED[2], 1, 1), "only its speed gains": (1, 1, 1, *TUNED[3:]), "ki x 5": (1, 1, 5, 1, 1), "start of T3: ki x 5, kp_w x 3.6, ki_w x 10": (1, 1, 5, 3.6, 10)}


def currents32(r):
    """i_d, i_q with the float32 operations of ``current_loop``."""
    f = np.float32
    al, be = (f(2) * r["i_a"] - r["i_b"] - r["i_c"]) * (f(1) / f(3)), (r["i_b"] - r["i_c"]) * f(0.577350269189626)
    s, c = np.sin(r["theta_e"]), np.cos(r["theta_e"])
    return (c * al + s * be).astype(float), (c * be - s * al).astype(float)


def integrator_error(meas, omega_ref, values, foc) -> dict:
    """Largest error of the q integrator, and what it is when the exact integrator gets only the core's
    current references, or only the core's measured currents."""
    n = meas.shape[1]
    ctrl, core, refs = FocController(foc, n), cbridge.CoreBatch(values, n), np.float32(omega_ref).astype(float)
    k_q = foc.ki_q * foc.period_s
    by_ref, by_cur, worst = np.zeros(n), np.zeros(n), np.zeros((4, n))
    for k in range(len(meas)):
        r = meas[k]
        m = Measured(k * PERIOD_S, np.stack([r["i_a"], r["i_b"], r["i_c"]], -1).astype(float), *(r[f].astype(float) for f in ("theta_e", "omega_m", "v_dc", "temp_c")))
        ctrl.step(m, refs)
        core.step_packed(r, refs)
        exact = pmsm.ab_to_dq(*pmsm.abc_to_ab(*m.i_abc_a.T), m.theta_e_rad)[1]
        by_ref += k_q * (core.field("i_q_ref") - ctrl.i_q_ref)
        by_cur -= k_q * (currents32(r)[1] - exact)
        total = core.field("int_q") - ctrl.int_q
        worst = np.maximum(worst, np.abs([total, by_ref, by_cur, total - by_ref - by_cur]))
    return dict(zip(("total_v", "from_references_v", "from_measured_currents_v", "rest_v"), map(float, worst.max(1))))


def twin_runs(c, foc, rounded: bool) -> np.ndarray:
    plant, ctrl = TwinPlant(), FocController(foc, c.n_env)
    out, rows = plant.reset(PROFILE, c), []
    for k in range(STEPS):
        u = ctrl.step(out.measured, c.omega_ref_rad_s)
        if rounded:
            u = tuple(np.float32(v).astype(float) for v in u)
        out = plant.step(u)
        rows.append(out.true.i_q_a)
    return np.array(rows)


def case(item) -> dict:
    name, mult = item
    c = randomize.conditions("validation", range(20))
    foc = design(PROFILE).scaled(mult)
    values = cbridge.params_values(foc, SI)
    meas = evidence.record(PROFILE, c, STEPS, foc)
    live = np.arange(STEPS)[:, None] < c.duration_s / PERIOD_S
    pct = lambda a, b: 100 * float(np.sqrt((((a - b) ** 2) * live).sum(0) / live.sum(0)).max()) / SI["i_max"]
    a = twin_runs(c, foc, False)
    return {"case": name, "multipliers": mult, "C1": float(evidence.open_loop_error(meas, c.omega_ref_rad_s, values, foc).max()), "integrator": integrator_error(meas, c.omega_ref_rad_s, values, foc),
            "c_against_python_pct": pct(evidence.closed_loop(PROFILE, c, STEPS, cbridge.CoreBatch(values, 20))[..., 0], a), "python_against_python_pct": pct(twin_runs(c, foc, True), a)}


def main():
    with cf.ProcessPoolExecutor(2) as pool:
        rows = list(pool.map(case, CASES.items()))
    body = "| Gains | C1 | Error of the q integrator | from the current references | from the measured currents | C2 i_q: C against Python | Python against itself, voltage rounded to float32 |\n|---|---|---|---|---|---|---|\n" + "\n".join(
        f"| {r['case']} | {r['C1']:.1e} | {r['integrator']['total_v']:.1e} V | {r['integrator']['from_references_v']:.1e} V | {r['integrator']['from_measured_currents_v']:.1e} V | {r['c_against_python_pct']:.2f} % | {r['python_against_python_pct']:.2f} % |" for r in rows)
    common.write("t3_parity", "T3 — why `foc_tuned` failed its parity", {"rows": rows, "steps": STEPS, "conditions": 20}, body, "python -m experiments.motor_twin.t3_parity")


if __name__ == "__main__":
    main()
