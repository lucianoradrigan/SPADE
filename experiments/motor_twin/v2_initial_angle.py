"""V2 (2026-12-27): the initial angle with an incremental encoder (criteria.md, section 5.9).

    python -m experiments.motor_twin.v2_initial_angle run      # 1,000 conditions of `startup`, every case
    python -m experiments.motor_twin.v2_initial_angle report"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import dataclasses
import sys

import numpy as np

from driveflow.twin import randomize
from driveflow.twin.control import startup as st
from driveflow.twin.control.foc import design
from driveflow.twin.control.limits import bringup_torque
from driveflow.twin.plant import inverter, sensors
from driveflow.twin.plant.incremental import DryFrictionPlant, IncrementalEncoder
from driveflow.twin.plant.twin_plant import PERIOD_S, TwinPlant
from driveflow.twin.profile import MotorProfile
from experiments.motor_twin import common

PROFILE = MotorProfile.load("spade_pmsm_stock")
SI, FOC = PROFILE.si(), design(PROFILE)
HEAVY = common.HEAVY / "v2"
LOADS = ("none", "friction", "constant")
LOAD_SHARE = 0.5   # of the bring-up torque


def conditions(partition: str, index, load: str):
    """The machines of a partition at rest, with the load of this study and a random index position."""
    c = randomize.conditions(partition, index)
    rng = [np.random.default_rng([int(s), 3]) for s in c.seeds]
    share, sign, where = np.array([(g.uniform(0.0, LOAD_SHARE), g.choice([-1.0, 1.0]), g.uniform(-np.pi, np.pi)) for g in rng]).T
    c.load_nm = share * bringup_torque(FOC) * (0.0 if load == "none" else sign if load == "constant" else 1.0)
    c.t_load_s = np.zeros(c.n_env)
    return c, where


def episode(partition: str, index, load: str = "none", cfg: st.StartupConfig | None = None, index_present: bool = True, counts: int = 16384) -> dict:
    """Both methods in one run: the method "align" is judged when the alignment ends, and "index" at the end."""
    cfg = cfg or st.StartupConfig()
    c, where = conditions(partition, index, load)
    n = c.n_env
    if load == "constant":     # a brake holds the shaft until the current of the field is complete
        c.t_load_s = np.full(n, cfg.calibrate_s + cfg.ramp_s)
    plant = (DryFrictionPlant if load == "friction" else TwinPlant)(sensor=sensors.SensorConfig(encoder_counts=counts))
    out = plant.reset(PROFILE, c)
    enc = IncrementalEncoder(plant, where, index_present)
    seq = st.Startup(FOC, SI, n, enc.stored_angle(), cfg)
    turned, seen, latched = enc.read()
    keep = {k: np.zeros(n) for k in ("peak_a", "speed", "volts", "travel", "back", "time_s")}
    shaft, before, r = np.zeros(n), out.true.theta_e_rad / plant.p["pole_pairs"], {}
    while True:
        live = seq.phase < st.DONE
        if not live.any():
            break
        ua, ub, on = seq.step(out.measured, turned, seen, latched)
        volts = np.hypot(ua, ub) / (out.measured.v_dc_v / np.sqrt(3.0))
        out = plant.step_duty(np.stack(inverter.svpwm(*inverter.limit_circular(ua, ub, out.measured.v_dc_v), out.measured.v_dc_v), -1), on)
        turned, seen, latched = enc.read()
        mech = out.true.theta_e_rad / plant.p["pole_pairs"]
        shaft, before = shaft + sensors.wrap(mech - before), mech
        for k, v in {"peak_a": np.abs(out.true.i_abc_a).max(1), "speed": np.abs(out.true.omega_rad_s), "volts": volts, "travel": np.abs(shaft), "back": -shaft, "time_s": np.full(n, seq.k * PERIOD_S)}.items():
            keep[k] = np.where(live, np.maximum(keep[k], v), keep[k])
        if seq.k == seq.k_align:
            r |= {f"align_{k}": v.copy() for k, v in keep.items()} | {"align_reason": seq.align_reason.copy(), "followed": np.rad2deg(seq.followed), "align_error": np.rad2deg(sensors.wrap(seq.angle(turned) - out.true.theta_e_rad)), "align_omega": np.abs(out.true.omega_rad_s)}
        done = live & (seq.phase >= st.DONE)
        if done.any():
            e = np.rad2deg(sensors.wrap(seq.angle(turned) - out.true.theta_e_rad))
            r["index_error"] = np.where(done, e, r.get("index_error", np.zeros(n)))
    return r | {f"index_{k}": v for k, v in keep.items()} | {"index_reason": seq.reason, "jump": np.rad2deg(seq.jump), "load_nm": c.load_nm, "phase": seq.phase, "offset_error_a": np.abs(seq.offset - c.current_offset_a).max(1)}


def summary(r: dict, method: str) -> dict:
    ok = r[f"{method}_reason"] == 0
    e = np.abs(r[f"{method}_error"])
    return {"n": len(ok), "completed": int(ok.sum()), "reasons": {st.REASONS[k]: int((r[f"{method}_reason"] == k).sum()) for k in range(1, 6)}, "error_deg_median": float(np.median(e[ok])) if ok.any() else None, "error_deg_p95": float(np.percentile(e[ok], 95)) if ok.any() else None,
            "error_deg_worst": float(e[ok].max()) if ok.any() else None, **{k: float(r[f"{method}_{k}"].max()) for k in ("peak_a", "speed", "volts", "travel", "back", "time_s")}}


CASES = {"none": dict(load="none"), "friction": dict(load="friction"), "constant": dict(load="constant"), "none, no index": dict(load="none", index_present=False), "friction, no index": dict(load="friction", index_present=False),
         "no offset average": dict(load="none", cfg=st.StartupConfig(calibrate=False)), "no damping": dict(load="none", cfg=st.StartupConfig(damping_a_s=0.0)), "4000 counts": dict(load="none", counts=4000), "10000 counts": dict(load="none", counts=10000)}
MAIN = list(CASES)[:5]


def _job(job):
    name, first = job
    r = episode("startup", range(first, first + 125), **CASES[name])
    np.savez_compressed(HEAVY / f"{name.replace(' ', '_').replace(',', '')}_{first}.npz", **r)
    return name, first


def run():
    HEAVY.mkdir(parents=True, exist_ok=True)
    jobs = [(n, k) for n in CASES for k in range(0, 1000 if n in MAIN else 250, 125)]
    with cf.ProcessPoolExecutor(4) as pool:
        for done in pool.map(_job, jobs):
            print(*done, flush=True)
if __name__ == "__main__":
    {"run": run}[sys.argv[1]]()
