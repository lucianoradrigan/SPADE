"""V2 (2026-12-27): the initial angle with an incremental encoder (criteria.md, sections 5.9 and 5.10).

    python -m experiments.motor_twin.v2_initial_angle run      # 1,000 conditions of `startup_b`, every case
    python -m experiments.motor_twin.v2_initial_angle check    # E1-E5 of the designed FOC with an angle error of 5°
    python -m experiments.motor_twin.v2_initial_angle report"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import sys

import numpy as np

from driveflow.twin import randomize, sweep
from driveflow.twin.control import startup as st
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.control.limits import bringup_torque
from driveflow.twin.plant import inverter, sensors
from driveflow.twin.plant.incremental import DryFrictionPlant, IncrementalEncoder
from driveflow.twin.plant.twin_plant import PERIOD_S, TwinPlant
from driveflow.twin.profile import MotorProfile
from experiments.motor_twin import common

PROFILE = MotorProfile.load("spade_pmsm_stock")
SI, FOC = PROFILE.si(), design(PROFILE)
HEAVY = common.HEAVY / "v2"
LOADS = ("none", "friction", "constant")
LOAD_SHARE = 0.5   # of the bring-up torque


def conditions(partition: str, index, load: str):
    """The machines of a partition at rest, with the load of this study and a random index position."""
    c = randomize.conditions(partition, index)
    rng = [np.random.default_rng([int(s), 3]) for s in c.seeds]
    share, sign, where = np.array([(g.uniform(0.0, LOAD_SHARE), g.choice([-1.0, 1.0]), g.uniform(-np.pi, np.pi)) for g in rng]).T
    c.load_nm = share * bringup_torque(FOC) * (0.0 if load == "none" else sign if load == "constant" else 1.0)
    c.t_load_s = np.zeros(c.n_env)
    return c, where


def episode(partition: str, index, load: str = "none", cfg: st.StartupConfig | None = None, index_present: bool = True, counts: int = 16384) -> dict:
    """Both methods in one run: the method "align" is judged when the alignment ends, and "index" at the end."""
    cfg = cfg or st.StartupConfig()
    c, where = conditions(partition, index, load)
    n = c.n_env
    if load == "constant":     # a brake holds the shaft until the current of the field is complete
        c.t_load_s = np.full(n, cfg.calibrate_s + cfg.ramp_s)
    plant = (DryFrictionPlant if load == "friction" else TwinPlant)(sensor=sensors.SensorConfig(encoder_counts=counts))
    out = plant.reset(PROFILE, c)
    enc = IncrementalEncoder(plant, where, index_present)
    seq = st.Startup(FOC, SI, n, enc.stored_angle(), cfg)
    turned, seen, latched = enc.read()
    keep = {k: np.zeros(n) for k in ("peak_a", "speed", "volts", "travel", "back", "time_s")}
    shaft, before, r = np.zeros(n), out.true.theta_e_rad / plant.p["pole_pairs"], {}
    while True:
        live = seq.phase < st.DONE
        if not live.any():
            break
        ua, ub, on = seq.step(out.measured, turned, seen, latched)
        volts = np.hypot(ua, ub) / (out.measured.v_dc_v / np.sqrt(3.0))
        out = plant.step_duty(np.stack(inverter.svpwm(*inverter.limit_circular(ua, ub, out.measured.v_dc_v), out.measured.v_dc_v), -1), on)
        turned, seen, latched = enc.read()
        mech = out.true.theta_e_rad / plant.p["pole_pairs"]
        shaft, before = shaft + sensors.wrap(mech - before), mech
        for k, v in {"peak_a": np.abs(out.true.i_abc_a).max(1), "speed": np.abs(out.true.omega_rad_s), "volts": volts, "travel": np.abs(shaft), "back": -shaft, "time_s": np.full(n, seq.k * PERIOD_S)}.items():
            keep[k] = np.where(live, np.maximum(keep[k], v), keep[k])
        if seq.k == seq.k_align:
            r |= {f"align_{k}": v.copy() for k, v in keep.items()} | {"align_reason": seq.align_reason.copy(), "followed": np.rad2deg(seq.followed), "align_error": np.rad2deg(sensors.wrap(seq.angle(turned) - out.true.theta_e_rad)), "align_omega": np.abs(out.true.omega_rad_s)}
        done = live & (seq.phase >= st.DONE)
        if done.any():
            e = np.rad2deg(sensors.wrap(seq.angle(turned) - out.true.theta_e_rad))
            r["index_error"] = np.where(done, e, r.get("index_error", np.zeros(n)))
    return r | {f"index_{k}": v for k, v in keep.items()} | {"index_reason": seq.reason, "jump": np.rad2deg(seq.jump), "load_nm": c.load_nm, "phase": seq.phase, "offset_error_a": np.abs(seq.offset - c.current_offset_a).max(1)}


def summary(r: dict, method: str) -> dict:
    ok = r[f"{method}_reason"] == 0
    e = np.abs(r[f"{method}_error"])
    return {"n": len(ok), "completed": int(ok.sum()), "reasons": {st.REASONS[k]: int((r[f"{method}_reason"] == k).sum()) for k in range(1, 6)}, "error_deg_median": float(np.median(e[ok])) if ok.any() else None, "error_deg_p95": float(np.percentile(e[ok], 95)) if ok.any() else None,
            "error_deg_worst": float(e[ok].max()) if ok.any() else None, **{k: float(r[f"{method}_{k}"].max()) for k in ("peak_a", "speed", "volts", "travel", "back", "time_s")}}


CASES = {"none": dict(load="none"), "friction": dict(load="friction"), "constant": dict(load="constant"), "none, no index": dict(load="none", index_present=False), "friction, no index": dict(load="friction", index_present=False),
         "no offset average": dict(load="none", cfg=st.StartupConfig(calibrate=False)), "no damping": dict(load="none", cfg=st.StartupConfig(damping_a_s=0.0)), "4000 counts": dict(load="none", counts=4000), "10000 counts": dict(load="none", counts=10000)}
MAIN = list(CASES)[:5]


def _job(job):
    name, first = job
    r = episode("startup_b", range(first, first + 125), **CASES[name])
    np.savez_compressed(HEAVY / f"{name.replace(' ', '_').replace(',', '')}_{first}.npz", **r)
    return name, first


def run():
    HEAVY.mkdir(parents=True, exist_ok=True)
    jobs = [(n, k) for n in CASES for k in range(0, 1000 if n in MAIN else 250, 125)]
    with cf.ProcessPoolExecutor(4) as pool:
        for done in pool.map(_job, jobs):
            print(*done, flush=True)
ADMISSIBLE_DEG, CURRENT_A, SPEED, TIME_S, VOLTS = 5.0, 24.0, 0.1 * SI["omega_nominal"], 10.0, 0.1


def _check_job(job):
    sign, idx = job
    c = randomize.conditions("validation", idx)
    c.encoder_offset_rad = np.full(c.n_env, sign * np.deg2rad(ADMISSIBLE_DEG))
    return sign, idx, sweep.run_group(PROFILE, c, lambda n: FocController(FOC, n))


def check():
    c, out = randomize.conditions("validation"), {1: {}, -1: {}}
    with cf.ProcessPoolExecutor(4) as pool:
        for sign, idx, res in pool.map(_check_job, [(s, g) for g in sweep.groups(c.duration_s)[::-1] for s in (1, -1)]):
            for k, v in res.items():
                out[sign].setdefault(k, np.empty(c.n_env, dtype=v.dtype))[idx] = v
    lim = sweep.Gate1Limits.from_profile(SI)
    (HEAVY / "check.json").write_text(json.dumps({f"{s * ADMISSIBLE_DEG:+g}": {k: {"value": float(e["value"]), "pass": bool(e["pass"])} for k, e in sweep.evaluate(r, c, lim).items() if k[0] == "E"} for s, r in out.items()}) + "\n", encoding="utf-8")


def _case(name: str, folder=HEAVY) -> dict:
    parts = [np.load(folder / f"{name.replace(' ', '_').replace(',', '')}_{k}.npz") for k in range(0, 1000 if name in MAIN else 250, 125)]
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0].files}


def verdict(r: dict, method: str) -> dict:
    s = summary(r, method)
    done, e = r[f"{method}_reason"] == 0, np.abs(r[f"{method}_error"])
    s["silent"] = int((e[done] > ADMISSIBLE_DEG).sum())
    s["inside_limits"] = bool(s["peak_a"] <= CURRENT_A and s["speed"] <= SPEED and s["time_s"] <= TIME_S and s["volts"] <= VOLTS + 1e-9)
    s["pass"] = bool(s["completed"] >= 0.99 * s["n"] and s["silent"] == 0 and s["inside_limits"])
    return s


def report():
    data = {n: _case(n) for n in CASES}
    v = {n: {m: verdict(r, m) for m in ("align", "index")} for n, r in data.items()}
    five = json.loads((HEAVY / "check.json").read_text(encoding="utf-8"))
    names = {"none": "none", "friction": "dry friction", "constant": "constant torque"}
    deg = lambda x: "—" if x is None else f"{x:.2f}°"
    row = lambda load, m: (lambda s: f"| {names[load]} | `{m}` | {s['completed']} | {s['n'] - s['completed']} | **{s['silent']}** | {deg(s['error_deg_median'])} | {deg(s['error_deg_p95'])} | {deg(s['error_deg_worst'])} | {common.verdict(s['pass'])} |")(v[load][m])
    lim = lambda load, m: (lambda s: f"| {names.get(load, load)} | `{m}` | {s['peak_a']:.1f} A | {s['speed']:.1f} rad/s | {s['time_s']:.2f} s | {100 * s['volts']:.1f} % | {np.rad2deg(s['travel']):.0f}° | {np.rad2deg(s['back']):.0f}° | {common.verdict(s['inside_limits'])} |")(v[load][m])
    edges = np.linspace(0.0, LOAD_SHARE, 6)

    def level(load):
        out, share = [], np.abs(data[load]["load_nm"]) / bringup_torque(FOC)
        for lo, hi in zip(edges, edges[1:]):
            k = (share >= lo) & (share < hi)
            cell = []
            for m in ("align", "index"):
                done, e = data[load][f"{m}_reason"][k] == 0, np.abs(data[load][f"{m}_error"][k])
                cell += [f"{int(done.sum())} of {int(k.sum())}", f"{int((e[done] > ADMISSIBLE_DEG).sum())}"]
            out.append(f"| {names[load]} | {100 * lo:.0f}–{100 * hi:.0f} % | " + " | ".join(cell) + " |")
        return out

    def highest(load, m):
        share, best = np.abs(data[load]["load_nm"]) / bringup_torque(FOC), 0.0
        for hi in edges[1:]:
            k = share < hi
            done, e = data[load][f"{m}_reason"][k] == 0, np.abs(data[load][f"{m}_error"][k])
            if done.mean() < 0.99 or (e[done] > ADMISSIBLE_DEG).any():
                break
            best = hi
        return f"{100 * best:.0f} % ({best * bringup_torque(FOC):.1f} N·m)" if best else "none of the levels"

    first = {n: {m: verdict(_case(n, HEAVY / "first"), m) for m in ("align", "index")} for n in LOADS}
    over = int((_case("none", HEAVY / "first")["index_peak_a"] > CURRENT_A).sum())
    old = lambda load, m: (lambda s: f"| {names[load]} | `{m}` | {s['completed']} | {s['silent']} | {deg(s['error_deg_worst'])} | {s['peak_a']:.1f} A | {common.verdict(s['pass'])} |")(first[load][m])
    missing = {n: v[n]["index"] for n in ("none, no index", "friction, no index")}
    stops = {n: s["completed"] == 0 and s["inside_limits"] for n, s in missing.items()}
    why = lambda s: ", ".join(f"{k} {n}" for k, n in s["reasons"].items() if n) or "—"
    extra = lambda n: (lambda s: f"| {n} | {s['completed']} of {s['n']} | {s['silent']} | {deg(s['error_deg_worst'])} | {s['peak_a']:.1f} A | {why(s)} |")(v[n]["align"])
    body = f"""Definition: [`criteria.md`](criteria.md), sections 5.9 and 5.10, committed before measuring. 1,000 machines of the new partition `startup_b` (seeds 65000–65999) per load. **This is the second version of the sequence**; the first one is at the end. Python only: **the firmware has none of this**, and `G4-alignment` stays `not_executed`. What it means for the firmware: [`motor_twin_initial_angle.md`](../../motor_twin_initial_angle.md).

`align`: a field turns the rotor to a known angle. `index`: the same, then a slow turn until the index. Loads up to 50 % of the bring-up torque (3.7 N·m).

| Load | Method | Finished, of 1,000 | Gave up | Finished with more than 5° | Median error | 95 % | Worst | Verdict |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(row(n, m) for n in LOADS for m in ("align", "index"))}

- Passes with ≥ 99 % finished, none of them over 5° electrical, and every limit below held.
- The sequence also gives up if the rotor runs away (15 rad/s, or one electrical turn while aligning). That was in the code committed before measuring, but section 5.9 does not mention it.
- **The error of `index` is the error of the stored angle, ±2°, which is an assumption.** Nobody has commissioned an encoder.
- Reasons for giving up: {'; '.join(f"{names[n]}, `{m}`: {why(v[n][m])}" for n in LOADS for m in ("align", "index") if v[n][m]["completed"] < 1000)}.

## Limits of `SAFE_BRINGUP` and movement of the shaft

| Load | Method | True current (≤ 24 A) | Speed (≤ 31.4 rad/s) | Time (≤ 10 s) | Voltage (≤ 10 %) | Furthest turn, mechanical | Furthest backwards, mechanical | Limits |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(lim(n, m) for n in LOADS for m in ("align", "index"))}

Without load, `align` turns the shaft backwards by more than 5° mechanical in {int((np.rad2deg(data["none"]["align_back"]) > 5).sum())} of 1,000 machines: it cannot know which way the rotor will go.

## By load level

| Load | Share of the bring-up torque | `align` finished | over 5° | `index` finished | over 5° |
|---|---|---|---|---|---|
{chr(10).join(level("friction") + level("constant"))}

Highest load level, starting from zero, under which a method still finishes in ≥ 99 % with no error over 5°: {'; '.join(f"{names[n]}, `{m}`: **{highest(n, m)}**" for n in ("friction", "constant") for m in ("align", "index"))}.

## If the index does not appear

| Load | Says it has finished | Longest attempt; furthest turn of the shaft, alignment included | Why it stopped | Result |
|---|---|---|---|---|
{chr(10).join(f"| {n.split(',')[0]} | {s['completed']} of 1,000 | {s['time_s']:.2f} s; {np.rad2deg(s['travel']) / 360:.2f} turns | {why(s)} | {common.verdict(stops[n])} |" for n, s in missing.items())}

## What the sequence needs (first 250 seeds, without load, method `align`)

| Variant | Finished | Over 5° | Worst error | True current | Why it gave up |
|---|---|---|---|---|---|
{chr(10).join(extra(n) for n in list(CASES)[5:])}

## Is 5° admissible?

E1–E5 of the designed FOC on the 1,000 `validation` conditions with that error in all of them:

| Error | {' | '.join(five['+5'])} |
|---|{'---|' * len(five['+5'])}
{chr(10).join(f"| {a}° | " + " | ".join(f"{e['value']:.4g}: {common.verdict(e['pass'])}" for e in r.values()) + " |" for a, r in five.items())}

## The first version of the sequence, seeds 64000–64999

It failed the current limit: {over} of 1,000 machines without load went over 24 A. The noise of the current sensors passed through too high a gain. The second version halves the current gains and changes nothing else.

| Load | Method | Finished, of 1,000 | Over 5° | Worst error | True current | Verdict |
|---|---|---|---|---|---|---|
{chr(10).join(old(n, m) for n in LOADS for m in ("align", "index"))}

**Not covered:** cogging torque, a compliant shaft, a noisy index, a wrong phase order, the C core, a real motor."""
    common.write("v2_initial_angle", "V2 — the initial angle with an incremental encoder", {"seeds": [65000, 65999], "cases": v, "first_version": first, "missing_index_stops": stops, "check_5_deg": five}, body, "python -m experiments.motor_twin.v2_initial_angle report")


if __name__ == "__main__":
    {"run": run, "check": check, "report": report}[sys.argv[1]]()
