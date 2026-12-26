"""MT7: features of the residual detector, its two versions, and criterion F1.

    python -m experiments.motor_twin.mt7_detector features tuning
    python -m experiments.motor_twin.mt7_detector features faults_validation
    python -m experiments.motor_twin.mt7_detector fit                          # thresholds and three networks
    python -m experiments.motor_twin.mt7_detector features faults_test         # after `fit` is committed
    python -m experiments.motor_twin.mt7_detector test                         # once

The motors are driven by the FOC of MT3; the detector reads only measured signals and commands."""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import sys
import time

import numpy as np
import yaml

from driveflow.twin import randomize
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.plant.twin_plant import TwinPlant
from driveflow.twin.profile import REPO_ROOT, MotorProfile
from driveflow.twin.train import detector as det
from experiments.motor_twin import common

PROFILE = MotorProfile.load("spade_pmsm_stock")
HEAVY = common.HEAVY / "mt7"
CFG = REPO_ROOT / "configs" / "motor_twin" / "training" / "detector.yaml"
GROUP = 250


def config() -> dict:
    return yaml.safe_load(CFG.read_text(encoding="utf-8"))


def _run(job):
    partition, idx = job
    c = randomize.fault_conditions(partition, idx)
    params, n = design(PROFILE), c.n_env
    plant, foc, acc = TwinPlant(), FocController(params, n), det.ResidualAccumulator(PROFILE.si(), n)
    out, sums, rms = plant.reset(PROFILE, c), [], []
    ctx = np.zeros((3, n))
    for k in range(16 * det.WINDOW + 1):
        m = out.measured
        u = foc.step(m, c.omega_ref_rad_s)
        w = acc.step(m, u, c.omega_ref_rad_s)
        if w is not None:
            sums.append(w[0])
            rms.append(w[1])
        if 3 * det.WINDOW <= k < 8 * det.WINDOW:
            ctx += np.stack([m.omega_rad_s, foc.i_d_ref, foc.i_q_ref]) / (5 * det.WINDOW)
        out = plant.step(u)
    kinds = [f.kind if f else "" for f in c.faults]
    return det.statistics(np.array(sums)[det.SETTLE:], np.array(rms)[det.SETTLE:]), ctx.T, kinds, c.omega_ref_rad_s


def features(partition: str):
    if partition == "faults_test" and not (HEAVY / "fit.json").exists():
        sys.exit("fit first: the thresholds must exist before `faults_test` is simulated")
    lo, hi = config()["train_conditions"] if partition == "tuning" else (0, len(randomize.partition_seeds(partition)))
    t0 = time.time()
    jobs = [(partition, range(k, min(k + GROUP, hi))) for k in range(lo, hi, GROUP)]
    with cf.ProcessPoolExecutor(2) as pool:
        parts = list(pool.map(_run, jobs))
    np.savez_compressed(HEAVY / f"{partition}.npz", z=np.concatenate([p[0] for p in parts], 1), context=np.concatenate([p[1] for p in parts]), kinds=np.concatenate([p[2] for p in parts]), omega=np.concatenate([p[3] for p in parts]))
    print(partition, hi - lo, "episodes,", f"{time.time() - t0:.0f} s")


def load(partition: str):
    d = np.load(HEAVY / f"{partition}.npz")
    return d["z"], d["context"], np.array([k or None for k in d["kinds"]], dtype=object), d["omega"]


def summary(ev: dict) -> str:
    pc = lambda w: "—" if w["rate"] is None else f"{100 * w['rate']:.1f} % [{100 * w['low']:.1f}, {100 * w['high']:.1f}]"
    zones = list(next(iter(ev["faults"].values()))["by_speed"])
    head = "| Fault | Detected in 5 windows (95 % CI) | Windows alarmed | " + " | ".join(f"{z} rad/s" for z in zones) + " | ≥ 90 % |\n|" + "---|" * (4 + len(zones)) + "\n"
    rows = "\n".join(f"| `{k}` | {pc(f['detection'])} | {100 * f['per_window']:.0f} % | " + " | ".join(pc(f["by_speed"][z]) for z in zones) + f" | {'yes' if f['detection']['rate'] >= 0.9 else '**no**'} |" for k, f in ev["faults"].items())
    fa = ev["false_alarm"]
    return f"False alarms: {pc(fa)} of {fa['n']:,} healthy windows (limit 1 %). Healthy episodes with any alarm: {pc(ev['healthy_episodes_alarmed'])}.\n\n{head}{rows}"


def fit():
    cfg = config()
    zt, ct, kt, _ = load("tuning")
    zv, cv, kv, wv = load("faults_validation")
    healthy = np.array([k is None for k in kv])
    base = det.Thresholds.fit(zv[:, healthy], cfg["target_false_alarm"])
    res = {"thresholds": {"limits": base.limits.tolist(), "validation": det.evaluate(base.alarm(zv), kv, wv)}, "nets": []}
    for seed in cfg["seeds"]:
        t0 = time.time()
        net = det.train_net(zt, ct, np.array([k is not None for k in kt]), cfg["net"], seed).calibrate(zv[:, healthy], cv[healthy], cfg["target_false_alarm"])
        ev = det.evaluate(net.alarm(zv, cv), kv, wv)
        res["nets"].append({"seed": seed, "macs": net.macs, "threshold": net.threshold, "mean": net.mean.tolist(), "scale": net.scale.tolist(), "weights": [[w.tolist(), b.tolist()] for w, b in net.weights], "validation": ev, "seconds": time.time() - t0})
        print("net", seed, net.macs, "MAC", {k: round(f["detection"]["rate"], 3) for k, f in ev["faults"].items()}, flush=True)
    mean_rate = lambda ev: float(np.mean([f["detection"]["rate"] for f in ev["faults"].values()]))
    res["chosen_net"] = int(np.argmax([mean_rate(n["validation"]) for n in res["nets"]]))
    res["config"] = cfg
    (HEAVY / "fit.json").write_text(json.dumps(res), encoding="utf-8")
    body = "Thresholds and network threshold are set on `faults_validation`; `faults_test` has not been simulated yet.\n\n## Deterministic thresholds\n\n" + summary(res["thresholds"]["validation"])
    n = res["nets"][res["chosen_net"]]
    body += f"\n\n## Network ({n['macs']} MAC, seed {n['seed']}, the best mean detection of three)\n\n" + summary(n["validation"])
    common.write("mt7_fit", "MT7 — residual detector, fit on validation", {"thresholds": res["thresholds"], "nets": [{k: v for k, v in m.items() if k not in ("weights", "mean", "scale")} for m in res["nets"]], "chosen_net": res["chosen_net"], "features": det.FEATURES, "config": cfg}, body, "python -m experiments.motor_twin.mt7_detector fit")


def load_net(n: dict) -> det.DetectorNet:
    return det.DetectorNet([(np.array(w), np.array(b)) for w, b in n["weights"]], np.array(n["mean"]), np.array(n["scale"]), n["threshold"])


def test():
    if (common.OUT / "mt7_f1.json").exists():
        sys.exit("`faults_test` was already used: it is measured once")
    fitted = json.loads((HEAVY / "fit.json").read_text(encoding="utf-8"))
    z, c, k, w = load("faults_test")
    base = det.Thresholds(np.array(fitted["thresholds"]["limits"]))
    net = load_net(fitted["nets"][fitted["chosen_net"]])
    evs = {"thresholds": det.evaluate(base.alarm(z), k, w), "network": det.evaluate(net.alarm(z, c), k, w)}
    body = "\n\n".join(f"## {name.capitalize()}: F1 {'**pass**' if ev['pass'] else '**not met**'}\n\n{summary(ev)}" for name, ev in evs.items())
    body += "\n\nOne run on `faults_test`: 2,000 episodes at a constant operating point, half of them healthy. The limits were frozen before it. The detector's output is an *AI SUGGESTION — REQUIRES VERIFICATION* and never trips the inverter. `demagnetization` and `mechanical_ripple` are **synthetic-only, uncalibrated amplitude**."
    common.write("mt7_f1", "MT7 — residual detector, criterion F1", evs, body, "python -m experiments.motor_twin.mt7_detector test")


if __name__ == "__main__":
    HEAVY.mkdir(parents=True, exist_ok=True)
    {"features": lambda: features(sys.argv[2]), "fit": fit, "test": test}[sys.argv[1]]()
