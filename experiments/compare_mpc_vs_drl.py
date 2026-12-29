"""MPC against DRL agents on the same converter. Protocol: docs/audit/mpc_vs_drl/criteria.md (committed before training).

Each agent is a real ``rl_training`` job, as RL Lab submits it, in its own scratch workspace. Then every
controller runs, without retraining, on a converter whose filter capacitor has lost part of its value,
and the time per step of both is measured on this PC.

    python experiments/compare_mpc_vs_drl.py --run <name>      one agent; writes <work>/<name>.json
    python experiments/compare_mpc_vs_drl.py --report          docs/audit/mpc_vs_drl/results.{md,json}
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "audit" / "mpc_vs_drl"
WORK = Path(os.environ.get("SPADE_MPC_DRL_WORK", "/mnt/datos/spade/mpc_vs_drl"))
FAIR = {"voltage_limit_v": 134.0, "load_resistance_ohm": None, "load_range_ohm": [4.0, 20.0]}
RUNS = {f"A_ddpg_{s}": ("A", "ddpg", s, 100, {}) for s in range(3)}
RUNS |= {f"B_{a}_{s}": ("B", a, s, 300, FAIR) for a in ("ddpg", "dqn") for s in range(3)}
MPC = "MPC (5-step)"
CAPACITOR = (1.0, 0.8, 0.5)
#: written after seeing the results of 2026-12-28; a new training needs a new reading
READING = ["## Reading (2026-12-28)", "",
           "- The three DDPG agents of arm B learned to follow the reference without being given a model: 2.1 to 3.2 V of median error on 50 V. The three DQN agents did not, with the same budget (30 to 65 V): 11 levels per axis are steps of 26.8 V.",
           "- Longer was not always better: the evaluation reward of the DQN agents got worse during the training.",
           "- With the capacitor at 0.5 of its value every controller loses control at 4 and 5 Ω. There the order changes in some cases (at 5 Ω, one DDPG agent and one DQN agent have less error than the MPC), and none of them is usable. At 0.8 the same happens to all at 4 Ω.",
           "- The policy is not cheaper than this MPC in Python: the MPC is a product of small matrices, in closed form. Another MPC, with constraints inside the optimization, costs more.",
           "- The video that uses these data shows advantages and drawbacks of both methods and does not rank them (Luciano, 2026-12-28).", ""]


def run_one(name: str) -> None:
    arm, algo, seed, episodes, kwargs = RUNS[name]
    os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix=f"spade_mpc_drl_{name}_")
    import tensorflow as tf

    tf.config.threading.set_intra_op_parallelism_threads(1)
    tf.config.threading.set_inter_op_parallelism_threads(1)
    from driveflow.jobs.service import JobService
    from driveflow.jobs.worker import Worker
    from driveflow.runs.schemas import ExperimentSpec

    params = {"env_id": "SPADE/Vsc-v0", "episodes": episodes, "eval_every": 10}
    if kwargs:
        params["env_kwargs"] = kwargs
    if algo == "dqn":
        params["discrete_levels"] = 11
    s = JobService()
    job = s.submit(ExperimentSpec.create("rl_training", algorithm=algo, seed=seed, params=params))
    t0 = time.perf_counter()
    Worker().serve(once=True, poll_s=0.05)
    run = s.run_for(s.get(job.job_id))

    def art(suffix):
        a = next(a for a in run.artifacts if a["path"].endswith(suffix))
        return json.loads(s.store.artifact_path(a).read_text(encoding="utf-8"))

    WORK.mkdir(parents=True, exist_ok=True)
    data = {"name": name, "arm": arm, "algorithm": algo, "seed": seed, "episodes": episodes, "env_kwargs": kwargs, "status": run.status,
            "training_wall_s": round(time.perf_counter() - t0, 1), "history": art("history.json"), "benchmark": art("benchmark.json"), "policy": art("policy.json")}
    (WORK / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    print(name, run.status, data["training_wall_s"], "s", data["benchmark"]["summary"])


def _rmse(rows) -> list:
    return [r["tracking_rmse_second_half"] for r in rows]


def report() -> None:
    import gymnasium as gym

    import driveflow.envs  # noqa: F401 -- registers SPADE/*
    from driveflow.control.rl import benchmark as bm
    from driveflow.control.rl.policy_controller import PolicyController

    runs = [json.loads((WORK / f"{n}.json").read_text(encoding="utf-8")) for n in RUNS]
    policies = {r["name"]: PolicyController(r["policy"]) for r in runs if r["arm"] == "B"}
    makers = {MPC: bm.vsc_mpc, **{n: (lambda e, p=p: p.control) for n, p in policies.items()}}
    aged = {}
    for c in CAPACITOR:
        env = gym.make("SPADE/Vsc-v0", **FAIR, capacitor_scale=None if c == 1.0 else c)
        res = bm.run_grid(env, makers, bm.VSC_GRID)
        aged[str(c)] = {k: {"rmse_v": _rmse(v), "terminated": sum(r["termination"] is not None for r in v), "peak_current_a": max(r["peak_current"] for r in v)} for k, v in res.items()}
    env = gym.make("SPADE/Vsc-v0", **FAIR)
    timing = {}
    for name in (MPC, "B_ddpg_0", "B_dqn_0"):
        obs, _ = env.reset(seed=0, options=dict(bm.VSC_GRID[2]))
        act, reps = makers[name](env.unwrapped), []
        for _ in range(7):
            t = time.perf_counter()
            for _ in range(2000):
                act(obs)
            reps.append((time.perf_counter() - t) / 2000 * 1e6)
        timing[name] = round(float(np.median(reps)), 1)
    mpc = aged["1.0"][MPC]["rmse_v"]
    loads = [g["load_resistance_ohm"] for g in bm.VSC_GRID]
    losing = [(n, loads[i]) for n in policies for i in range(len(loads)) if not (aged["1.0"][n]["rmse_v"][i] is None or mpc[i] < aged["1.0"][n]["rmse_v"][i])]
    data = {"machine": f"{platform.platform()}, Python {platform.python_version()}", "loads_ohm": loads, "statement_1_holds": not losing, "conditions_where_an_agent_wins": losing,
            "capacitor": aged, "time_per_step_us": timing,
            "runs": [{k: r[k] for k in ("name", "arm", "algorithm", "seed", "episodes", "env_kwargs", "status", "training_wall_s")}
                     | {"summary": r["benchmark"]["summary"], "rmse_v": {k: _rmse(v) for k, v in r["benchmark"]["results"].items()}} for r in runs]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    f = lambda x: "diverged" if x is None else f"{x:.2f}"  # noqa: E731
    head = "| Controller | " + " | ".join(f"{r:g} Ω" for r in loads) + " | Median |\n|---|" + "---|" * (len(loads) + 1)

    def row(name, v):
        ok = [x for x in v if x is not None]
        return f"| {name} | " + " | ".join(map(f, v)) + f" | {f(float(np.median(ok)) if ok else None)} |"

    a = [r for r in data["runs"] if r["arm"] == "A"]
    md = ["# MPC and DRL on the same converter: results", "",
          "Generated by `python experiments/compare_mpc_vs_drl.py --report`; protocol: [`criteria.md`](criteria.md); raw values: [`results.json`](results.json). "
          f"{data['machine']}. **Everything is simulated.** Values: tracking RMSE in V over the second half of the episode, reference 50 V.", "",
          "## Fair conditions (arm B: ±134 V for every controller, agents trained over 4–20 Ω, 300 episodes)", "", head, row(MPC, mpc),
          *[row(n, aged["1.0"][n]["rmse_v"]) for n in policies], "",
          f"**Statement 1 of the protocol (the MPC is better than every agent in every condition): {'holds' if not losing else 'does not hold'}.**" + ("" if not losing else f" Exceptions: {losing}."), "",
          "## Page defaults (arm A: ±2000 V, one training load, 100 episodes)", "", head, row(MPC, a[0]["rmse_v"][MPC]), *[row(r["name"], r["rmse_v"]["RL (DDPG)"]) for r in a], "",
          "This arm is a handicap for the agent and is not the headline.", ""]
    for c in CAPACITOR[1:]:
        x = aged[str(c)]
        md += [f"## Filter capacitor at {c:g} of its value, nobody retrained", "", head, *[row(k, v["rmse_v"]) for k, v in x.items()], ""]
    md += READING
    md += ["## Cost", "", "| Controller | Time per step on this PC (µs) | Training (s of wall time, jobs in parallel) |", "|---|---|---|",
           *[f"| {k} | {v} | {'none' if k == MPC else next(r['training_wall_s'] for r in runs if r['name'] == k)} |" for k, v in timing.items()], "",
           "Python on a PC: not an estimate for a board. This MPC solves its problem in closed form, without constraints inside the optimization.", "",
           "## Limits", "", "- The MPC's model is the plant's own model, and it reads the load current, which the agent does not see.",
           "- These agents, this budget, this plant: no conclusion about DRL in general. A longer training or another algorithm may do better.", ""]
    (OUT / "results.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", choices=list(RUNS))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.run:
        run_one(a.run)
    if a.report:
        report()
