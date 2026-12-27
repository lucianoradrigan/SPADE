"""U2, post-hoc: why the worst of 100 fresh `validation` conditions passes the 0.1 % of C2. It changes no criterion.

    python -m experiments.motor_twin.u2_diagnosis wide   # C1 over the 1,000 `validation` conditions
    python -m experiments.motor_twin.u2_diagnosis report"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import sys

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.control.foc import FocController
from driveflow.twin.export import artifact
from driveflow.twin.gate import evidence
from driveflow.twin.library import SHIPPED
from driveflow.twin.plant.sensors import SensorConfig
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import PERIOD_S, Measured, TwinPlant
from experiments.motor_twin import common

HEAVY = common.HEAVY / "u2"
CASES = {"C2: encoder not quantized, ADC quantized": SensorConfig(encoder_counts=None), "nothing quantized": SensorConfig(encoder_counts=None, quantize=False)}


class Rounded:
    """The Python controller with its voltage rounded to float32: two float64 controllers, no C."""

    def __init__(self, *a):
        self.c = FocController(*a)

    def step(self, m, ref):
        return tuple(np.float32(v).astype(float) for v in self.c.step(m, ref))


def _job(job):
    kind, idx = job
    art = artifact.load(SHIPPED / "foc")
    c, values, si = randomize.conditions("validation", idx), art["controller"], art["profile"].si()
    foc, _ = evidence.reference(values)
    last = np.ceil(c.duration_s / PERIOD_S).astype(int)
    steps = int(last.max())
    if kind == "C1":
        return kind, idx, evidence.open_loop_error(evidence.record(art["profile"], c, steps, foc), c.omega_ref_rad_s, values, foc)
    who, sensor = kind
    a = evidence.closed_loop(art["profile"], c, steps, FocController(foc, c.n_env), CASES[sensor])
    b = evidence.closed_loop(art["profile"], c, steps, cbridge.CoreBatch(values, c.n_env) if who == "C" else Rounded(foc, c.n_env), CASES[sensor])
    live = np.arange(steps)[:, None] < last
    d = (a[..., 0] - b[..., 0]) * live
    return kind, idx, np.stack([100 * np.sqrt((d**2).sum(0) / last) / si["i_max"], np.abs(d).argmax(0) * PERIOD_S])


class Ramp32(FocController):
    """The Python controller with one float32 piece: the ramp of the speed reference, accumulated as the core does."""

    def _speed(self, omega, omega_ref, v_dc):
        p, f = self.par, np.float32
        step, w = f(p.accel_max * p.period_s * p.speed_divider), f(self.w_ref)
        after = (w + np.clip(f(omega_ref) - w, -step, step)).astype(float)
        self.w_ref = after - np.clip(omega_ref - after, -float(step), float(step))   # super() adds the step again
        super()._speed(omega, omega_ref, v_dc)
        self.w_ref = after


def _c1_wide(idx):
    """Per condition: C1, the share of the voltage taken by d at its worst period, that time, and the largest error of the
    speed reference of the core (rad/s)."""
    art = artifact.load(SHIPPED / "foc")
    c, values = randomize.conditions("validation", idx), art["controller"]
    foc, _ = evidence.reference(values)
    n, steps = c.n_env, int(np.ceil(c.duration_s / PERIOD_S).max())
    meas = evidence.record(art["profile"], c, steps, foc)
    ctrl, core, refs = FocController(foc, n), cbridge.CoreBatch(values, n), np.float32(c.omega_ref_rad_s).astype(float)
    worst, ramp = np.zeros((3, n)), np.zeros(n)
    for k in range(steps):
        r, m = meas[k], _measured(meas[k], k)
        ua, ub = ctrl.step(m, refs)
        a, b = pmsm.abc_to_ab(*(core.step_packed(r, refs)[0].T * m.v_dc_v))
        v = ctrl.log["v_max_v"]
        e = np.hypot(a - ua, b - ub) / v
        worst = np.where(e > worst[0], np.stack([e, np.abs(ctrl.log["u_d_v"]) / v, np.full(n, k * PERIOD_S)]), worst)
        ramp = np.maximum(ramp, np.abs(core.field("w_ref") - ctrl.w_ref))
    return np.concatenate([worst, ramp[None]])


def _measured(r, k):
    return Measured(k * PERIOD_S, np.stack([r["i_a"], r["i_b"], r["i_c"]], -1).astype(float), *(r[x].astype(float) for x in ("theta_e", "omega_m", "v_dc", "temp_c")))


def _ramp_only(idx):
    """Python float64 against Python with only the ramp in float32: the C1 that this one piece causes."""
    art = artifact.load(SHIPPED / "foc")
    c = randomize.conditions("validation", idx)
    foc, _ = evidence.reference(art["controller"])
    steps = int(np.ceil(c.duration_s / PERIOD_S).max())
    meas = evidence.record(art["profile"], c, steps, foc)
    a, b, refs, worst = FocController(foc, c.n_env), Ramp32(foc, c.n_env), np.float32(c.omega_ref_rad_s).astype(float), np.zeros(c.n_env)
    for k in range(steps):
        m = _measured(meas[k], k)
        ua, ub = a.step(m, refs), b.step(m, refs)
        worst = np.maximum(worst, np.hypot(ua[0] - ub[0], ua[1] - ub[1]) / a.log["v_max_v"])
    return worst


def wide():
    with cf.ProcessPoolExecutor(3) as pool:
        w = np.concatenate(list(pool.map(_c1_wide, [list(range(k, min(k + 84, 1000))) for k in range(0, 1000, 84)])), axis=1)
        bad = [int(k) for k in np.flatnonzero(w[0] > 1e-5)]
        only = np.concatenate(list(pool.map(_ramp_only, [bad[0::3], bad[1::3], bad[2::3]])))
    HEAVY.mkdir(parents=True, exist_ok=True)
    np.savez(HEAVY / "c1_validation.npz", w=w, bad=np.array(bad[0::3] + bad[1::3] + bad[2::3]), only=only)
    print(len(bad), w[0].max(), dict(zip(bad[0::3] + bad[1::3] + bad[2::3], only)))


def _loop(k):
    art = artifact.load(SHIPPED / "foc")
    c = randomize.conditions("validation", [k])
    d = evidence.loop_difference(art["profile"], art["controller"], c, int(np.ceil(c.duration_s / PERIOD_S).max()), None)
    return d["i_q_rmse_pct_of_i_max"], d["omega_rmse_pct_of_nominal"]


def main():
    saved = np.load(HEAVY / "c1_validation.npz")
    w, only = saved["w"], dict(zip(saved["bad"].tolist(), saved["only"]))
    bad = np.flatnonzero(w[0] > 1e-5)
    with cf.ProcessPoolExecutor(3) as pool:
        loop = dict(zip(bad.tolist(), pool.map(_loop, bad.tolist())))
    parts = [list(range(20, 70)), list(range(70, 120))]
    first, second = CASES
    kinds = [("C", first), ("Python", first), ("C", second), "C1"]
    with cf.ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(_job, [(k, p) for k in kinds for p in parts]))
    get = lambda k: np.concatenate([r for kk, _, r in rows if kk == k], axis=-1)
    c2, py, none, c1 = get(kinds[0]), get(kinds[1]), get(kinds[2]), get("C1")
    cond = randomize.conditions("validation", range(20, 120))
    order = np.argsort(-c2[0])[:6]
    table = "\n".join(f"| {20020 + k} | {c2[0, k]:.3f} % | {py[0, k]:.3f} % | {none[0, k]:.4f} % | {c1[k]:.1e} | {cond.omega_ref_rad_s[k]:.0f} rad/s, {cond.load_nm[k]:.0f} N·m | {c2[1, k]:.3f} of {cond.duration_s[k]:.2f} s |" for k in order)
    over = int((c2[0] > 0.1).sum())
    body = f"""Post-hoc, designed FOC, `validation` seeds 20020–20119. It explains [`u2_c2.md`](u2_c2.md); it changes no criterion, limit or verdict.

**{over} of 100 conditions are above 0.1 % of i_q.** Median {np.median(c2[0]):.4f} %, 95th percentile {np.percentile(c2[0], 95):.4f} %, worst {c2[0].max():.3f} %.

| Seed | C against Python (C2) | Python against itself, voltage rounded to float32 | C against Python, nothing quantized | C1 of that condition | Point | Largest difference at |
|---|---|---|---|---|---|---|
{table}

| Over the 100 conditions | Worst |
|---|---|
| C against Python, C2 | {c2[0].max():.3f} % |
| Python against itself, voltage rounded to float32 (no C code) | {py[0].max():.3f} % |
| C against Python, nothing quantized | {none[0].max():.4f} % |
| C1, same inputs to both (limit 1e-5) | {c1.max():.1e} |

## C1 over the 1,000 `validation` conditions (finding S-28)

**{len(bad)} of 1,000 conditions have at least one period above 1e-5.** Median {np.median(w[0]):.1e}, worst {w[0].max():.1e} of V_dc/√3. Criterion C1 is defined on seeds 20000–20019, where it passes.

| Seed | C1 | Only the speed ramp in float32, no C | Voltage taken by the d axis | At | C2 of that condition: i_q; ω |
|---|---|---|---|---|---|
{chr(10).join(f"| {20000 + k} | {w[0, k]:.1e} | {only[k]:.1e} | {100 * w[1, k]:.2f} % | {w[2, k]:.3f} s | {loop[int(k)][0]:.3f} %; {loop[int(k)][1]:.4f} % |" for k in bad[np.argsort(-w[0, bad])])}

- **The three largest (about 1e-4)** come from the ramp of the speed reference. The core adds its steps in float32 without the compensation its integrators have, and the third column shows that this piece alone gives the same size of error. C1 has no feedback, so the integrators keep it until the end.
- **20613** also reacts to that piece, but not with the same size: a different anti-windup decision. Its cause was not isolated.
- **The other six** happen with the voltage saturated and more than 99.9 % of it taken by the d axis. What is left for q is then very sensitive to the last digit of the d voltage. This is consistent with the numbers and was not isolated.
- **Size:** 1.2e-4 is {1.2e-4 * 330 / 3**0.5:.3f} V of the {330 / 3**0.5:.0f} V available. In closed loop {sum(v[0] > 0.1 for v in loop.values())} of these ten are above the 0.1 % of C2 (worst {max(v[0] for v in loop.values()):.3f} %). C2 was measured only on these ten, the 20 of the gate and the 100 of the confirmation.
- **Not corrected.** It needs a change in `csrc/spade_ctrl.c`, which invalidates the C2000 kit and all the evidence of the artifacts."""
    common.write("u2_diagnosis", "U2 — post-hoc: the worst conditions of C2", {"label_2": "post-hoc", "seeds": [20020, 20119], "c2_pct": c2[0], "python_rounded_pct": py[0], "nothing_quantized_pct": none[0], "c1": c1, "above_limit": over, "c1_validation": w[0], "c1_validation_above_limit": len(bad), "c1_ramp_only": {str(20000 + k): v for k, v in only.items()}, "c2_of_those": {str(20000 + k): v for k, v in loop.items()}}, body, "python -m experiments.motor_twin.u2_diagnosis")


if __name__ == "__main__":
    {"wide": wide, "report": main}[sys.argv[1]]()
