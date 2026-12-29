"""What RL Lab runs on the AC drive: one episode of a controller without training, and the training job with its benchmark."""

from __future__ import annotations

import json

import numpy as np

from driveflow.control.ac_drive import benchmark as bm
from driveflow.control.ac_drive.mpc import CCS_HORIZONS, FCS_HORIZONS, CcsMpc, FcsMpc, Foc
from driveflow.control.ac_drive.objective import StageCost
from driveflow.control.ac_drive.plant import load_drive
from driveflow.control.ac_drive.policy import Policy, PolicyDefinition

ENV_ID = "SPADE/PmsmDrive-v0"
STEPS = (20_000, 10_000_000)
#: length of a training that the page proposes
DEFAULT_STEPS = {"dqn": 1_000_000, "ppo": 2_000_000}


def model_controllers(cost: StageCost, fcs_horizon: int, ccs_horizon: int) -> dict:
    switching, modulated = load_drive("finite"), load_drive("continuous")
    return {"FCS-MPC": ("finite", lambda: bm.controller(FcsMpc(switching, cost, fcs_horizon))), "CCS-MPC": ("continuous", lambda: bm.controller(CcsMpc(modulated, cost, ccs_horizon))),
            "FOC": ("continuous", lambda: bm.controller(Foc(modulated)))}


def _plain(x):
    """JSON without NaN: signals rounded to what a chart needs."""
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, np.ndarray):
        return [None if not np.isfinite(v) else round(float(v), 5) for v in x]
    return x.item() if isinstance(x, np.generic) else x


def run_model_controller(name: str, cost: StageCost, speed_rpm: float, fcs_horizon: int, ccs_horizon: int) -> dict:
    """The torque steps of the benchmark with one controller that needs no training."""
    kind, make = model_controllers(cost, fcs_horizon, ccs_horizon)[name]
    return _plain(bm.episode(kind, make(), {"motor": "nominal", "speed_rpm": float(speed_rpm)}, cost))


def vector_costs(cost: StageCost, torque_nm: float, next_torque_nm: float, speed_rpm: float) -> dict:
    """The cost of each switching state one period ahead, when the reference jumps: what the FCS-MPC compares."""
    from driveflow.control.ac_drive.env import DriveEnvBatch
    from driveflow.control.ac_drive.plant import mtpa

    d = load_drive("finite")
    env = DriveEnvBatch(1, "finite", cost)
    env.sim.reset(d.omega_e(speed_rpm), np.array(mtpa(d, torque_nm))[None], 0.3)
    env.set_reference(next_torque_nm)
    c = FcsMpc(d, cost, 1)
    chosen = c.act(env.measurement())
    return {"cost": [float(x) for x in c.last], "chosen": chosen}


def validate(algorithm, seed, p: dict) -> tuple[PolicyDefinition, StageCost]:
    """ValueError or TypeError with the reason when the job cannot run."""
    definition = PolicyDefinition(**{**(p.get("policy") or {}), "algorithm": algorithm})
    cost = StageCost(**(p.get("cost") or {}))
    steps = p.get("steps")
    if not (isinstance(steps, int) and not isinstance(steps, bool) and STEPS[0] <= steps <= STEPS[1]):
        raise ValueError(f"steps must be an int in {list(STEPS)}, got {steps!r}")
    for key, (lo, hi) in (("fcs_horizon", FCS_HORIZONS), ("ccs_horizon", CCS_HORIZONS)):
        n = p.get(key)
        if not (isinstance(n, int) and not isinstance(n, bool) and lo <= n <= hi):
            raise ValueError(f"{key} must be an int in [{lo}, {hi}], got {n!r}")
    if seed is None:
        raise ValueError("the training needs a seed")
    return definition, cost


def training_job(ctx):
    """The ``rl_training`` job on this environment: training, policy, history and benchmark next to the MPCs and the FOC."""
    from driveflow.control.ac_drive.agents import EVALUATIONS, Cancelled, train
    from driveflow.jobs.handlers import HandlerResult

    spec, p = ctx.spec, ctx.spec.params
    definition, cost = validate(spec.algorithm, spec.seed, p)
    conditions, total = [], EVALUATIONS + 1

    def callback(done, history, policy):
        n = len(conditions)
        conditions.append({"index": n, "condition": {"control_periods": done}, "status": "ok", "metrics": {k: history[k][-1] for k in ("eval_reward", "eval_torque_error_nm", "eval_trips", "loss")}})
        ctx.write_artifact(f"checkpoints/policy_{n + 1:02d}.json", json.dumps(policy.data).encode())
        ctx.progress(n + 1, total, f"{done:,} of {p['steps']:,} control periods")
        return ctx.cancel_requested()

    base = {"algorithm": spec.algorithm, "env_id": p["env_id"], "steps": p["steps"]}
    try:
        policy, history = train(definition, cost, p["steps"], int(spec.seed), callback)
    except Cancelled:
        conditions.append({"index": len(conditions), "condition": {"control_periods": p["steps"]}, "status": "skipped", "error": "Cancelled before the end of the training."})
        return HandlerResult(conditions=conditions, metrics=base)
    ctx.write_artifact("policy.json", json.dumps(policy.data).encode())
    ctx.write_artifact("history.json", json.dumps(_plain(history)).encode())
    name = spec.algorithm.upper()
    controllers = {name: (definition.kind, lambda: bm.policy(policy)), **model_controllers(cost, p["fcs_horizon"], p["ccs_horizon"])}
    results = bm.run(controllers, cost)
    s = bm.summary(results)
    bench = {"env_id": p["env_id"], "grid": [dict(g) for g in bm.GRID], "results": _plain(results), "summary": s, "cost": cost.to_dict(), "policy_definition": definition.to_dict(),
             "fcs_horizon": p["fcs_horizon"], "ccs_horizon": p["ccs_horizon"], "tau_s": load_drive(definition.kind).t_s, "f_sw_hz": load_drive().f_sw, "status": "policy candidate -- not a default"}
    ctx.write_artifact("benchmark.json", json.dumps(bench).encode())
    ctx.progress(total, total, "benchmark finished")
    nominal = s[name]["nominal"]
    return HandlerResult(conditions=conditions, metrics={**base, "final_eval_reward": history["eval_reward"][-1], "parameters": definition.parameters,
                                                         **{f"nominal_{k}": nominal[k] for k in ("mean_cost", "torque_error_steady_nm", "settling_ms", "trips")}}, origin="SIMULATED")


def load_policy(data: dict) -> Policy:
    return Policy(data)
