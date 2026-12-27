"""W1 (2026-12-27): the C engine of the test bench. Criteria K1, K3, K6 and the native part of K7 (criteria.md, 5.11).

    python -m experiments.motor_twin.w1_engine [--final]"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import concurrent.futures as cf
import json
import time
from pathlib import Path

import numpy as np

from driveflow.twin import cbridge, randomize, sweep
from driveflow.twin.export import artifact
from driveflow.twin.library import SHIPPED
from driveflow.twin.plant import thermal
from driveflow.twin.plant.faults import Fault
from driveflow.twin.plant.twin_plant import PERIOD_S, TwinOptions, TwinPlant
from driveflow.twin.testbench import engine
from experiments.motor_twin import common

LIMITS = {"current_a": 1e-6, "speed_rad_s": 1e-7, "temperature_c": 1e-6, "bus_v": 1e-6}
FAULT_CYCLE = (None, "open_phase", "resistance_asymmetry", "demagnetization", "mechanical_ripple", "current_gain", "current_offset", "encoder_offset")
WORKERS = 4


def foc() -> dict:
    return artifact.load(SHIPPED / "foc")


def config_of(art: dict, cond, i: int = 0, noise: bool = True, **kw) -> engine.CConfig:
    """The bench with the machine and the sensors of one condition of the randomization."""
    si, one = art["profile"].si(), lambda v: float(np.broadcast_to(np.asarray(v, dtype=float), (cond.n_env,))[i])
    p = {k: float(v[i]) for k, v in cond.plant.items()}
    off, gain = cond.three("current_offset_a")[i], cond.three("current_gain")[i]
    plant = {"r_s": p["r_s"], "l_d": p["l_d"], "l_q": p["l_q"], "psi": p["psi_p"], "j": p["j"], "j_load": p["j"] * si["j_load"] / (si["j_rotor"] + si["j_load"]), "noise_a": one(cond.current_noise_a), "enc_offset": one(cond.encoder_offset_rad), "dead_time": one(cond.dead_time_s),
             "theta0": one(cond.theta0_rad), "omega0": one(cond.omega0_rad_s), **{f"off_{x}": off[n] for n, x in enumerate("abc")}, **{f"gain_{x}": gain[n] for n, x in enumerate("abc")}}
    return engine.configure(art["profile"], art, noise=noise, seed=int(cond.seeds[i]), v_source=one(cond.v_dc), plant={**plant, **kw.pop("plant", {})}, **kw)


# ------------------------------------------------------------------------------------------------- K1
def k1_condition(i: int) -> dict:
    """Closed loop of the Python twin; its duties and gates are replayed in the C plant."""
    art, cond = foc(), randomize.conditions("validation", [i])
    kind, bus = FAULT_CYCLE[(i // 2) % len(FAULT_CYCLE)], ("stiff", "one_quadrant")[i % 2]
    severity = randomize.config()["fault_severity"][kind]["severity"] if kind else 0.0
    phase, steps = i % 3, 12000
    cond.current_noise_a, cond.t_load_s = np.zeros(1), np.array([0.3])
    cond.faults = [Fault(kind, 0.5, severity, phase)] if kind else None
    plant, core = TwinPlant(TwinOptions(bus=bus, bus_capacitance_f=5e-3)), cbridge.CoreBatch(art["controller"], 1)
    out = plant.reset(art["profile"], cond)
    ref, load = float(cond.omega_ref_rad_s[0]), float(cond.load_nm[0])
    duty, gates, loads, want = np.empty((steps, 3)), np.empty(steps, dtype=np.int32), np.empty(steps), np.empty((steps, 8))
    for k in range(steps):
        t = k * PERIOD_S
        d, enable = core.step(out.measured, ref if t < 0.7 - 1e-9 else -ref)
        on = bool(enable[0] & cbridge.OUT_VALID) and k < 10000
        duty[k], gates[k], loads[k] = (d[0] if on else 0.5), on, load if t >= 0.3 - 1e-12 else 0.0
        out = plant.step_duty(duty[k: k + 1], [on])
        s = out.true
        want[k] = s.i_d_a[0], s.i_q_a[0], s.omega_rad_s[0], s.theta_e_rad[0], s.temp_winding_c[0], s.temp_housing_c[0], np.asarray(s.v_dc_v)[0], out.measured.omega_rad_s[0]
    c = config_of(art, cond, noise=False, bus=bus, resistor=False, load_type="constant", start_running=True, plant={"brake_nm": 0.0, "block_faulted": 0})
    b, got = engine.Bench(c), np.empty((steps, 8))
    b.lib.tb_replay_fault(b.at, engine.FAULTS.index(kind) if kind else 0, severity, phase, 0.5)
    b.lib.tb_replay(b.at, steps, duty.ctypes.data, gates.ctypes.data, loads.ctypes.data, got.ctypes.data)
    e = np.abs(got - want).max(0)
    return {"index": i, "fault": kind or "none", "bus": bus, "gates_open_periods": int((gates == 0).sum()), "current_a": float(max(e[0], e[1])), "speed_rad_s": float(e[2]), "temperature_c": float(max(e[4], e[5])), "bus_v": float(e[6]), "measured_speed_rad_s": float(e[7])}


def k1(index=range(200)) -> dict:
    with cf.ProcessPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(k1_condition, index, chunksize=2))
    worst = {k: max(r[k] for r in rows) for k in LIMITS}
    beyond = [r["index"] for r in rows if any(r[k] > v for k, v in LIMITS.items())]
    return {"conditions": len(rows), "limits": LIMITS, "worst": worst, "beyond": beyond, "pass": not beyond, "rows": rows}


# ------------------------------------------------------------------------------------------------- K3
def _at_period(t_s: float) -> int:
    return int(np.ceil(t_s / PERIOD_S - 1e-9))


def k3_chunk(index) -> dict:
    """The metrics of ``sweep.run_group`` for conditions of ``testbench``, from the trace of the C engine."""
    art, cond = foc(), randomize.conditions("testbench", index)
    si, win = art["profile"].si(), int(round(0.05 / PERIOD_S))
    out = {k: [] for k in ("bad", "peak_a", "speed_error_rad_s", "ripple_a", "i_steady_a", "trips")}
    for i in range(cond.n_env):
        b = engine.Bench(config_of(art, cond, i, bus="stiff", resistor=False, load_type="constant", start_running=True))
        ref = float(cond.omega_ref_rad_s[i])
        b.schedule(0, engine.COMMANDS["setpoint"], ref, 0, 0)
        b.schedule(_at_period(cond.t_load_s[i]), engine.COMMANDS["load"], float(cond.load_nm[i]), 0, 0)
        tr = b.trace(round(cond.duration_s[i] / PERIOD_S) * PERIOD_S)
        i2, iq = tr["i_d"].astype(float) ** 2 + tr["i_q"].astype(float) ** 2, tr["i_q"][-win:].astype(float)
        out["bad"].append(not (np.isfinite(i2).all() and np.isfinite(tr["omega"]).all()))
        out["peak_a"].append(float(np.sqrt(np.nanmax(i2))))
        out["speed_error_rad_s"].append(float(np.abs(ref - tr["omega"][-win:].astype(float)).mean()))
        out["ripple_a"].append(float(iq.std()))
        out["i_steady_a"].append(float(np.sqrt(i2[-win:].mean())))
        out["trips"].append(int(b.read()["trips"]))
    out = {k: np.array(v) for k, v in out.items()}
    out["winding_c"] = thermal.winding_after(si, cond.plant["r_s"], out["i_steady_a"], art["profile"].cycle.get("duration_s", 60.0))
    out["omega_ref"] = cond.omega_ref_rad_s
    return out


def _chunks(n: int, size: int = 50):
    return [range(k, min(n, k + size)) for k in range(0, n, size)]


def _joined(parts: list[dict]) -> dict:
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def k3(n: int = 1000) -> dict:
    with cf.ProcessPoolExecutor(WORKERS) as pool:
        r = _joined(list(pool.map(k3_chunk, _chunks(n))))
    art = foc()

    class Conditions:                       # what `evaluate` reads
        n_env, omega_ref_rad_s = n, r["omega_ref"]

    e = sweep.evaluate(r, Conditions, sweep.Gate1Limits.from_profile(art["profile"].si()))
    return {**e, "trips": sorted({t for m in r["trips"] for t in cbridge.trip_names(int(m))}), "tripped": int((r["trips"] > 0).sum()), "pass": all(e[f"E{i}"]["pass"] for i in range(1, 6))}


# ------------------------------------------------------------------------------------------------- K6 and K7
def k6(losses_w=(100.0, 300.0, 600.0)) -> dict:
    """One hour of the discrete thermal network, 36 million periods, against its analytic solution."""
    art, rows = foc(), []
    model = thermal.ThermalModel(art["profile"].si(), PERIOD_S)
    for p in losses_w:
        b, worst = engine.Bench(engine.configure(art["profile"], art)), 0.0
        for minute in range(1, 61):
            b.lib.tb_heat(b.at, 600000, p)
            r, want = b.read(), np.ravel(model.analytic(60.0 * minute, p))
            worst = max(worst, abs(r["t_winding"] - want[0]), abs(r["t_housing"] - want[1]))
        rows.append({"loss_w": p, "winding_c": r["t_winding"], "analytic_c": float(want[0]), "worst_difference_c": float(worst)})
    return {"rows": rows, "limit_c": 0.5, "worst_c": max(r["worst_difference_c"] for r in rows), "pass": all(r["worst_difference_c"] <= 0.5 for r in rows)}


def k7(hours: float = 1.0) -> dict:
    """One process: the bench at 200 rad/s with 60 N m, noise, bus, resistor and the record."""
    art = foc()
    b = engine.Bench(engine.configure(art["profile"], art, topology="T2"))
    b.command("power", 1)
    b.run(2)
    b.command("setpoint", 200), b.command("load", 60, 1), b.command("run")
    before, t = os.getloadavg()[0], time.perf_counter()
    b.run(3600 * hours)
    wall = time.perf_counter() - t
    r = b.read()
    return {"simulated_s": 3600 * hours, "wall_s": wall, "times_real": 3600 * hours / wall, "machine_load": [before, os.getloadavg()[0]], "cores": os.cpu_count(), "phase": b.phase, "winding_c": r["t_winding"], "limit": 100.0, "limit_s": 60.0, "pass": 3600 * hours / wall >= 100 and wall / hours <= 60}


def table(r: dict) -> str:
    k1_, k3_, k6_, k7_ = (r[k] for k in ("K1", "K3", "K6", "K7"))
    w, v = k1_["worst"], common.verdict
    lines = ["| ID | Measured | Limit | Result |", "|---|---|---|---|",
             f"| K1 | {k1_['conditions']} conditions: currents {w['current_a']:.1e} A, speed {w['speed_rad_s']:.1e} rad/s, temperature {w['temperature_c']:.1e} °C, bus {w['bus_v']:.1e} V | 1e-6 A, 1e-7 rad/s, 1e-6 °C, 1e-6 V | {v(k1_['pass'])} |"]
    e = [k3_[f"E{i}"] for i in range(1, 6)]
    lines += [f"| K3 | {k3_['conditions']} conditions: E1 {e[0]['value']} not finite; E2 peak {e[1]['value']:.1f} A; E3 {100 * e[2]['value']:.1f} %; E4 {100 * e[3]['value']:.1f} %; E5 {e[4]['value']:.1f} °C (uncalibrated); {k3_['tripped']} trips | 0; {e[1]['limit']:.0f} A; 99 %; 99 %; {e[4]['limit']:.0f} °C | {v(k3_['pass'])} |",
              f"| K6 | 1 h at {', '.join(format(x['loss_w'], 'g') for x in k6_['rows'])} W: {k6_['worst_c']:.1e} °C | 0.5 °C | {v(k6_['pass'])} |",
              f"| K7, native | {k7_['times_real']:.0f} times real time; 1 h of motor in {k7_['wall_s']:.1f} s, with a machine load of {k7_['machine_load'][0]:.0f} on {k7_['cores']} cores | 100 times; 60 s | {v(k7_['pass'])} |"]
    faults = sorted({x["fault"] for x in k1_["rows"]})
    return "\n".join(lines) + f"\n\nK1 replays the duties and gates that the C controller gave with `TwinPlant` on the plant in C. It covers {len(faults)} cases ({', '.join(faults)}), the two buses and the gates open. A closed loop is not compared point by point: an encoder edge that changes period changes the current for one period.\n\nThe browser part of K7 and K2 belong to task W3."


PARTS = {"K7": k7, "K6": k6, "K3": k3, "K1": k1}


def main() -> None:
    """Without options, everything. ``--only K1 --part <file>`` measures one criterion; ``--join <files>`` writes the evidence."""
    global WORKERS
    a = argparse.ArgumentParser()
    a.add_argument("--workers", type=int, default=WORKERS)
    a.add_argument("--only", choices=PARTS)
    a.add_argument("--part")
    a.add_argument("--join", nargs="*")
    a = a.parse_args()
    WORKERS = a.workers
    if a.join:
        r = {k: v for f in a.join for k, v in json.loads(Path(f).read_text(encoding="utf-8")).items()}
        if r["engine_sha256"] != engine.sources_sha256():
            raise SystemExit("the parts were measured with other sources")
    else:
        r = {k: fn() for k, fn in PARTS.items() if a.only in (None, k)} | {"engine_sha256": engine.sources_sha256(), "core_sha256": artifact.core_sha256()}
    if a.only:
        Path(a.part).write_text(json.dumps(r, default=float), encoding="utf-8")
        print({k: v["pass"] for k, v in r.items() if k in PARTS})
        return
    common.write("w1_engine", "W1: the engine of the test bench in C", r, table(r), "python -m experiments.motor_twin.w1_engine")


if __name__ == "__main__":
    main()
