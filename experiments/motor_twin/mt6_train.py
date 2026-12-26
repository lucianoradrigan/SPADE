"""MT6: training runs. Each step writes to /mnt/datos/spade/motor_twin/mt6 and is resumable.

    python -m experiments.motor_twin.mt6_train tune      # A, three seeds in two processes
    python -m experiments.motor_twin.mt6_train select-a  # the seed that passes gate 1 and tracks best on validation
    python -m experiments.motor_twin.mt6_train data      # training windows and expert samples, on tuning
    python -m experiments.motor_twin.mt6_train diff      # B, three architectures by three seeds
    python -m experiments.motor_twin.mt6_train imitation # C, imitation and then B's training
    python -m experiments.motor_twin.mt6_train rl        # D, stopped by the clock
    python -m experiments.motor_twin.mt6_train select    # every run on validation; writes mt6_training.md
    python -m experiments.motor_twin.mt6_train test      # once: A and the chosen candidate; writes mt6_r1.md
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")

import concurrent.futures as cf
import hashlib
import json
import pickle
import sys
import time

import numpy as np
import yaml

from driveflow.twin import randomize, sweep
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.profile import REPO_ROOT, MotorProfile
from experiments.motor_twin import common
from experiments.motor_twin import mt4_gate1 as mt4

HEAVY = common.HEAVY / "mt6"
CONFIGS = REPO_ROOT / "configs" / "motor_twin" / "training"
PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()


def load(name: str) -> tuple[dict, str]:
    text = (CONFIGS / name).read_text(encoding="utf-8")
    return yaml.safe_load(text), hashlib.sha256(text.encode()).hexdigest()


def _tune(seed):
    from driveflow.twin.train import tune

    cfg, sha = load("tune_classical.yaml")
    t0 = time.time()
    r = tune.tune(PROFILE, cfg, seed)
    r.update(seconds=time.time() - t0, config_sha256=sha, commit=common.commit(), profile_sha256=PROFILE.sha256)
    (HEAVY / f"tune_seed{seed}.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    return r


def tune_all():
    cfg, _ = load("tune_classical.yaml")
    with cf.ProcessPoolExecutor(2) as pool:
        for r in pool.map(_tune, cfg["seeds"]):
            print(r["seed"], np.round(r["multipliers"], 3), f"J_i={r['current_objective']:.4f} J_w={r['speed_objective']:.4f} {r['evaluations']} evals {r['seconds']:.0f} s", flush=True)


def refs_of(partition: str, index=None) -> list:
    """Current references of the untuned FOC in closed speed loop: the profile that R1 replays. Those of
    ``test`` were stored by the single run of MT4."""
    n = len(randomize.partition_seeds(partition)) if index is None else len(index)
    if partition == "test":
        return [np.load(common.HEAVY / "gate1" / f"mt4_gate1_foc_test_refs_{k}.npy") for k in range(int(np.ceil(n / sweep.GROUP)))]
    return mt4.sweep_partition(partition, design(PROFILE), record=True, index=index)[2]


def tuned():
    """The classical rival A, once chosen."""
    return design(PROFILE).scaled(json.loads((HEAVY / "chosen_a.json").read_text(encoding="utf-8"))["multipliers"])


def replay(partition, params, residual, refs, index=None):
    return mt4.sweep_partition(partition, params, residual, index=index, i_refs=refs)[1]["tracking_rms_a"]


def gate_counts(ev: dict) -> dict:
    return {k: ev[k]["beyond"] for k in ("E1", "E2", "E3", "E4", "E5")}


def closed_loop(partition, params, residual=None):
    cond, res, _ = mt4.sweep_partition(partition, params, residual)
    return sweep.evaluate(res, cond, sweep.Gate1Limits.from_profile(SI))


def select_a():
    """Among the three seeds: gate 1 must pass on `validation`, then the lowest median tracking ratio."""
    refs, rows = refs_of("validation"), []
    base = replay("validation", design(PROFILE), None, refs)
    for f in sorted(HEAVY.glob("tune_seed*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        params = design(PROFILE).scaled(r["multipliers"])
        ev, rms = closed_loop("validation", params), replay("validation", params, None, refs)
        rows.append({**r, "tracking_ratio_to_designed": float(np.median(rms / base)), "gate1": gate_counts(ev), "gate1_pass": all(ev[k]["pass"] for k in ("E1", "E2", "E3", "E4", "E5"))})
        print(r["seed"], np.round(r["multipliers"], 3), rows[-1]["tracking_ratio_to_designed"], rows[-1]["gate1"], flush=True)
    ok = [r for r in rows if r["gate1_pass"]]
    if not ok:
        sys.exit("no tuned FOC passes gate 1 on validation: the designed FOC stays as the rival (record it)")
    best = min(ok, key=lambda r: r["tracking_ratio_to_designed"])
    (HEAVY / "chosen_a.json").write_text(json.dumps(best, indent=1), encoding="utf-8")
    (HEAVY / "select_a.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


def make_data():
    """Training windows from the tuned FOC and the privileged expert's samples, both on `tuning`."""
    cfg, _ = load("residual_diff.yaml")
    index = range(*cfg["conditions"])
    params = tuned()
    jobs = [(index[k: k + 100], k) for k in range(0, len(index), 100)]
    with cf.ProcessPoolExecutor(2) as pool:
        parts = list(pool.map(_data, [(i, k, params, cfg) for i, k in jobs]))
    with open(HEAVY / "data.pkl", "wb") as f:
        pickle.dump(parts, f)
    print("expert / tuned tracking, median ratio:", float(np.median(np.concatenate([p["expert_rms"] / p["tuned_rms"] for p in parts]))))


def _data(job):
    from driveflow.twin.train import diff_policy, distill

    index, seed, params, cfg = job
    cond = randomize.conditions("tuning", index)
    refs = sweep.run_group(PROFILE, cond, lambda n: FocController(design(PROFILE), n), record_refs=True)["refs"]
    tuned_rms = sweep.run_group(PROFILE, cond, lambda n: FocController(params, n), i_ref=refs)["tracking_rms_a"]
    samples, expert_rms = distill.record_expert(PROFILE, cond, params, refs, 100_000, seed)
    return {"index": list(index), "refs": refs, "tuned_rms": tuned_rms, "expert_rms": expert_rms, "samples": samples,
            "windows": diff_policy.record_windows(PROFILE, cond, params, refs, cfg["windows"]["steps"], cfg["windows"]["per_condition"], seed)}


def data():
    with open(HEAVY / "data.pkl", "rb") as f:  # written by make_data in this folder
        return pickle.load(f)


def _train(job):
    method, hidden, seed = job
    from driveflow.twin.train import diff_policy, distill, rl_attempt

    name = f"{method}_{'x'.join(map(str, hidden))}_seed{seed}"
    parts, params = data(), tuned()
    if method == "rl":
        cfg, sha = load("rl_ddpg.yaml")
        groups = []
        for p in parts:
            cond = randomize.conditions("tuning", p["index"])
            for k in range(0, cond.n_env, cfg["group"]):
                g = np.arange(k, min(k + cfg["group"], cond.n_env))
                groups.append((cond.take(g), p["refs"][:, :, g], 1.0 / p["tuned_rms"][g] ** 2))
        r = rl_attempt.train(PROFILE, params, groups, cfg, seed)
    else:
        cfg, sha = load("residual_diff.yaml")
        w = diff_policy.concat([p["windows"] for p in parts])
        start = None
        if method == "imitation":
            start = distill.imitate(PROFILE, np.concatenate([p["samples"] for p in parts]), cfg["imitation"], diff_policy.init_weights(hidden, seed), seed)
        r = diff_policy.train(PROFILE, params, w, cfg, hidden, seed, start)
        if start is not None:
            r["imitation_only"] = [[a.tolist(), b.tolist()] for a, b in start]
    out = {"name": name, "method": method, "hidden": list(hidden), "seed": seed, **{k: v for k, v in r.items() if k != "weights"}, "config_sha256": sha, "commit": common.commit(), "profile_sha256": PROFILE.sha256}
    if not r["diverged"]:
        out["weights"] = [[np.asarray(a).tolist(), np.asarray(b).tolist()] for a, b in r["weights"]]
    (HEAVY / f"run_{name}.json").write_text(json.dumps(out), encoding="utf-8")
    return name, r["seconds"], r["history"][0], r["history"][-1], r.get("updates")


def train_all(method: str):
    cfg, _ = load("rl_ddpg.yaml" if method == "rl" else "residual_diff.yaml")
    hiddens = cfg["architectures"] if method == "diff" else [cfg["architectures"][0]] if method == "imitation" else [cfg["hidden"]]
    jobs = [(method, tuple(h), s) for h in hiddens for s in cfg["seeds"]]
    jobs = [j for j in jobs if not (HEAVY / f"run_{j[0]}_{'x'.join(map(str, j[1]))}_seed{j[2]}.json").exists()]
    with cf.ProcessPoolExecutor(2) as pool:
        for r in pool.map(_train, jobs):
            print(*r, flush=True)


def layers(weights):
    return [(np.array(a), np.array(b)) for a, b in weights]


def improvement(candidate, rival, seed: int = 0) -> dict:
    """R1: median paired improvement with a bootstrap 95 % interval."""
    x = 1.0 - candidate / rival
    rng = np.random.default_rng(seed)
    meds = np.array([np.median(x[rng.integers(0, len(x), len(x))]) for _ in range(10_000)])
    return {"median": float(np.median(x)), "low": float(np.quantile(meds, 0.025)), "high": float(np.quantile(meds, 0.975)), "better_fraction": float((x > 0).mean()), "conditions": len(x)}


def select():
    """Every run on `validation`, replaying the same references as A."""
    from driveflow.twin.train import diff_policy

    refs, params, rows = refs_of("validation"), tuned(), []
    a = replay("validation", params, None, refs)
    np.save(HEAVY / "validation_a.npy", a)
    for f in sorted(HEAVY.glob("run_*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r["diverged"]:
            rows.append({"name": r["name"], "diverged": True})
            continue
        for tag in ("weights", "imitation_only"):
            if tag not in r:
                continue
            res = improvement(replay("validation", params, diff_policy.policy(layers(r[tag]), PROFILE), refs), a)
            rows.append({"name": r["name"] + ("" if tag == "weights" else " (imitation only)"), "file": f.name, "weights_key": tag, "method": r["method"], "macs": sum(np.size(w) for w, _ in r[tag]), "diverged": False, **res})
            print(rows[-1]["name"], f"{100 * res['median']:.2f} % [{100 * res['low']:.2f}, {100 * res['high']:.2f}]", flush=True)
    alive = sorted((r for r in rows if not r["diverged"]), key=lambda r: -r["median"])
    base = gate_counts(closed_loop("validation", params))
    for r in alive[:3]:   # the best one whose gate 1 is not worse than A's
        src = json.loads((HEAVY / r["file"]).read_text(encoding="utf-8"))
        g = r["gate1"] = gate_counts(closed_loop("validation", params, diff_policy.policy(layers(src[r["weights_key"]]), PROFILE)))
        if all(g[k] <= base[k] for k in g):
            best = r
            break
    else:
        best = alive[0]
    (HEAVY / "select.json").write_text(json.dumps({"runs": rows, "chosen": best, "gate1_a": base}, indent=1), encoding="utf-8")
    table = "\n".join(f"| {r['name']} | {r['macs']} | {100 * r['median']:.2f} % [{100 * r['low']:.2f}, {100 * r['high']:.2f}] | {100 * r['better_fraction']:.0f} % |" for r in alive)
    aa = json.loads((HEAVY / "select_a.json").read_text(encoding="utf-8"))
    ta = "\n".join(f"| {r['seed']} | {', '.join(f'{m:.2f}' for m in r['multipliers'])} | {r['tracking_ratio_to_designed']:.4f} | {r['gate1']} |" for r in aa)
    chosen_a = json.loads((HEAVY / "chosen_a.json").read_text(encoding="utf-8"))
    body = f"""Everything on this page is on `validation` (1,000 conditions). Nothing here used `test`.

## A. Classical tuning (Bayesian optimization)

| Seed | Multipliers (kp_d, kp_q, ki, kp_w, ki_w) | Tracking RMS / designed FOC | Conditions beyond E1–E5 |
|---|---|---|---|
{ta}

Chosen: seed {chosen_a['seed']}. It is the rival of every policy below, and also the FOC they add their residual to.

## B, C and D. Bounded residuals against A

Improvement of the dq tracking RMS, median over conditions with the same reference (95 % bootstrap interval).

| Run | MAC | Improvement over A | Conditions improved |
|---|---|---|---|
{table}

Chosen for `test`: **{best['name']}**."""
    common.write("mt6_training", "MT6 — tuning and training, selection on validation", {"a": aa, "chosen_a": chosen_a, "runs": rows, "chosen": best, "gate1_a": base}, body, "python -m experiments.motor_twin.mt6_train select")


def test():
    """A and the chosen candidate on `test`, once."""
    from driveflow.twin.train import diff_policy

    if (common.OUT / "mt6_r1.json").exists():
        sys.exit("`test` was already used for A and the candidate")
    if common.commit().endswith("+uncommitted"):
        sys.exit("commit the frozen controllers first")
    params, best = tuned(), json.loads((HEAVY / "select.json").read_text(encoding="utf-8"))["chosen"]
    src = json.loads((HEAVY / best["file"]).read_text(encoding="utf-8"))
    net = diff_policy.policy(layers(src[best["weights_key"]]), PROFILE)
    refs = refs_of("test")
    a, b = replay("test", params, None, refs), replay("test", params, net, refs)
    d = np.load(common.HEAVY / "gate1" / "mt4_gate1_foc_test.npz")["tracking_rms_a"]  # its own single run gave these references
    ev_a, ev_b = closed_loop("test", params), closed_loop("test", params, net)
    r1, gain_a = improvement(b, a), improvement(a, d)
    ga, gb = gate_counts(ev_a), gate_counts(ev_b)
    worse = [k for k in ga if gb[k] > ga[k] or (ev_a[k]["pass"] and not ev_b[k]["pass"])]
    ok = bool(r1["median"] >= 0.05 and r1["low"] > 0 and not worse)
    pc = lambda r: f"{100 * r['median']:.2f} % [{100 * r['low']:.2f}, {100 * r['high']:.2f}]"
    verdict = "**met**" if ok else "**not met: the tuned FOC stays as the default controller**"
    body = f"""**R1: {verdict}.**

| Comparison on `test` (2,000 paired conditions, same dq reference) | Median improvement of the tracking RMS (95 % bootstrap) | Conditions improved |
|---|---|---|
| Candidate `{best['name']}` ({best['macs']} MAC) against the tuned FOC (A) | {pc(r1)} — asked: ≥ 5 % with the interval above 0 | {100 * r1['better_fraction']:.0f} % |
| Tuned FOC (A) against the designed FOC of MT3 | {pc(gain_a)} | {100 * gain_a['better_fraction']:.0f} % |

Criteria worse than A: {', '.join(worse) or 'none'}. Median tracking RMS: designed {np.median(d):.2f} A, tuned {np.median(a):.2f} A, candidate {np.median(b):.2f} A.

## Gate 1 of the tuned FOC (A)

{mt4.table(ev_a)}

## Gate 1 of the candidate

{mt4.table(ev_b)}

`test` was used once for each of the two frozen controllers, at the commit above; the script refuses to repeat it. The references are those the single run of MT4 stored. The designed FOC was not run again: its tracking error is the one of that same run."""
    np.savez_compressed(HEAVY / "test.npz", a=a, candidate=b, designed=d)
    common.write("mt6_r1", "MT6 — criterion R1: the AI residual against the tuned FOC", {"r1": r1, "r1_pass": ok, "a_vs_designed": gain_a, "worse": worse, "gate1_a": ev_a, "gate1_candidate": ev_b, "candidate": best}, body, "python -m experiments.motor_twin.mt6_train test")


if __name__ == "__main__":
    HEAVY.mkdir(parents=True, exist_ok=True)
    {"tune": tune_all, "select-a": select_a, "data": make_data, "diff": lambda: train_all("diff"), "imitation": lambda: train_all("imitation"), "rl": lambda: train_all("rl"), "select": select, "test": test}[sys.argv[1]]()
