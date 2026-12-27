"""X1 (2026-12-27): the start with alignment in the C engine of the test bench. Criteria K13 and K13b (criteria.md, 5.13).

    python -m experiments.motor_twin.x1_alignment        (needs gcc)

A study: the sequence is not in the firmware."""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import concurrent.futures as cf
import ctypes

import numpy as np

from driveflow.twin.control.limits import bringup_torque
from driveflow.twin.export.artifact import core_sha256
from driveflow.twin.testbench import engine
from experiments.motor_twin import common
from experiments.motor_twin.v2_initial_angle import ADMISSIBLE_DEG, CURRENT_A, FOC, SPEED, TIME_S, VOLTS, conditions
from experiments.motor_twin.w1_engine import config_of, foc

CASES = {"K13": (0.0, 1), "K13b": (0.0, 0), "load 10 %": (0.1, 1), "load 50 %": (0.5, 1)}      # share of the bring-up torque, index
KEEP = ("t", "phase", "i_a", "i_b", "i_c", "omega", "duty_a", "duty_b", "duty_c", "v_dc", "theta_used", "theta_e", "align_reason", "angle_known", "trips", "turns")


def one(art, cond, i: int, where: float, share: float, index: int) -> dict:
    c = config_of(art, cond, i, bus="stiff", resistor=False, load_type="opposing")
    c.alignment, c.al_index, c.index_present = 1, where, index      # the initial angle is the one of the condition
    b = engine.Bench(c)
    for name, *v in (("power", 1), ("load", share * bringup_torque(FOC), engine.LOAD_TYPES["opposing"])):
        b.command(name, *v)
    b.run(1.5)
    b.command("run")
    at, names = [b._names.index(k) for k in KEEP], KEEP
    raw, rows, began = np.ctypeslib.as_array(b._values), [], b.k
    while b.k - began < 110000:
        b.run_periods(1)
        b.lib.tb_read(b.at, 0, ctypes.byref(b._values))
        rows.append(raw[at])
        if rows[-1][1] != engine.PHASES.index("aligning"):
            break
    r = dict(zip(names, np.array(rows).T))
    d_al, d_be = (2 * r["duty_a"] - r["duty_b"] - r["duty_c"]) / 3, (r["duty_b"] - r["duty_c"]) / np.sqrt(3)
    found = [e["a"] for e in b.events() if e["event"] == "angle_found"]
    return {"found": bool(found), "reason": int(r["align_reason"][-1]), "trips": int(r["trips"][-1]), "error_deg": abs(found[0]) if found else np.nan, "peak_a": max(np.abs(r[f"i_{x}"]).max() for x in "abc"), "speed": np.abs(r["omega"]).max(), "time_s": len(rows) * 1e-4,
            "volts": (np.hypot(d_al, d_be) * np.sqrt(3)).max(), "back_deg": -360 * min(0.0, (r["turns"] - r["turns"][0]).min()), "travel_deg": 360 * np.abs(r["turns"] - r["turns"][0]).max()}


def chunk(job) -> list[dict]:
    name, first, n = job
    share, index = CASES[name]
    art, (cond, where) = foc(), conditions("startup_c", range(first, first + n), "none")
    return [one(art, cond, i, float(where[i]), share, index) for i in range(n)]


def summary(rows: list[dict], name: str) -> dict:
    r = {k: np.array([x[k] for x in rows]) for k in rows[0]}
    ok, n = r["found"], len(rows)
    inside = bool(r["peak_a"].max() <= CURRENT_A and r["speed"].max() <= SPEED and r["time_s"].max() <= TIME_S and r["volts"].max() <= VOLTS)
    silent = int((r["error_deg"][ok] > ADMISSIBLE_DEG).sum())
    return {"n": n, "found": int(ok.sum()), "silent": silent, "worst_deg": float(r["error_deg"][ok].max()) if ok.any() else None, "reasons": {engine.ALIGN_REASONS[k]: int((r["reason"] == k).sum()) for k in range(1, 6) if (r["reason"] == k).any()}, "trips": int((r["trips"] != 0).sum()),
            **{k: float(r[k].max()) for k in ("peak_a", "speed", "time_s", "volts", "back_deg", "travel_deg")}, "inside_limits": inside, "pass": bool(inside and silent == 0 and (not ok.any() if name == "K13b" else ok.sum() >= 0.99 * n))}


def table(r: dict) -> str:
    text = {"K13": "K13: no load", "K13b": "K13b: no load, index removed", "load 10 %": "opposing load, 10 % of the bring-up torque (no limit)", "load 50 %": "opposing load, 50 % (no limit)"}
    rows = [f"| {text[k]} | {v['found']} of {v['n']} | {v['silent']} | {'–' if v['worst_deg'] is None else format(v['worst_deg'], '.2f') + '°'} | {v['peak_a']:.1f} A | {v['speed']:.1f} rad/s | {v['time_s']:.2f} s | {100 * v['volts']:.1f} % | {v['trips']} | {common.verdict(v['pass']) if k.startswith('K') else ', '.join(f'{n}: {m}' for n, m in v['reasons'].items()) or 'none gave up'} |" for k, v in r.items()]
    return "\n".join(["| Case | Angle found | Wrong by more than 5° | Worst error | Peak current | Speed | Time | Voltage | Trips | Result |", "|---|---|---|---|---|---|---|---|---|---|", *rows,
                      "", f"Limits: found in 99 % (K13) or in none (K13b); 0 wrong by more than {ADMISSIBLE_DEG:g}°; {CURRENT_A:g} A; {SPEED:.1f} rad/s; {TIME_S:g} s; {100 * VOLTS:g} %. The controller is the C code of the boards with the parameters of the study; the sequence around it is `testbench_align.c`. **It is not in the firmware**, and `G4-alignment` stays `not_executed`.",
                      "", f"The shaft turns up to {max(v['back_deg'] for v in r.values()):.0f}° backwards. The opposing load of the bench is smooth near zero speed: it is not the dry friction of the Python study."])


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--workers", type=int, default=6)
    jobs = [(name, k, 25) for name in CASES for k in range(0, 1000, 25)]
    with cf.ProcessPoolExecutor(a.parse_args().workers) as pool:
        got = list(pool.map(chunk, jobs))
    r = {name: summary([x for j, g in zip(jobs, got) if j[0] == name for x in g], name) for name in CASES}
    common.write("x1_alignment", "X1: the start with alignment in the test bench", {**r, "engine_sha256": engine.sources_sha256(), "core_sha256": core_sha256()}, table(r), "python -m experiments.motor_twin.x1_alignment")


if __name__ == "__main__":
    main()
