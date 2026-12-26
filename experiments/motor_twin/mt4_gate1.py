"""MT4: the envelope against the twin, and gate 1 (E1–E5) of a controller on a partition.

    python -m experiments.motor_twin.mt4_gate1 envelope
    python -m experiments.motor_twin.mt4_gate1 validation
    python -m experiments.motor_twin.mt4_gate1 test      # once per frozen controller: refuses to repeat

Conditions run in two processes. ``test`` also stores the current references of each condition, the
profile that criterion R1 replays."""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import subprocess
import sys
import time

import numpy as np

from driveflow.twin import randomize, sweep
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.control.mtpa import mtpa_id_iq
from driveflow.twin.envelope import mtpa_envelope
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import Conditions, TwinOptions, TwinPlant
from driveflow.twin.profile import MotorProfile
from experiments.motor_twin import common

PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()
WORKERS = 2


def _worker(job):
    partition, idx, params, residual, record, i_ref = job
    cond = randomize.conditions(partition, idx)
    return idx, sweep.run_group(PROFILE, cond, lambda n: FocController(params, n, residual), record_refs=record, i_ref=i_ref)


def sweep_partition(partition: str, params, residual=None, record=False, index=None, i_refs=None):
    """(conditions, metrics, references by group), the groups spread over two processes."""
    cond = randomize.conditions(partition, index)
    base = np.arange(cond.n_env) if index is None else np.asarray(index)
    groups = sweep.groups(cond.duration_s)[::-1]
    jobs = [(partition, base[g], params, residual, record, None if i_refs is None else i_refs[k]) for k, g in enumerate(groups)]
    out, refs = {}, [None] * len(groups)
    with cf.ProcessPoolExecutor(WORKERS) as pool:
        for k, (g, (_, res)) in enumerate(zip(groups, pool.map(_worker, jobs))):
            refs[k] = res.pop("refs", None)
            for key, v in res.items():
                out.setdefault(key, np.empty(cond.n_env, dtype=v.dtype))[g] = v
    return cond, out, refs


def table(ev: dict) -> str:
    v = common.verdict
    n = ev["conditions"]
    return f"""| ID | Measured | Limit | Beyond the limit | Result |
|---|---|---|---|---|
| E1 | {ev['E1']['value']} divergences or NaN | 0 of {n:,} | {ev['E1']['beyond']} | {v(ev['E1']['pass'])} |
| E2 | largest true peak {ev['E2']['value']:.1f} A | {ev['E2']['limit']:.0f} A in 100 % | {ev['E2']['beyond']} | {v(ev['E2']['pass'])} |
| E3 | {100 * ev['E3']['value']:.2f} % of the conditions inside max(2 %, 2 rad/s) | ≥ 99 % | {ev['E3']['beyond']} | {v(ev['E3']['pass'])} |
| E4 | {100 * ev['E4']['value']:.2f} % of the conditions under 12 A of i_q ripple (worst {ev['E4']['worst_a']:.1f} A) | ≥ 99 % | {ev['E4']['beyond']} | {v(ev['E4']['pass'])} |
| E5 | hottest winding {ev['E5']['value']:.0f} °C after the declared cycle, **uncalibrated** | {ev['E5']['limit']:.0f} °C in 100 % | {ev['E5']['beyond']} | {v(ev['E5']['pass'])} |"""


def envelope():
    """20 operating points on the envelope: the twin, in current control at that speed, must give the torque
    and need the voltage the envelope says."""
    w = np.linspace(0.0, 400.0, 20)
    v_max = 0.95 * SI["v_dc"] / np.sqrt(3.0)
    t_env, i_s = mtpa_envelope(SI, w, SI["i_max"], v_max)
    n = len(w)
    plant = TwinPlant(TwinOptions(dead_time=False, sensor_errors=False, thermal=False))
    out = plant.reset(PROFILE, Conditions(n, plant={"j": 1e9}, omega0_rad_s=w))
    foc = FocController(design(PROFILE), n)
    ref = mtpa_id_iq(i_s, SI)
    rows = []
    for k in range(2000):
        out = plant.step(foc.step(out.measured, None, i_ref=ref))
        rows.append([out.true.torque_nm, np.hypot(foc.log["u_d_v"], foc.log["u_q_v"]), np.hypot(out.true.i_d_a, out.true.i_q_a)])
    t, u, i = np.array(rows)[-500:].mean(0)
    err_t = np.abs(t - t_env) / t_env.max()
    ok = bool(err_t.max() <= 0.01 and (u <= SI["v_dc"] / np.sqrt(3.0)).all())
    body = f"The envelope is the constant-torque (MTPA) region at I_max = 240 A with 95 % of V_dc/√3 ({v_max:.0f} V). No field weakening (decision L02).\n\n**20 points, 0 to 400 rad/s:** the twin in current control gives the envelope's torque within {100 * err_t.max():.2f} % of the maximum, and never needs more than {u.max():.0f} V of the {SI['v_dc'] / np.sqrt(3):.1f} V available. {common.verdict(ok)} against a 1 % bound set in this script (not a pre-registered criterion).\n\n| ω (rad/s) | envelope (N·m) | twin (N·m) | current (A) | voltage (V) |\n|---|---|---|---|---|\n" + "\n".join(
        f"| {a:.0f} | {b:.1f} | {c:.1f} | {d:.0f} | {e:.0f} |" for a, b, c, d, e in zip(w, t_env, t, i, u))
    common.write("mt4_envelope", "MT4 — torque–speed envelope against the twin", {"omega_rad_s": w, "envelope_nm": t_env, "twin_nm": t, "voltage_v": u, "current_a": i, "max_error_frac": err_t.max(), "pass": ok}, body, "python -m experiments.motor_twin.mt4_gate1 envelope")


def gate1(partition: str):
    name = f"mt4_gate1_foc_{partition}"
    if partition == "test" and (common.OUT / f"{name}.json").exists():
        sys.exit("the FOC of MT3 already used `test`: one run per frozen controller (criteria.md, section 1)")
    if partition == "test" and common.commit().endswith("+uncommitted"):
        sys.exit("commit the frozen controller before running `test`")
    t0 = time.time()
    params = design(PROFILE)
    cond, res, refs = sweep_partition(partition, params, record=partition == "test")
    ev = sweep.evaluate(res, cond, sweep.Gate1Limits.from_profile(SI))
    rows = randomize.rows(partition)
    discarded = sum(r["discarded"] for r in rows)
    draws = discarded + len(rows)
    heavy = common.HEAVY / "gate1"
    heavy.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(heavy / f"{name}.npz", **res)
    if refs[0] is not None:
        for k, r in enumerate(refs):
            np.save(heavy / f"{name}_refs_{k}.npy", r)
    slow = np.flatnonzero(res["speed_error_rad_s"] > np.maximum(0.02 * cond.omega_ref_rad_s, 2.0))
    data = {"partition": partition, "controller": "FOC of MT3, designed from the nominal profile", "evaluation": ev, "discarded_draws": discarded, "draws": draws, "seconds": time.time() - t0,
            "tracking_rms_a_median": float(np.median(res["tracking_rms_a"])), "saturated_frac_max": float(res["saturated_frac"].max()), "conditions_beyond_E3": slow.tolist(),
            "steps": int(np.round(cond.duration_s / 1e-4).sum()), "profile_sha256": PROFILE.sha256, "heavy": str(heavy / f"{name}.npz")}
    body = table(ev) + f"""

- **Conditions:** {ev['conditions']:,} of the partition `{partition}`; {discarded:,} of {draws:,} draws ({100 * discarded / draws:.0f} %) were outside the envelope of their motor and were redrawn.
- **Controller:** the FOC of MT3 with the gains of the nominal profile; it never knows the randomized values.
- **Largest speed error:** {ev['E3']['worst_ratio_to_limit']:.2f} times its limit. **Voltage saturation:** up to {100 * res['saturated_frac'].max():.0f} % of an episode.
- **Cost:** {data['steps']:,} control periods in {data['seconds']:.0f} s with two processes.
"""
    if partition == "test":
        body += "- **`test` was used once for this controller**, at the commit above. The script refuses to repeat it.\n"
    common.write(name, f"MT4 — gate 1 of the FOC on `{partition}`", data, body, f"python -m experiments.motor_twin.mt4_gate1 {partition}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "envelope"
    envelope() if what == "envelope" else gate1(what)
