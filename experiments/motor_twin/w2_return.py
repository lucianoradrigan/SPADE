"""W2 (2026-12-27): return to an instant of a long run. Criterion K5 (criteria.md, 5.11).

    python -m experiments.motor_twin.w2_return"""

from __future__ import annotations

import argparse
import time

import numpy as np

from driveflow.twin.testbench import engine, runner
from experiments.motor_twin import common

SEED = 20261227


def started(s: dict) -> engine.Bench:
    b = engine.Bench(runner.configure(s))
    b.command("power", 1)
    b.run(1.5)
    b.command("run")
    b.run(60)
    b.fault("current_offset", 0.02, 1)
    b.run(1)
    b.command("link", 0)
    b.run(0.02)
    b.command("link", 1)
    return b


def k5(n: int = 20) -> dict:
    """S5 for 20 min on the three boards, with noise, a fault and a short cut of the link."""
    s = runner.setup(mode="s5", topology="T3", seed=7)
    run, fresh = started(s), started(s)
    run.run(s["total_s"] - 60)
    rows, live = [], run.hash()
    for k in sorted(int(v) for v in np.random.default_rng(SEED).integers(fresh.k, run.k, n)):
        fresh.run_periods(k - fresh.k)
        t = time.perf_counter()
        computed = run.seek(k)
        rows.append({"k": k, "t_s": k * 1e-4, "computed_periods": computed, "wall_ms": 1e3 * (time.perf_counter() - t), "same": run.state(review=True) == fresh.state()})
    ok = all(r["same"] for r in rows) and run.hash() == live
    return {"instants": rows, "saved_points": run.lib.tb_count(run.at, 5), "simulated_s": run.k * 1e-4, "run_untouched": run.hash() == live, "pass": ok}


def table(r: dict) -> str:
    x = r["instants"]
    return f"""| ID | Measured | Limit | Result |
|---|---|---|---|
| K5 | {sum(i['same'] for i in x)} of {len(x)} random instants with the same bits as the run | {len(x)} of {len(x)} | {common.verdict(r['pass'])} |

A run of {r['simulated_s']:.0f} s (S5, three boards, noise, a sensor fault at 60 s and a link cut of 20 ms) keeps {r['saved_points']} saved points. Going back computes at most {max(i['computed_periods'] for i in x)} periods and took {max(i['wall_ms'] for i in x):.0f} ms at most. The run itself is not changed by looking back."""


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    r = {"K5": k5(), "engine_sha256": engine.sources_sha256()}
    common.write("w2_return", "W2: return to an instant", r, table(r["K5"]), "python -m experiments.motor_twin.w2_return")


if __name__ == "__main__":
    main()
