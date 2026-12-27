"""T4: the detector network in C. Parity on `faults_validation` (criteria.md, section 5.4). SIMULATED.

    python -m experiments.motor_twin.t4_detector windows     # 2,000 episodes, Python and C accumulators together
    python -m experiments.motor_twin.t4_detector report

The network is the one frozen in MT7. `faults_test` is not used."""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import sys
import time

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.export import artifact, vectors
from driveflow.twin.plant.twin_plant import TwinPlant
from driveflow.twin.train import detector as det
from experiments.motor_twin import common, mt7_detector

HEAVY = common.HEAVY / "t4"
CMD = "python -m experiments.motor_twin.t4_detector windows && python -m experiments.motor_twin.t4_detector report"
LIMIT, GROUP, WINDOWS = 1e-5, 250, 16


def frozen() -> tuple[np.ndarray, det.DetectorNet]:
    fitted = json.loads((mt7_detector.HEAVY / "fit.json").read_text(encoding="utf-8"))
    return np.array(fitted["thresholds"]["limits"]), mt7_detector.load_net(fitted["nets"][fitted["chosen_net"]])


def values() -> dict:
    limits, net = frozen()
    return artifact.detector_values(mt7_detector.PROFILE.si(), 1e-4, limits, net)


def _run(job):
    idx, mult = job
    c = randomize.fault_conditions("faults_validation", idx)
    n = c.n_env
    plant, foc = TwinPlant(), FocController(design(mt7_detector.PROFILE).scaled(mult), n)
    py, cc = det.ResidualAccumulator(mt7_detector.PROFILE.si(), n), cbridge.ResidualBatch(values(), n)
    out, sums, rms, win, ctx, k = plant.reset(mt7_detector.PROFILE, c), [], [], [], np.zeros((3, n)), 0
    while len(win) < WINDOWS:
        m = out.measured
        u = foc.step(m, c.omega_ref_rad_s)
        p = py.step(m, u, c.omega_ref_rad_s)
        w = cc.step(cbridge.pack_measured(m), u, c.omega_ref_rad_s, (foc.i_d_ref, foc.i_q_ref))
        if w is not None:
            win.append(w)
            sums.append(p[0])
            rms.append(p[1])
        if det.SETTLE * det.WINDOW <= k < (det.SETTLE + det.REFERENCE) * det.WINDOW:      # as in MT7
            ctx += np.stack([m.omega_rad_s, foc.i_d_ref, foc.i_q_ref]) / (det.REFERENCE * det.WINDOW)
        out, k = plant.step(u), k + 1
    z = det.statistics(np.array(sums)[det.SETTLE:], np.array(rms)[det.SETTLE:])
    return np.stack(win), z, ctx.T, [f.kind if f else "" for f in c.faults], c.omega_ref_rad_s


def windows(mult=(1.0,) * 5, name="windows"):
    t0 = time.time()
    with cf.ProcessPoolExecutor(2) as pool:
        parts = list(pool.map(_run, [(range(k, k + GROUP), mult) for k in range(0, 2000, GROUP)]))
    join = lambda k, axis: np.concatenate([p[k] for p in parts], axis)
    np.savez_compressed(HEAVY / f"{name}.npz", win=join(0, 1), z=join(1, 1), context=join(2, 0), kinds=join(3, 0), omega=join(4, 0))
    print(f"2,000 episodes, {time.time() - t0:.0f} s")


def python_features(win: np.ndarray):
    """Features and operating point in float64 from the float32 windows (w, n, 30) of the C accumulator."""
    w = win.astype(float).transpose(0, 2, 1)
    sums, rms, ctx = (w[:, :12] + 1j * w[:, 12:24]).reshape(len(w), 3, 4, -1), w[:, 24:27], w[:, 27:]
    first = det.SETTLE
    return det.statistics(sums[first:], rms[first:]), ctx[first: first + det.REFERENCE].mean(0).T


def report():
    d = np.load(HEAVY / "windows.npz")
    limits, net = frozen()
    win, kinds, omega = d["win"], np.array([k or None for k in d["kinds"]], dtype=object), d["omega"]
    skip = det.SETTLE + det.REFERENCE
    ans = vectors.answers({"detector": values()}, win.transpose(1, 0, 2)).transpose(1, 0, 2).astype(float)
    silent = bool((ans[:skip] == -1.0).all())
    c_net, c_thr = ans[skip:, :, 0], ans[skip:, :, 1]
    z, ctx = python_features(win)
    p_net, p_thr = net.unit_score(z, ctx), det.Thresholds(limits).score(z)
    chain = net.unit_score(d["z"], d["context"])
    same = lambda a, b: int(((a > 1.0) != (b > 1.0)).sum())
    err = np.abs(c_net - p_net)
    d1 = {"max_error": float(err.max()), "limit": LIMIT, "different_alarms": int(((c_net > 1.0) != net.alarm(z, ctx)).sum()), "windows": int(err.size), "p99_error": float(np.quantile(err, 0.99)), "closest_to_the_threshold": float(np.abs(p_net - 1.0).min())}
    d1["pass"] = bool(d1["max_error"] <= LIMIT and d1["different_alarms"] == 0 and silent)
    thr = {"max_relative_error": float((np.abs(c_thr - p_thr) / p_thr).max()), "different_alarms": same(c_thr, p_thr)}
    d2 = {"max_error": float(np.abs(c_net - chain).max()), "different_alarms": same(c_net, chain)}
    ev = det.evaluate(c_net > 1.0, kinds, omega)
    fitted = json.loads((mt7_detector.HEAVY / "fit.json").read_text(encoding="utf-8"))
    was = fitted["nets"][fitted["chosen_net"]]["validation"]
    rate = lambda e: f"{100 * e['rate']:.2f} %"
    rows = [f"| False alarms, healthy windows | {rate(was['false_alarm'])} | {rate(ev['false_alarm'])} |"] + [f"| `{k}` detected in 5 windows | {rate(was['faults'][k]['detection'])} | {rate(f['detection'])} |" for k, f in ev["faults"].items()]
    f1 = json.loads((common.OUT / "mt7_f1.json").read_text(encoding="utf-8"))["network"]["faults"]["resistance_asymmetry"]["detection"]
    body = f"""Criteria: [`criteria.md`](criteria.md), section 5.4, committed at `b596f4f` before this code. The network is the one frozen in MT7 (seed 0, {net.macs:,} MAC, float32 in C); it was not trained again and `faults_test` was not used.

| ID | Measured on 2,000 `faults_validation` episodes | Limit | Result |
|---|---|---|---|
| D1 | largest error of the score {d1['max_error']:.1e}, {d1['different_alarms']} different alarms in {d1['windows']:,} windows | 1e-5; 0 | {common.verdict(d1['pass'])} |
| D2 | with the windows also computed in C: largest error {d2['max_error']:.1e}, {d2['different_alarms']} different alarms | reported | — |
| D3 | ESP32-S3 binary in QEMU: see [`mt9_pil_esp32s3.md`](mt9_pil_esp32s3.md) | 1e-5; 0 | see there |

- **The first version in C did not pass D1:** 2.4e-05 on these same windows. It subtracted the healthy reference from large means in float32. The features are now computed from differences; the network, its threshold and the limit are the same.
- **D2, one alarm that differs:** the accumulator adds 1,000 samples in float32, so its windows are not those of Python to the last digit. The limit of D1 is for the detector on the same windows.
- The scored window closest to its threshold is {d1['closest_to_the_threshold']:.1e} away from it.
- **Backup.** The thresholds in C differ from Python by at most {thr['max_relative_error']:.1e} (relative), with {thr['different_alarms']} different alarms. They answer when the artifact has no network or when the network gives no finite number.
- **The C detector says nothing** in the first {skip} windows of every episode: {'confirmed' if silent else '**not true**'}.

## Rates of the C network, next to those of MT7 on the same partition

A check of the port, not a new measurement of criterion F1.

| | MT7, Python | T4, C |
|---|---|---|
{chr(10).join(rows)}

## Margin of criterion F1

In resistance asymmetry the network detected {100 * f1['rate']:.1f} % on `faults_test` ({f1['k']} of {f1['n']}), with a 95 % interval of {100 * f1['low']:.1f} to {100 * f1['high']:.1f} %. It meets F1 (≥ 90 %) by its point value; the lower end of the interval is below 90 %.

The output is an *AI SUGGESTION — REQUIRES VERIFICATION* and is not connected to any trip. It was measured with the designed FOC, at a constant operating point."""
    common.write("t4_detector_net", "T4 — the detector network in C", {"D1": d1, "D2": d2, "thresholds": thr, "silent_before_reference": silent, "macs": net.macs, "validation_c": ev, "validation_mt7": was, "core_sha256": artifact.core_sha256()}, body, CMD)


def retuned():
    """T3, point 7: the frozen network with ``foc_retuned``, on `faults_validation`. Reported as a limit."""
    from experiments.motor_twin import t3_retune

    path = HEAVY / "windows_retuned.npz"
    if not path.exists():
        windows(t3_retune.frozen(), "windows_retuned")
    d, base = np.load(path), json.loads((common.OUT / "t4_detector_net.json").read_text(encoding="utf-8"))["validation_c"]
    skip = det.SETTLE + det.REFERENCE
    ans = vectors.answers({"detector": values()}, d["win"].transpose(1, 0, 2)).transpose(1, 0, 2)[skip:]
    kinds = np.array([k or None for k in d["kinds"]], dtype=object)
    ev, thr = (det.evaluate(ans[..., k] > 1.0, kinds, d["omega"]) for k in (0, 1))
    pc = lambda w: f"{100 * w['rate']:.2f} % [{100 * w['low']:.2f}, {100 * w['high']:.2f}]"
    line = lambda text, get: f"| {text} | {pc(get(base))} | {pc(get(ev))} | {pc(get(thr))} |"
    rows = [line("False alarms, healthy windows", lambda e: e["false_alarm"]), line("Healthy episodes with any alarm", lambda e: e["healthy_episodes_alarmed"])] + [line(f"`{k}` detected in 5 windows", lambda e, k=k: e["faults"][k]["detection"]) for k in ev["faults"]]
    fa, low = ev["false_alarm"]["rate"], [k for k, f in ev["faults"].items() if f["detection"]["rate"] < 0.90]
    body = f"""The detector was trained and calibrated with the designed FOC. This is the same frozen network, in C, watching the same 2,000 `faults_validation` machines driven by `foc_retuned`. 95 % Wilson intervals.

| | Designed FOC, network | `foc_retuned`, network | `foc_retuned`, backup thresholds |
|---|---|---|---|
{chr(10).join(rows)}

- **False alarms with `foc_retuned`:** {100 * fa:.2f} %, {'inside' if fa <= 0.01 else '**above**'} the 1 % of criterion F1.
- **Faults under 90 %:** {', '.join(f'`{k}`' for k in low) or 'none'}.
- This is a measurement of a limit and not criterion F1: the partition is the one the threshold was calibrated on, with the other controller. Nothing was adjusted after seeing it.
- It holds for a constant operating point only."""
    common.write("t3_detector", "T3 — the detector with the retuned FOC", {"designed_c": base, "retuned_network": ev, "retuned_thresholds": thr}, body, "python -m experiments.motor_twin.t4_detector retuned")


if __name__ == "__main__":
    HEAVY.mkdir(parents=True, exist_ok=True)
    {"windows": windows, "report": report, "retuned": retuned}[sys.argv[1]]()
