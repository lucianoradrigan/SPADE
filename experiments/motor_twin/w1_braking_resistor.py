"""W1 (2026-12-27): the braking resistor of the bench. Criteria K4 (criteria.md, 5.11) and K4b (5.12). Every value of the rig is assumed.

    python -m experiments.motor_twin.w1_braking_resistor [--criterion K4b]"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import concurrent.futures as cf

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.gate import braking
from driveflow.twin.plant.twin_plant import PERIOD_S
from driveflow.twin.testbench import engine
from experiments.motor_twin import common
from experiments.motor_twin.w1_engine import _chunks, _joined, config_of, foc

STEADY_S = 1.0
OVERVOLTAGE, OVERSPEED = (next(b for b, t in cbridge.TRIPS.items() if t == n) for n in ("overvoltage", "overspeed"))
WORKERS = 4


def chunk(job) -> dict:
    index, load_type, resistor, partition, from_s = job
    art, cond = foc(), braking.running(partition, index)
    stop_w = art["controller"]["limits"]["omega_stop"]
    out = {k: [] for k in ("trips", "stop_s", "peak_v", "t_resistor", "e_resistor", "share")}
    for i in range(cond.n_env):
        c = config_of(art, cond, i, bus="one_quadrant", resistor=resistor, load_type=load_type, start_running=True)
        b = engine.Bench(c)
        b.schedule(0, engine.COMMANDS["setpoint"], float(cond.omega_ref_rad_s[i]), 0, 0)
        b.schedule(0, engine.COMMANDS["load"], float(cond.load_nm[i]), engine.LOAD_TYPES[load_type], 0)
        b.schedule(round(braking.EVENT_S / PERIOD_S), engine.COMMANDS["setpoint"], 0, 0, 0)
        tr = b.trace(braking.EVENT_S + braking.OBSERVE_S)
        after, r = np.abs(tr["omega"][round(braking.EVENT_S / PERIOD_S):]), b.read()
        slow = np.flatnonzero(after < stop_w)
        out["trips"].append(int(r["trips"])), out["stop_s"].append(slow[0] * PERIOD_S if len(slow) else np.nan)
        out["peak_v"].append(float(tr["v_dc"].max())), out["t_resistor"].append(r["t_resistor"]), out["e_resistor"].append(r["e_resistor"])
        if resistor:                       # the same motor without braking: what the resistor burns for nothing
            q = engine.Bench(c)
            q.schedule(0, engine.COMMANDS["setpoint"], float(cond.omega_ref_rad_s[i]), 0, 0)
            q.schedule(0, engine.COMMANDS["load"], float(cond.load_nm[i]), engine.LOAD_TYPES[load_type], 0)
            q.run(from_s)
            r0 = q.read()
            q.run(STEADY_S - from_s)
            r = q.read()
            out["share"].append((r["e_resistor"] - r0["e_resistor"]) / max(r["e_source"] - r0["e_source"], 1e-9))
        else:
            out["share"].append(np.nan)
    return {k: np.array(v) for k, v in out.items()}


def cell(load_type: str, resistor: bool, n: int, pool, partition: str, from_s: float) -> dict:
    r = _joined(list(pool.map(chunk, [(i, load_type, resistor, partition, from_s) for i in _chunks(n)])))
    trips, still = r["trips"], np.isfinite(r["stop_s"])
    names = [t for m in trips for t in cbridge.trip_names(int(m))]
    return {"load": load_type, "resistor": resistor, "runs": n, "overvoltage_trips": int((trips & OVERVOLTAGE > 0).sum()), "overspeed_trips": int((trips & OVERSPEED > 0).sum()), "all_trips": {k: names.count(k) for k in sorted(set(names))},
            "peak_v_max": float(r["peak_v"].max()), "stopped": int(still.sum()), "stop_s_median": float(np.median(r["stop_s"][still])), "stop_s_max": float(r["stop_s"][still].max()), "t_resistor_max_c": float(r["t_resistor"].max()), "e_resistor_max_j": float(r["e_resistor"].max()),
            "share_without_braking_max": float(np.nanmax(r["share"])) if resistor else None, "share_over_limit": int((r["share"] > 0.01).sum()) if resistor else None}


def k4(n: int = 1000, workers: int = WORKERS, partition: str = "testbench", from_s: float = 0.0) -> dict:
    with cf.ProcessPoolExecutor(workers) as pool:
        rows = [cell(load, res, n, pool, partition, from_s) for res in (True, False) for load in ("constant", "opposing")]
    ok = all(r["overvoltage_trips"] == 0 and r["overspeed_trips"] == 0 and r["share_without_braking_max"] <= 0.01 for r in rows if r["resistor"])
    return {"rows": rows, "capacitance_f": engine.rig()["bus"]["capacitance_f"], "braking_resistor": engine.rig()["braking_resistor"], "partition": partition, "counted_from_s": from_s, "pass": ok}


def table(r: dict, name: str) -> str:
    b, lines = r["braking_resistor"], ["| Resistor | Load | Runs | Overvoltage trips | Overspeed trips | Highest bus voltage | Stopped (median, worst) | Burnt without braking |", "|---|---|---|---|---|---|---|---|"]
    for x in r["rows"]:
        share = f"{100 * x['share_without_braking_max']:.3f} % at most, {x['share_over_limit']} over 1 %" if x["resistor"] else "–"
        lines.append(f"| {'yes' if x['resistor'] else 'no (comparison)'} | {x['load']} | {x['runs']} | {x['overvoltage_trips']} | {x['overspeed_trips']} | {x['peak_v_max']:.0f} V | {x['stopped']} ({x['stop_s_median']:.2f} s, {x['stop_s_max']:.2f} s) | {share} |")
    return f"""**{name}: {'pass' if r['pass'] else 'FAIL'}**, {r['rows'][0]['runs']} conditions of `{r['partition']}`. {b['resistance_ohm']} Ω with {1e3 * r['capacitance_f']:g} mF, on at {b['turn_on']:g} and off at {b['turn_off']:g} times the nominal voltage. **All these values are assumed**: the supply and the resistor of the bench do not exist yet.

""" + "\n".join(lines) + f"""

- `constant`: the load keeps pushing when the motor stops, as a hanging weight. `opposing`: it opposes the motion, as friction.
- Every motor starts at its speed; the reference goes to zero at {braking.EVENT_S} s and it is watched for {braking.OBSERVE_S} s. The source goes from −10 % to +10 %; the thresholds stay on the nominal 330 V.
- "Burnt without braking": energy of the resistor over energy of the source at constant speed, from {r['counted_from_s']:g} s to {STEADY_S:g} s; limit 1 %.
- **S-27** (a motor held by a load that pushes loses the bus after the braking torque is taken away): see the rows with the `constant` load. Without the resistor it stays as it was."""


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--workers", type=int, default=WORKERS)
    a.add_argument("--criterion", choices=("K4", "K4b"), default="K4")
    a = a.parse_args()
    b = a.criterion == "K4b"
    r = k4(workers=a.workers, partition="testbench_b" if b else "testbench", from_s=braking.EVENT_S if b else 0.0)
    common.write("w1_braking_resistor" + ("_b" if b else ""), f"W1: braking resistor of the test bench, {a.criterion}", {a.criterion: r, "engine_sha256": engine.sources_sha256()}, table(r, a.criterion), "python -m experiments.motor_twin.w1_braking_resistor" + (" --criterion K4b" if b else ""))


if __name__ == "__main__":
    main()
