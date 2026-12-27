"""T2: link loss and braking (criteria.md, section 5.2).

    python -m experiments.motor_twin.t2_braking explore     # the drive before T2: ramp without limits, and an immediate cut
    python -m experiments.motor_twin.t2_braking regression  # E1-E5 on `validation`, bit by bit against the run before T2
    python -m experiments.motor_twin.t2_braking capacity    # post-hoc: the smallest capacitance that meets B2
    python -m experiments.motor_twin.t2_braking report      # after `mt10_artifacts measure foc`"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import sys

import numpy as np

from driveflow.twin import cbridge, sweep
from driveflow.twin.control.foc import design
from driveflow.twin.export import artifact
from driveflow.twin.gate import braking, evidence
from driveflow.twin.library import SHIPPED
from driveflow.twin.plant.twin_plant import TwinOptions
from experiments.motor_twin import common, mt4_gate1

PROFILE, SI = mt4_gate1.PROFILE, mt4_gate1.SI
VALUES = cbridge.params_values(design(PROFILE), SI)
HEAVY = common.HEAVY / "t2"
SCAN_MF = (6, 8, 10, 12, 15, 20, 25, 30, 40)
BEFORE_T2 = "128fcc6"                      # the pre-registration commit: criteria written, code not changed yet


def save(name, data):
    HEAVY.mkdir(parents=True, exist_ok=True)
    (HEAVY / f"{name}.json").write_text(json.dumps(data, indent=1, default=float) + "\n", encoding="utf-8")
    print(json.dumps(data, indent=1, default=float))


def unlimited() -> dict:
    """The controller before T2: no voltage limit and no maximum time."""
    v = json.loads(json.dumps(VALUES))
    v["limits"].update(v_brake_lo=1e6, v_brake_hi=2e6, ramp_periods=10**9)
    return v


def _explore(job):
    name, n, inertia, coast, observe = job
    c = braking.running("tuning", range(n), False, inertia)
    r = braking.episode(PROFILE, unlimited(), c, TwinOptions(), observe, True, coast=coast)
    v5 = np.sqrt(c.v_dc**2 + 2 * r["returned_j"] / 5e-3)
    return {"case": name, "motors": n, "output_off_s_max": float(np.nanmax(r["off_s"])), "stopped": int(np.isfinite(r["stop_s"]).sum()), "returned_j_median": float(np.median(r["returned_j"])), "returned_j_max": float(r["returned_j"].max()),
            "would_exceed_the_trip_with_5_mF": int((v5 > VALUES["limits"]["v_dc_max"]).sum())}


def explore():
    jobs = [("ramp, no load", 100, 1.0, False, 3.5), ("ramp, no load, inertia x 10", 40, 10.0, False, 3.5), ("cut at 20 ms, no load", 100, 1.0, True, 3.0)]
    with cf.ProcessPoolExecutor(2) as pool:
        save("explore", {"partition": "tuning, from seed 10000", "controller": "designed FOC without the voltage limit and without the maximum time", "rows": list(pool.map(_explore, jobs))})


def regression():
    old = common.HEAVY / "gate1" / "mt4_gate1_foc_validation.npz"
    keep = HEAVY / "gate1_validation_before_T2.npz"
    HEAVY.mkdir(parents=True, exist_ok=True)
    if not keep.exists():
        keep.write_bytes(old.read_bytes())
    before = np.load(keep)
    cond, res, _ = mt4_gate1.sweep_partition("validation", design(PROFILE))
    ev = sweep.evaluate(res, cond, sweep.Gate1Limits.from_profile(SI))
    same = {k: bool(np.array_equal(res[k], before[k])) for k in before.files}
    old_ev = json.loads((common.OUT / "mt4_gate1_foc_validation.json").read_text(encoding="utf-8"))["evaluation"]
    save("regression", {"evaluation": ev, "bit_identical": same, "same_verdicts": all(ev[k]["pass"] == old_ev[k]["pass"] for k in ("E1", "E2", "E3", "E4", "E5"))})


def _scan(job):
    mf, load, partition, index, observe = job
    return {"mf": mf, "partition": partition, **braking.brake(PROFILE, VALUES, 1e-3 * mf, load, index, partition, observe)}


def capacity():
    with cf.ProcessPoolExecutor(2) as pool:
        rows = list(pool.map(_scan, [(mf, False, "tuning", range(250), 0.3) for mf in SCAN_MF]))
        bad = [r["mf"] for r in rows if r["overvoltage_trips"]]
        best = min((mf for mf in SCAN_MF if mf > max(bad, default=0)), default=None)
        check = list(pool.map(_scan, [(best, load, "validation", None, braking.OBSERVE_S) for load in (True, False)])) if best else []
    save("capacity", {"label": "post-hoc", "scan": rows, "smallest_mf": best, "validation": check})


def report():
    art = artifact.load(SHIPPED / "foc")
    b, why = evidence.read(art, "braking")
    par, _ = evidence.read(art, "parity")
    if (par or {}).get("partition"):
        sys.exit("closed round: this report was written with the parity evidence of 20 `validation` conditions")
    tr, _ = evidence.read(art, "trips")
    ft, _ = evidence.read(art, "false_trips")
    if None in (b, par, tr, ft):
        sys.exit(f"measure the artifact first: {why}")
    ex, reg, cap = (json.loads((HEAVY / f"{n}.json").read_text(encoding="utf-8")) for n in ("explore", "regression", "capacity"))
    v = common.verdict
    b1, b2, e = b["B1"], b["B2"], reg["evaluation"]
    s1 = all(i["pass"] for i in tr["injections"]) and ft["false_trips"] == 0
    c1, c1b, c2 = par["C1"]["value"], b["C1_braking"], par.get("C2_quantized", par["C2"])   # the C2 of that round
    ok2 = c2["i_q_rmse_pct_of_i_max"] <= 0.5 and c2["omega_rmse_pct_of_nominal"] <= 0.1
    b3 = reg["same_verdicts"] and all(reg["bit_identical"].values()) and c1 <= 1e-5 and c1b["value"] <= 1e-5 and ok2 and s1
    over27 = " ".join(f"{k}: {n:,} overspeed trips in {r['runs']:,} loaded runs." for k, c in b2.items() for r in c["cells"] if (n := r["other_trips"].get("overspeed", 0)))
    met = [k for k, r in b2.items() if r["overvoltage_trips"] == 0]
    c_best = cap["validation"]
    body = f"""Criteria: [`criteria.md`](criteria.md), section 5.2, committed at `{BEFORE_T2}` before this code. Artifact `{art['manifest']['id']}`, C core.

| ID | Measured | Limit | Result |
|---|---|---|---|
| B1 | output cut at worst {b1['worst_s']:.3f} s after the last message, {b1['late']} late of {b1['runs']:,} runs | {b1['limit_s']:.3f} s in 100 % | {v(b1['late'] == 0)} |
""" + "\n".join(f"| B2, {k} | {r['overvoltage_trips']:,} overvoltage trips in {r['runs']:,} runs | 0 | {v(r['overvoltage_trips'] == 0)} |" for k, r in b2.items()) + f"""
| B3 | E1–E5 on `validation`: same verdicts, metrics {'bit-identical' if all(reg['bit_identical'].values()) else '**different**'} to those before T2; C1 {c1:.1e}; C1 while the voltage limit acts {c1b['value']:.1e} ({c1b['limited_steps']:,} limited steps); C2 i_q {c2['i_q_rmse_pct_of_i_max']:.3f} %, ω {c2['omega_rmse_pct_of_nominal']:.4f} %; S1 {sum(i['pass'] for i in tr['injections'])} of {len(tr['injections'])}, {ft['false_trips']} false trips in {ft['conditions']:,} | no change of verdict; 1e-5; 0.5 % and 0.1 % | {v(b3)} |

## B1 by case (bus `stiff`)

| Inertia | Load | Worst time | Cut by the maximum time | Highest speed at the cut | Energy returned, max |
|---|---|---|---|---|---|
""" + "\n".join(f"| × {r['inertia']:g} | {r['load']} | {r['worst_s']:.3f} s | {r['cut_by_time']} of {r['runs']:,} | {r['speed_at_cut_max_rad_s']:.0f} rad/s | {r['returned_j_max']:,.0f} J |" for r in b1["cells"]) + """

A cut by the maximum time leaves the motor coasting: it stops only by friction and load. That is the decided behaviour, not a failure.

## B2 by case (bus `one_quadrant`)

| Capacitance (assumed) | Load | Overvoltage trips | Highest bus voltage | Stopped within 1.5 s | Other trips |
|---|---|---|---|---|---|
""" + "\n".join(f"| {k} | {r['load']} | {r['overvoltage_trips']} of {r['runs']:,} | {r['peak_v_max']:.0f} V | {r['stopped']} | {', '.join(f'{a}: {n}' for a, n in r['other_trips'].items()) or 'none'} |" for k, c in b2.items() for r in c["cells"]) + f"""

- **Why a small capacitor fails.** When the limit starts to act (+13 %, 373 V) the braking current is already flowing. Up to 396 V a capacitor C takes ½·C·(396² − 373²) = {0.5e-3 * (396**2 - 372.9**2):.1f} J per mF. The motor's inductances alone hold up to {0.75 * (SI['l_d'] * _i('d')**2 + SI['l_q'] * _i('q')**2):.0f} J at 240 A, and they give most of it back while the current falls. No limit that starts at +13 % can avoid that.
- **A second cause, at high speed.** Near the top speed the inverter already uses all its voltage, so it cannot turn the current off quickly: in the `tuning` motor that trips with 15 mF (262 rad/s) the q current is still about -200 A when its reference is already zero and the voltage is saturated, and the bus keeps rising. This is why a few motors need far more capacitance than the energy estimate says.
- **S-27, a load that pushes: B2 does not see it.** {over27} The load of a condition is a constant torque. When the motor has stopped, the capacitor is still at about 389 V, so the voltage limit leaves the drive without torque to hold the shaft, and the load turns it backwards until the overspeed trip. On the bus `stiff` it holds. Without load it does not happen. After any trip the output is off and that same load keeps accelerating the motor; the bus voltages above 1,000 V are its back-EMF, rectified, and mean only that nothing in the model stops it.
- **Smallest capacitance that meets B2 (post-hoc):** {f"**{cap['smallest_mf']} mF**, found with {cap['scan'][0]['runs']} `tuning` motors without load among {', '.join(str(m) for m in SCAN_MF)} mF" if cap['smallest_mf'] else 'none of those scanned'}{'; over the 1,000 `validation` conditions, with and without load, it gives ' + ' and '.join(str(r['overvoltage_trips']) for r in c_best) + ' trips' if c_best else ''}. The band and the trip were not moved.
- **What it costs:** with an almost empty bus margin the motor barely brakes, so it does not stop in 1.5 s in the runs above that did not end. A bench that must stop quickly needs a braking resistor or a supply that absorbs energy.

| Scan, `tuning`, no load, 0.3 s | """ + " | ".join(f"{r['mf']} mF" for r in cap["scan"]) + " |\n|---|" + "---|" * len(cap["scan"]) + "\n| Overvoltage trips | " + " | ".join(f"{r['overvoltage_trips']} of {r['runs']}" for r in cap["scan"]) + " |\n| Highest bus voltage | " + " | ".join(f"{r['peak_v_max']:.0f} V" for r in cap["scan"]) + f""" |

## The exploratory table of 2026-12-26, repeated

The controller without the two limits, bus `stiff`, {ex['partition']}. Informative.

| Case | Output off, worst | Stopped | Energy returned: median, max | Would pass 396 V with 5 mF |
|---|---|---|---|---|
""" + "\n".join(f"| {r['case']} | {r['output_off_s_max']:.2f} s | {r['stopped']} of {r['motors']} | {r['returned_j_median']:,.0f} J, {r['returned_j_max']:,.0f} J | {r['would_exceed_the_trip_with_5_mF']} of {r['motors']} |" for r in ex["rows"]) + """

The inverter is modelled without losses and the capacitance is assumed: no supply or bus is defined for the bench."""
    common.write("t2_braking", "T2 — link loss and braking", {"B1": b1, "B2": b2, "B3": {"pass": b3, **reg, "C1": c1, "C1_braking": c1b, "C2": c2, "S1": s1}, "B2_met_by": met, "capacity_posthoc": cap, "exploratory": ex, "artifact": art["manifest"]["id"], "core_sha256": artifact.core_sha256()}, body, "python -m experiments.motor_twin.t2_braking report")


def _i(axis):
    from driveflow.twin.control.mtpa import mtpa_id_iq

    return mtpa_id_iq(SI["i_max"], SI)[axis == "q"]


if __name__ == "__main__":
    {"explore": explore, "regression": regression, "capacity": capacity, "report": report}[sys.argv[1]]()
