"""W1 (2026-12-27): false alarms of the detector on a healthy machine by load (finding AI-N88). Exploratory, seeds of `tuning`.

The loop is the one that already existed: `TwinPlant`, the C controller and the C detector. The bench is not used.

    python -m experiments.motor_twin.w1_detector_no_load"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import concurrent.futures as cf

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.export import artifact
from driveflow.twin.library import SHIPPED
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import Conditions, TwinPlant
from experiments.motor_twin import common

LOADS, SPEEDS, SEEDS = (0.0, 5.0, 20.0, 60.0), (60.0, 130.0, 200.0, 270.0), (19900, 19901)
SETTLE, STEPS = 10000, 50000


def episode(job) -> dict:
    load, speed, seed = job
    art, one = artifact.load(SHIPPED / "foc"), lambda v: np.array([v], dtype=float)
    c = Conditions(n_env=1, omega_ref_rad_s=one(speed), load_nm=one(load), t_load_s=one(0), duration_s=one(5), seeds=np.array([seed]), omega0_rad_s=one(speed), current_offset_a=np.array([[2.0, -1.0, 1.0]]), current_gain=np.array([[0.005, -0.005, 0.0]]), encoder_offset_rad=one(np.deg2rad(0.5)), dead_time_s=one(1e-6), current_noise_a=one(1.0))
    plant, ctrl, residual, detector = TwinPlant(), artifact.core(art), cbridge.ResidualC(art["detector"]), cbridge.DetectorC(art["detector"])
    out, scores = plant.reset(art["profile"], c), []
    for k in range(STEPS):
        m = out.measured
        packed = cbridge.pack_measured(m, 0)
        duty, enable = ctrl.step_packed(packed, speed)
        w = residual.step(packed, pmsm.abc_to_ab(*(duty[0] * float(m.v_dc_v[0]))), speed, (ctrl.ctrl[0].i_d_ref, ctrl.ctrl[0].i_q_ref))
        if w is not None and k > SETTLE:             # the healthy reference is learned with the motor settled
            s = detector.window(w)
            if s >= 0:
                scores.append(float(s))
        out = plant.step_duty(duty, enable & cbridge.OUT_VALID)
    return {"load_nm": load, "speed_rad_s": speed, "seed": seed, "windows": len(scores), "over": sum(s > 1 for s in scores)}


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--workers", type=int, default=5)
    a = a.parse_args()
    with cf.ProcessPoolExecutor(a.workers) as pool:
        rows = list(pool.map(episode, [(ld, sp, s) for ld in LOADS for sp in SPEEDS for s in SEEDS]))
    by = [{"load_nm": ld, "runs": sum(r["load_nm"] == ld for r in rows), "runs_with_alarm": sum(r["over"] > 0 for r in rows if r["load_nm"] == ld), "windows": sum(r["windows"] for r in rows if r["load_nm"] == ld), "over": sum(r["over"] for r in rows if r["load_nm"] == ld)} for ld in LOADS]
    lines = ["| Load | Healthy runs | Runs with a false alarm | Windows | Over the limit |", "|---|---|---|---|---|"] + [f"| {b['load_nm']:g} N·m | {b['runs']} | {b['runs_with_alarm']} | {b['windows']} | {b['over']} ({100 * b['over'] / b['windows']:.1f} %) |" for b in by]
    body = "\n".join(lines) + """

**Exploratory**, not a criterion: a few runs with seeds of `tuning`, sensors in the middle of their ranges. It shows where the false alarms are, not their rate.

The rate published for the detector (0.6 % of windows on `faults_test`) is an average over loads from 0 to 70 % of the torque: almost no condition there has zero load, so this was hidden. The detector was not changed. The test bench has no opinion below 30 A of i_q, out of 20–280 rad/s, or while the operating point changes, and says so."""
    common.write("w1_detector_no_load", "W1: the detector without load (AI-N88)", {"by_load": by, "rows": rows}, body, "python -m experiments.motor_twin.w1_detector_no_load")


if __name__ == "__main__":
    main()
