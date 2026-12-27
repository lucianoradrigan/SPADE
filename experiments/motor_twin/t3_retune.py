"""T3: the FOC tuned again, with the peak current and the parity as hard constraints (criteria.md, section 5.3).

    python -m experiments.motor_twin.t3_retune search     # `tuning` only
    python -m experiments.motor_twin.t3_retune select     # `validation`: the first candidate that meets everything
    python -m experiments.motor_twin.t3_retune test_b     # once: the frozen candidate and the designed FOC
    python -m experiments.motor_twin.t3_retune report"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import sys
import time

import numpy as np

from driveflow.optim.bayes import bayes_opt
from driveflow.twin import cbridge, randomize, sweep
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.gate import evidence
from experiments.motor_twin import common
from experiments.motor_twin.mt4_gate1 import PROFILE, SI

HEAVY = common.HEAVY / "t3"
BASE, LIMITS = design(PROFILE), sweep.Gate1Limits.from_profile(SI)
NAMES = ("kp_d", "kp_q", "ki", "kp_w", "ki_w")
BOUNDS = np.log(np.array([[0.5, 1.5], [0.5, 1.5], [0.5, 10.0], [0.5, 5.0], [0.5, 12.0]]))
START = ((1.0, 1.0, 1.0, 1.0, 1.0), (1.0, 1.0, 5.0, 3.6, 10.0))
TUNING, REPLAY, PARITY = range(5000, 6000), range(5000, 5250), range(6000, 6020)   # seeds 15000-15999, 15000-15249, 16000-16019
PEAK_A, N_INIT, ITERATIONS, SEED = 1.10 * SI["i_max"], 12, 40, 0
GUIDE = 0.5                                                        # J per unit of relative excess, only to guide the search


def _job(job):
    """One piece of an evaluation: a group in closed loop, the replay, or the parity."""
    kind, mult, partition, index, refs = job
    foc = BASE.scaled(mult)
    if kind == "parity":
        try:
            return evidence.parity(PROFILE, cbridge.params_values(foc, SI), index, partition=partition)
        except evidence.CoreTripped:                       # such gains break every parity limit: never feasible
            inf = float("inf")
            return {"C1": {"value": inf}, "C2": {"i_q_rmse_pct_of_i_max": inf, "omega_rmse_pct_of_nominal": inf}}
    cond = randomize.conditions(partition, index)
    if kind == "replay":
        i_ref = np.load(refs)
        return sweep.run_group(PROFILE, cond, lambda n: FocController(foc, n), i_ref=(i_ref[0], i_ref[1]))["tracking_rms_a"]
    return index, sweep.run_group(PROFILE, cond, lambda n: FocController(foc, n))


def closed(pool, mult, partition: str, index):
    cond = randomize.conditions(partition, index)
    base = np.asarray(index)
    parts = [("closed", mult, partition, base[g], None) for g in sweep.groups(cond.duration_s)[::-1]]
    return cond, base[0], [pool.submit(_job, p) for p in parts]


def join(cond, first, futures) -> dict:
    out = {}
    for f in futures:
        idx, r = f.result()
        for k, v in r.items():
            out.setdefault(k, np.empty(cond.n_env, dtype=v.dtype))[idx - first] = v
    return out


def summary(mult, cond, res, par) -> dict:
    ev = sweep.evaluate(res, cond, LIMITS)
    return {"multipliers": [float(m) for m in mult], "peak_a": ev["E2"]["value"], **{k: ev[k]["pass"] for k in ("E1", "E2", "E3", "E4", "E5")}, "E3_share": ev["E3"]["value"], "E4_share": ev["E4"]["value"],
            "C1": par["C1"]["value"], "C2_i_q": par["C2"]["i_q_rmse_pct_of_i_max"], "C2_omega": par["C2"]["omega_rmse_pct_of_nominal"]}


def search():
    HEAVY.mkdir(parents=True, exist_ok=True)
    refs, rows, t0 = HEAVY / "refs.npy", [], time.time()
    cond = randomize.conditions("tuning", REPLAY)
    np.save(refs, sweep.run_group(PROFILE, cond, lambda n: FocController(BASE, n), record_refs=True)["refs"])
    with cf.ProcessPoolExecutor(2) as pool:
        track0 = _job(("replay", START[0], "tuning", REPLAY, refs))
        speed0, path = None, HEAVY / "search.json"
        # points a stopped run already measured: the same code, seeds and numbers. The first one is measured again
        done = {tuple(r["multipliers"]): r for r in json.loads(path.read_text(encoding="utf-8"))} if path.exists() else {}

        def evaluate(x):
            nonlocal speed0
            mult = np.exp(x)
            old = done.get(tuple(float(m) for m in mult))
            if old is not None and rows:
                return finish(old, "stored")
            replay = pool.submit(_job, ("replay", mult, "tuning", REPLAY, refs))
            c, first, futures = closed(pool, mult, "tuning", TUNING)
            par = pool.submit(_job, ("parity", mult, "tuning", PARITY, None))
            res = join(c, first, futures)
            r = summary(mult, c, res, par.result())
            speed = res["speed_rms_after_load_rad_s"]
            speed0 = speed if speed0 is None else speed0       # the first point is the designed FOC
            r["speed_ratio"], r["track_ratio"] = float(np.median(speed / speed0)), float(np.median(replay.result() / track0))
            r["J"] = 0.5 * (r["speed_ratio"] + r["track_ratio"])
            if old is not None and old != {**r, "feasible": old["feasible"]}:
                raise RuntimeError("the stored search is not reproduced by this code: delete it and start again")
            return finish(r, f"{time.time() - t0:.0f}s")

        def finish(r, note):
            excess = [r["peak_a"] / PEAK_A - 1, r["C1"] / 1e-5 - 1, r["C2_i_q"] / 0.5 - 1, r["C2_omega"] / 0.1 - 1, (0.99 - r["E3_share"]) / 0.01, (0.99 - r["E4_share"]) / 0.01]
            over = sum(min(max(e, 0.0), 2.0) for e in excess) if not np.isnan(excess).any() else 10.0
            r["feasible"] = bool(over == 0 and r["E1"] and r["E3"] and r["E4"])
            rows.append(r)
            (HEAVY / "search.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
            print(len(rows), note, " ".join(f"{m:.2f}" for m in r["multipliers"]), f"J {r['J']:.3f} speed {r['speed_ratio']:.3f} track {r['track_ratio']:.3f} peak {r['peak_a']:.1f} C1 {r['C1']:.1e} C2 {r['C2_i_q']:.2f} {'ok' if r['feasible'] else '-'}", flush=True)
            return (r["J"] if np.isfinite(r["J"]) else 10.0) + GUIDE * over + (0 if r["E1"] else 5.0)

        bayes_opt(evaluate, BOUNDS, n_init=N_INIT, iterations=ITERATIONS, seed=SEED, x0=np.log(np.array(START)))


def select():
    rows = json.loads((HEAVY / "search.json").read_text(encoding="utf-8"))
    order = sorted((r for r in rows if r["feasible"] and r["J"] < 1.0), key=lambda r: r["J"])[:10]
    tried, chosen = [], None
    with cf.ProcessPoolExecutor(2) as pool:
        for r in order:
            par = pool.submit(_job, ("parity", r["multipliers"], "validation", range(evidence.C_CONDITIONS), None))
            c, first, futures = closed(pool, r["multipliers"], "validation", range(1000))
            s = summary(r["multipliers"], c, join(c, first, futures), par.result()) | {"J": r["J"]}
            s["ok"] = bool(all(s[k] for k in ("E1", "E2", "E3", "E4", "E5")) and s["C1"] <= 1e-5 and s["C2_i_q"] <= 0.5 and s["C2_omega"] <= 0.1)
            tried.append(s)
            print(json.dumps(s), flush=True)
            if s["ok"]:
                chosen = s
                break
    (HEAVY / "select.json").write_text(json.dumps({"evaluated": len(rows), "feasible": sum(r["feasible"] for r in rows), "better": len([r for r in rows if r["feasible"] and r["J"] < 1.0]), "tried": tried, "chosen": chosen}, indent=1) + "\n", encoding="utf-8")
    if chosen:
        out = common.ROOT / "configs" / "motor_twin" / "training" / "foc_retuned.json"
        out.write_text(json.dumps({"multipliers": dict(zip(NAMES, chosen["multipliers"])), "of": "the FOC designed from spade_pmsm_stock", "method": "docs/audit/motor_twin/criteria.md, section 5.3", "J_tuning": chosen["J"]}, indent=1) + "\n", encoding="utf-8", newline="\n")
        print("frozen:", out)


def frozen() -> tuple:
    d = json.loads((common.ROOT / "configs" / "motor_twin" / "training" / "foc_retuned.json").read_text(encoding="utf-8"))
    return tuple(d["multipliers"][k] for k in NAMES)


def test_b():
    out = common.OUT / "t3_test_b.json"
    if out.exists():
        sys.exit("`test_b` was already used for these two controllers")
    if common.commit().endswith("+uncommitted"):
        sys.exit("commit the frozen candidate first")
    data = {}
    with cf.ProcessPoolExecutor(2) as pool:
        for name, mult in (("designed", START[0]), ("retuned", frozen())):
            c, first, futures = closed(pool, mult, "test_b", range(2000))
            res = join(c, first, futures)
            np.savez_compressed(HEAVY / f"test_b_{name}.npz", **res)
            data[name] = {"multipliers": mult, "evaluation": sweep.evaluate(res, c, LIMITS)}
    a, b = (np.load(HEAVY / f"test_b_{n}.npz") for n in ("designed", "retuned"))
    data["speed_ratio_median"] = float(np.median(b["speed_rms_after_load_rad_s"] / a["speed_rms_after_load_rad_s"]))
    data["closed_loop_tracking_ratio_median"] = float(np.median(b["tracking_rms_a"] / a["tracking_rms_a"]))
    from experiments.motor_twin.mt4_gate1 import table

    body = "One run of each frozen controller on `test_b` (2,000 new conditions, seeds 60000–61999).\n\n" + "\n\n".join(f"## {t}\n\n{table(data[n]['evaluation'])}" for n, t in (("retuned", "Retuned FOC"), ("designed", "Designed FOC, the default"))) + f"\n\nRetuned against designed, median over the 2,000 conditions: speed error after the load {data['speed_ratio_median']:.3f}; current tracking in closed loop {data['closed_loop_tracking_ratio_median']:.3f} (each follows its own references)."
    common.write("t3_test_b", "T3 — the retuned FOC and the designed one on `test_b`", data, body, "python -m experiments.motor_twin.t3_retune test_b")


def front(rows) -> list:
    """Points no other point beats in J and in peak, among those that did not diverge."""
    ok = [r for r in rows if r["E1"] and np.isfinite(r["J"])]
    return sorted((r for r in ok if not any(q["J"] <= r["J"] and q["peak_a"] <= r["peak_a"] and (q["J"], q["peak_a"]) != (r["J"], r["peak_a"]) for q in ok)), key=lambda r: r["J"])


def report():
    rows, sel = (json.loads((HEAVY / f"{n}.json").read_text(encoding="utf-8")) for n in ("search", "select"))
    line = lambda r: f"| {' / '.join(f'{m:.2f}' for m in r['multipliers'])} | {r['J']:.3f} | {r['speed_ratio']:.3f} | {r['track_ratio']:.3f} | {r['peak_a']:.1f} A | {r['C1']:.1e} | {r['C2_i_q']:.2f} % | {'yes' if r['feasible'] else 'no'} |"
    head = "| kp_d / kp_q / ki / kp_w / ki_w | J | Speed error | Current tracking | Peak | C1 | C2 i_q | Feasible |\n|---|---|---|---|---|---|---|---|\n"
    best = sorted((r for r in rows if r["feasible"]), key=lambda r: r["J"])[:8]
    loose = [r for r in rows if r["E1"] and r["E3"] and r["E4"] and r["peak_a"] <= PEAK_A]
    free = min(loose, key=lambda r: r["J"])
    body = f"""{len(rows)} evaluations of 1,000 `tuning` conditions; {sel['feasible']} feasible, {sel['better']} of them better than the designed FOC. In {sum(not np.isfinite(r['C1']) for r in rows)} of them the protections of the C core tripped a healthy motor, so there is no parity: they are not feasible. Ratios: 1 = designed FOC, lower is better. The peak limit of the search is {PEAK_A:.0f} A.

The run stopped once, at the 14th point: the code did not expect a candidate that trips the protections. It was corrected and continued from the 13 stored points, with the same criteria, seed and bounds; the first point was measured again and gave the same numbers.

## The two given points

{head}{line(rows[0])}
{line(rows[1])}

## Best feasible points

{head}""" + "\n".join(map(line, best)) + f"""

## Front of peak current and J, ignoring the parity

{head}""" + "\n".join(map(line, front(rows))) + f"""

**Without the parity constraint** the best point inside the peak limit has J = {free['J']:.3f} (C2 {free['C2_i_q']:.2f} %).

## Selection on `validation`

""" + ("\n".join(f"- {' / '.join(f'{m:.2f}' for m in s['multipliers'])}: J {s['J']:.3f}, peak {s['peak_a']:.1f} A, C1 {s['C1']:.1e}, C2 {s['C2_i_q']:.2f} %: {'**frozen**' if s['ok'] else 'discarded'}" for s in sel["tried"]) or "No candidate reached this step.") + "\n\n" + ("The frozen candidate is in `configs/motor_twin/training/foc_retuned.json`." if sel["chosen"] else "**No candidate met every constraint. The designed FOC stays.**")
    common.write("t3_retune", "T3 — the FOC tuned again", {"search": [{k: None if isinstance(v, float) and not np.isfinite(v) else v for k, v in r.items()} for r in rows], "selection": sel, "bounds_log": BOUNDS, "peak_limit_a": PEAK_A}, body, "python -m experiments.motor_twin.t3_retune report")


if __name__ == "__main__":
    {"search": search, "select": select, "test_b": test_b, "report": report}[sys.argv[1]]()
