"""U4 (2026-12-27): gate 1 of the designed FOC on `validation` with other encoders (criteria.md, section 5.7).

    python -m experiments.motor_twin.u4_encoder run <counts>   # 4000, 10000 or 16384; one process each
    python -m experiments.motor_twin.u4_encoder report"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import sys

import numpy as np

from driveflow.twin import randomize, sweep
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.plant.sensors import SensorConfig
from experiments.motor_twin import common, mt4_gate1

COUNTS = (4000, 10000, 16384)
HEAVY = common.HEAVY / "u4"
KEYS = ("E1", "E2", "E3", "E4", "E5")


def _group(job):
    counts, idx = job
    foc = design(mt4_gate1.PROFILE)
    return idx, sweep.run_group(mt4_gate1.PROFILE, randomize.conditions("validation", idx), lambda n: FocController(foc, n), sensor=SensorConfig(encoder_counts=counts))


def run(counts: int):
    cond, out = randomize.conditions("validation"), {}
    with cf.ProcessPoolExecutor(2) as pool:
        for idx, res in pool.map(_group, [(counts, g) for g in sweep.groups(cond.duration_s)[::-1]]):
            for k, v in res.items():
                out.setdefault(k, np.empty(cond.n_env, dtype=v.dtype))[idx] = v
    HEAVY.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(HEAVY / f"{counts}.npz", **out)


def report():
    cond, limits = randomize.conditions("validation"), sweep.Gate1Limits.from_profile(mt4_gate1.SI)
    res = {n: dict(np.load(HEAVY / f"{n}.npz")) for n in COUNTS}
    ev = {n: sweep.evaluate(r, cond, limits) for n, r in res.items()}
    before = np.load(common.HEAVY / "t2" / "gate1_validation_before_T2.npz")
    same = all(np.array_equal(res[16384][k], before[k]) for k in before.files)
    v = common.verdict
    med = {n: {k: float(np.median(r[k])) for k in ("ripple_a", "speed_error_rad_s", "tracking_rms_a", "speed_rms_after_load_rad_s")} for n, r in res.items()}
    head = "| | " + " | ".join(f"{n:,} counts" for n in COUNTS) + " | Limit |\n|---|" + "---|" * (len(COUNTS) + 1)
    cell = {"E1": lambda e: f"{e['value']}", "E2": lambda e: f"{e['value']:.1f} A", "E3": lambda e: f"{100 * e['value']:.2f} %", "E4": lambda e: f"{100 * e['value']:.2f} %, worst {e['worst_a']:.1f} A", "E5": lambda e: f"{e['value']:.0f} °C"}
    text = {"E1": ("E1, divergences", "0"), "E2": ("E2, largest true current", f"{ev[16384]['E2']['limit']:.0f} A in 100 %"), "E3": ("E3, speed error inside max(2 %, 2 rad/s)", "≥ 99 %"), "E4": ("E4, i_q ripple under 12 A", "≥ 99 %"), "E5": ("E5, hottest winding, **uncalibrated**", f"{ev[16384]['E5']['limit']:.0f} °C in 100 %")}
    row = lambda k: f"| {text[k][0]} | " + " | ".join(f"{cell[k](ev[n][k])}: {v(ev[n][k]['pass'])}" for n in COUNTS) + f" | {text[k][1]} |"
    line = lambda name, k, unit, d: f"| {name} | " + " | ".join(f"{med[n][k]:.{d}f} {unit}" for n in COUNTS) + " | — |"
    failed = {n: [k for k in KEYS if not ev[n][k]["pass"]] for n in COUNTS}
    body = f"""Definition: [`criteria.md`](criteria.md), section 5.7, committed before running it. Designed FOC, Python, 1,000 `validation` conditions, all non-idealities on. The gains and the speed observer are the same with the three encoders.

{head}
{chr(10).join(row(k) for k in KEYS)}
{line("Median i_q ripple", "ripple_a", "A", 2)}
{line("Median steady speed error", "speed_error_rad_s", "rad/s", 3)}
{line("Median current tracking error, RMS", "tracking_rms_a", "A", 2)}
{line("Median speed error after the load step, RMS", "speed_rms_after_load_rad_s", "rad/s", 2)}

- **Result:** {'; '.join(f"{n:,} counts " + ('meets E1–E5' if not failed[n] else 'fails ' + ', '.join(failed[n])) for n in COUNTS)}.
- **Same as gate 1 with 16,384 counts, bit by bit:** {'yes' if same else '**no**'}.
- **The default stays at 16,384 counts**, an assumption: the encoder of the bench is not chosen (`counts_per_turn: null` in `configs/motor_twin/bench/sensors.yaml`).
- **To simulate another one:** `python -m driveflow.twin run --encoder-counts 4000`, or `--encoder-counts bench` once the file has a value.
- **Not covered:** the index and the search for zero, lost counts, the C core, the detector and the braking with these encoders. The detector was trained with 16,384."""
    common.write("u4_encoder", "U4 — gate 1 with other encoders", {"partition": "validation", "evaluation": {str(n): e for n, e in ev.items()}, "medians": {str(n): m for n, m in med.items()}, "bit_identical_16384": same}, body, "python -m experiments.motor_twin.u4_encoder report")


if __name__ == "__main__":
    run(int(sys.argv[2])) if sys.argv[1] == "run" else report()
