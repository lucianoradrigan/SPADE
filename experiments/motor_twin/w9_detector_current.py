"""K18 (2026-12-27): false alarms and detections of the detector by current, finding AI-N88 (criteria.md, 5.15). SIMULATED.

    python -m experiments.motor_twin.w9_detector_current [--final]        (without --final: 14 machines of `tuning`, nothing is written)"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import concurrent.futures as cf

import numpy as np

from driveflow.twin import randomize
from driveflow.twin.control.mtpa import mtpa_id_iq
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.faults import KINDS
from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.testbench import engine
from driveflow.twin.train.detector import wilson
from experiments.motor_twin import common
from experiments.motor_twin.w1_engine import config_of, foc

BANDS = ((0, 3), (3, 6), (6, 10), (10, 15), (15, 20), (20, 30), (30, 1e9))
NAMES = ("0–3 A", "3–6 A", "6–10 A", "10–15 A", "15–20 A", "20–30 A", "> 30 A")
CANDIDATE, FALLBACK, JUDGED, LIMIT, MACHINES = 10.0, 30.0, (3, 4, 5, 6), 0.02, 300
HEALTHY, AFTER, WINDOW, LONGEST = 10, 5, 1000, 120          # windows; periods of one window; windows before giving up


def machine(seed: int, band: int, cfg: dict, si: dict) -> dict:
    """The condition of a seed with the load that asks for a current of the band, on the machine it really is."""
    rng, wanted = np.random.default_rng([seed, 0]), np.random.default_rng([seed, 7]).uniform(*BANDS[band]) if band < 6 else None
    amps = np.linspace(0.0, si["i_max"], 2001)
    d_ref, q_ref = mtpa_id_iq(amps, si)
    for _ in range(randomize.MAX_DRAWS):
        d = randomize._draw(rng, cfg, si)
        torque = pmsm.torque_nm(d_ref, q_ref, {**si, **{k: d[k] for k in ("l_d", "l_q", "psi_p")}})                      # of this machine, with the references of the nominal one
        friction = si["b_viscous"] * d["omega"]
        if wanted is not None:
            d["load"] = max(float(np.interp(wanted, q_ref, torque)) - friction, 0.0)
        t_env = randomize._envelope(d, si, cfg)
        if d["load"] + friction <= cfg["feasibility"]["torque_margin"] * t_env and (band < 6 or np.interp(d["load"] + friction, torque, q_ref) > 30.0):
            return {**d, "seed": seed, "t_load": 0.0, "duration": 1.6, "theta0": rng.uniform(-np.pi, np.pi)}
    raise RuntimeError(f"seed {seed}: no condition for band {band}")


def bench(row: dict, art: dict) -> engine.Bench:
    b = engine.Bench(config_of(art, randomize.to_conditions([row]), topology="T2", start_running=True, options={"det_iq_min": 0.0}))
    b.command("setpoint", row["omega"])
    b.command("load", row["load"])
    return b


def windows(b: engine.Bench, wanted: int) -> list[tuple[float, float]]:
    """(|i_q reference| of the window, score) of the next windows; fewer if the drive stops."""
    out, seen, iq = [], b.read()["windows_scored"], []
    for _ in range(LONGEST * WINDOW // 10):                    # the reference of i_q, read every millisecond
        r = b.run_periods(10).read()
        iq.append(r["i_q_ref"])
        if r["windows_scored"] > seen:
            seen = r["windows_scored"]
            out.append((abs(float(np.mean(iq[-WINDOW // 10:]))), float(r["score"])))
        if len(out) >= wanted or engine.PHASES[int(r["phase"])] != "running":
            break
    return out


def episode(job) -> dict:
    seed, band = job
    art, cfg = foc(), randomize.config()
    row = machine(seed, band, cfg, art["profile"].si())
    b = bench(row, art)
    healthy = windows(b, HEALTHY)
    at, faults = b.k, {}
    for kind in sorted(KINDS):
        f = bench(row, art)
        f.run_periods(at)
        f.fault(kind, cfg["fault_severity"][kind]["severity"], seed % 3)
        w = windows(f, AFTER)
        faults[kind] = {"detected": any(s > 1 for _, s in w), "windows": len(w)}
    return {"seed": seed, "band": band, "omega": row["omega"], "load_nm": row["load"], "healthy": healthy, "faults": faults}


def table(rows: list[dict]) -> list[dict]:
    out = []
    for n, (lo, hi) in enumerate(BANDS):
        w = [(r["seed"], s) for r in rows for iq, s in r["healthy"] if lo <= iq < hi]
        mine = [r for r in rows if r["healthy"] and lo <= np.mean([i for i, _ in r["healthy"]]) < hi]
        over = [s for s, v in w if v > 1]
        full = {k: [r["faults"][k] for r in mine if r["faults"][k]["detected"] or r["faults"][k]["windows"] == AFTER] for k in sorted(KINDS)}
        out.append({"band": NAMES[n], "machines": len({s for s, _ in w}), "windows": len(w), "over": len(over), "machines_with_alarm": len(set(over)), "false_alarm": wilson(len(over), len(w)) if w else None,
                    "detection": {k: {**wilson(sum(f["detected"] for f in v), len(v)), "of": len(v)} for k, v in full.items() if v}, "stopped_before": {k: len(mine) - len(v) for k, v in full.items()}})
    return out


def save_rows(rows: list[dict]) -> None:
    """One line per machine; `healthy` is |i_q|:score of each window, and each fault says if it was detected (1/0) and in how many windows."""
    head = "seed,band,speed_rad_s,load_nm,healthy," + ",".join(sorted(KINDS))
    lines = [f"{r['seed']},{NAMES[r['band']]},{r['omega']:.3f},{r['load_nm']:.3f},{' '.join(f'{i:.2f}:{s:.4f}' for i, s in r['healthy'])}," + ",".join(f"{int(r['faults'][k]['detected'])}/{r['faults'][k]['windows']}" for k in sorted(KINDS)) for r in rows]
    (REPO_ROOT / "docs" / "audit" / "motor_twin" / "w9_detector_current.csv").write_text("\n".join([head, *lines]) + "\n", encoding="utf-8")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--final", action="store_true")
    a.add_argument("--workers", type=int, default=8)
    a = a.parse_args()
    seeds = randomize.partition_seeds("detector_iq") if a.final else range(19800, 19814)
    with cf.ProcessPoolExecutor(a.workers) as pool:
        rows = list(pool.map(episode, [(s, i % 7) for i, s in enumerate(seeds)], chunksize=4))
    by = table(rows)
    judged = [by[n] for n in JUDGED]
    ok = all(b["machines"] >= MACHINES and b["over"] / b["windows"] <= LIMIT for b in judged if b["windows"]) and all(b["windows"] for b in judged)
    pc = lambda r: f"{100 * r['rate']:.1f} % ({100 * r['low']:.1f}–{100 * r['high']:.1f})"  # noqa: E731
    lines = ["| i_q | Healthy machines | Windows | False alarms (95 % interval) | Machines with one | Limit |", "|---|---|---|---|---|---|"]
    lines += [f"| {b['band']} | {b['machines']} | {b['windows']} | {b['over']}: {pc(b['false_alarm'])} | {b['machines_with_alarm']} | {'≤ 2 %, ≥ 300 machines' if n in JUDGED else 'reported'} |" for n, b in enumerate(by) if b["windows"]]
    lines += ["", "Detected in the five windows after the fault, % of the machines (95 % interval):", "", "| Fault (severity of section 2) | " + " | ".join(NAMES) + " |", "|---|" + "---|" * 7]
    lines += [f"| {k.replace('_', ' ')} | " + " | ".join(pc(b["detection"][k]) if k in b["detection"] else "–" for b in by) + " |" for k in sorted(KINDS)]
    stopped = {k: sum(b["stopped_before"][k] for b in by) for k in sorted(KINDS)}
    body = "\n".join(lines) + f"\n\nRuns that the protections stopped before five windows and without a detection, not counted above: {', '.join(f'{k} {n}' for k, n in stopped.items() if n) or 'none'}. Machines without 10 healthy windows: {sum(len(r['healthy']) < HEALTHY for r in rows)}.\n\n" \
        f"K18: {common.verdict(ok)}. By the decision written before measuring, the limit is **{CANDIDATE if ok else FALLBACK:g} A** of |i_q| for the whole page and the bench. The network and its thresholds did not change: AI-N88 is mitigated, not corrected."
    print(body)
    if a.final:
        common.write("w9_detector_current", "W9: the detector by current, K18 (AI-N88)", {"K18": {"pass": ok, "limit_a": CANDIDATE if ok else FALLBACK}, "by_band": by, "engine_sha256": engine.sources_sha256(), "rows": "w9_detector_current.csv"}, body, "python -m experiments.motor_twin.w9_detector_current --final")
        save_rows(rows)


if __name__ == "__main__":
    main()
