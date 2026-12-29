"""GUI boundary to the AC drive of RL Lab (``control.ac_drive``): parameters, one episode without training, jobs and results."""

from __future__ import annotations

import numpy as np
import pandas as pd

from driveflow.control.ac_drive import benchmark as bm
from driveflow.control.ac_drive import runner
from driveflow.control.ac_drive.agents import REWARD_SCALE
from driveflow.control.ac_drive.objective import LIMIT_WEIGHT, PRESETS, StageCost
from driveflow.control.ac_drive.plant import config, load_drive, mtpa
from driveflow.control.ac_drive.policy import ALGORITHMS, NETWORKS, Policy, PolicyDefinition
from driveflow.jobs.service import JobService
from driveflow.runs.schemas import ExperimentSpec, Run
from driveflow.viz.adapters import rl_adapter as ra

ENV_ID = runner.ENV_ID
MOTORS, SPEEDS, PROFILE, SEGMENT_MS = tuple(bm.MOTORS), bm.SPEEDS_RPM, bm.PROFILE, bm.SEGMENT_S * 1e3
STATE_LABELS = [f"{k} ({(k >> 2) & 1}{(k >> 1) & 1}{k & 1})" for k in range(8)]
#: the MPC that decides over the same inputs as each agent
PAIR = {"DQN": "FCS-MPC", "PPO": "CCS-MPC"}


#: SI unit of the file -> (factor, unit) in which an engineer reads it
READABLE = {"r_s": (1e3, "mΩ"), "l_d": (1e6, "µH"), "l_q": (1e6, "µH"), "psi_p": (1e3, "mWb"), "rated_power": (1e-3, "kW"), "t_s_modulated": (1e6, "µs"), "t_s_finite": (1e6, "µs"), "t_interlock": (1e6, "µs"), "f_sw": (1e-3, "kHz")}


def parameters(part: str) -> pd.DataFrame:
    rows = []
    for key, v in config()[part].items():
        factor, unit = READABLE.get(key, (1, "" if v["unit"] == "1" else v["unit"]))
        rows.append({"Parameter": v["label"], "Value": f"{v['value'] * factor:.6g}", "Unit": unit, "Source": v["source"]})
    return pd.DataFrame(rows)


def drive_name() -> str:
    return config()["name"]


def notes() -> list[str]:
    return list(config()["notes"])


def run_without_training(name: str, cost: dict, speed_rpm: float, fcs_horizon: int, ccs_horizon: int) -> dict:
    return runner.run_model_controller(name, StageCost(**cost), speed_rpm, fcs_horizon, ccs_horizon)


def vector_costs(cost: dict, torque: float, next_torque: float, speed_rpm: float) -> dict:
    return runner.vector_costs(StageCost(**cost), torque, next_torque, speed_rpm)


def submit(definition: PolicyDefinition, cost: dict, steps: int, seed: int, fcs_horizon: int, ccs_horizon: int):
    p = {k: v for k, v in definition.to_dict().items() if k != "algorithm"}
    params = {"env_id": ENV_ID, "steps": int(steps), "cost": cost, "policy": p, "fcs_horizon": int(fcs_horizon), "ccs_horizon": int(ccs_horizon)}
    return JobService().submit(ExperimentSpec.create("rl_training", algorithm=definition.algorithm, seed=int(seed), params=params, budget={"steps": int(steps)},
                                                     objectives=("stage cost",), plant_profile_id="native:pmsm_drive_v1"))


def runs(limit: int = 50) -> list[Run]:
    return ra.runs(limit, env_id=ENV_ID)


def history(run: Run) -> pd.DataFrame | None:
    h = ra._json(run, "history.json")
    return None if h is None else pd.DataFrame(h)


def benchmark(run: Run) -> dict | None:
    return ra._json(run, "benchmark.json")


def policy(run: Run) -> Policy | None:
    p = ra._json(run, "/policy.json")
    return None if p is None else runner.load_policy(p)


def linear_gains(p: Policy) -> pd.DataFrame | None:
    """The gains of a policy without hidden layers: one row per input, one column per output."""
    if p.definition.hidden:
        return None
    from driveflow.control.ac_drive.env import OBS

    w, b = p.weights
    columns = STATE_LABELS if p.kind == "finite" else ["u_d (V)", "u_q (V)"]
    scale = 1.0 if p.kind == "finite" else p.v_max
    return pd.DataFrame(np.vstack([w, b[None]]) * scale, columns=columns).assign(Input=[*OBS[p.kind], "constant b"])[["Input", *columns]]


def policy_view(p: Policy, torque: float, next_torque: float, speed_rpm: float) -> dict:
    """What the policy answers at the instant at which the torque reference jumps. DQN: Q of the eight states. PPO: the
    voltage against the torque that is asked for."""
    from driveflow.control.ac_drive.env import DriveEnvBatch

    d = load_drive()
    sweep = np.array([next_torque]) if p.kind == "finite" else np.linspace(-d.rated_torque, d.rated_torque, 53)
    env = DriveEnvBatch(len(sweep), p.kind)
    env.sim.reset(d.omega_e(speed_rpm), np.array(mtpa(d, torque))[None], 0.3)
    env.set_reference(sweep)
    obs = env.observe()
    if p.kind == "finite":
        q = p.output(obs)[0]                                   # the network learned REWARD_SCALE·r; the page shows Q of r = −ℓ
        return {"q": [float(x) / REWARD_SCALE for x in q], "chosen": int(np.argmax(q))}
    u = p.act(obs)
    u = u * np.minimum(1.0, d.v_max / np.maximum(np.hypot(u[:, 0], u[:, 1]), 1e-9))[:, None]
    return {"torque_ref": sweep.tolist(), "u_d": u[:, 0].tolist(), "u_q": u[:, 1].tolist()}


def summary_table(b: dict, motor: str) -> pd.DataFrame:
    """In the order of the benchmark, not by result."""
    rows = []
    for name, by_motor in b["summary"].items():
        s = by_motor[motor]
        rows.append({"Controller": name, "Decides": "switching state" if name in ("FCS-MPC", "DQN") else "voltage vector", "Mean cost": s["mean_cost"], "Steady torque error (N·m)": s["torque_error_steady_nm"],
                     "Settling (ms)": s["settling_ms"], "Steps settled": f"{s['steps_settled']} of {s['steps']}", "Switching (kHz)": s["switching_khz"], "Copper loss (W)": s["copper_loss_w"],
                     "Trips": f"{s['trips']} of {s['conditions']}", "Time per decision (µs)": s["decision_us"]})
    return pd.DataFrame(rows)


def signals(b: dict, motor: str, speed_rpm: float) -> dict:
    i = next(k for k, c in enumerate(b["grid"]) if c["motor"] == motor and c["speed_rpm"] == speed_rpm)
    return {name: rows[i] for name, rows in b["results"].items()}


__all__ = ["ALGORITHMS", "ENV_ID", "LIMIT_WEIGHT", "MOTORS", "NETWORKS", "PAIR", "PRESETS", "PROFILE", "SEGMENT_MS", "SPEEDS", "STATE_LABELS", "PolicyDefinition", "StageCost"]
