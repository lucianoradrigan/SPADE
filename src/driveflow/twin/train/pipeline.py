"""Residual training from the command line: windows on ``tuning``, Adam on the differentiable twin, a
quick look at ``validation`` and a **candidate** artifact. It promotes nothing."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from driveflow.twin import randomize, sweep
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.export import artifact
from driveflow.twin.profile import REPO_ROOT

CONFIG = REPO_ROOT / "configs" / "motor_twin" / "training" / "residual_diff.yaml"


def train_residual(profile, params, out: Path, seed: int = 0, config=None, quick: bool = False) -> tuple[Path, dict]:
    from driveflow.twin.train import diff_policy as dp

    text = Path(config or CONFIG).read_text(encoding="utf-8")
    cfg = yaml.safe_load(text)
    if quick:
        cfg.update(conditions=[100, 116], updates=150, batch=64)
    cond = randomize.conditions("tuning", range(*cfg["conditions"]))
    parts = []
    for g in sweep.groups(cond.duration_s, 100):
        sub = cond.take(g)
        refs = sweep.run_group(profile, sub, lambda n: FocController(design(profile), n), record_refs=True)["refs"]
        parts.append(dp.record_windows(profile, sub, params, refs, cfg["windows"]["steps"], cfg["windows"]["per_condition"], seed))
    r = dp.train(profile, params, dp.concat(parts), cfg, cfg["architectures"][0], seed)
    if r["diverged"]:
        raise RuntimeError("the training diverged")
    net = dp.policy(r["weights"], profile)
    val = randomize.conditions("validation", range(16 if quick else 200))
    refs = sweep.run_group(profile, val, lambda n: FocController(design(profile), n), record_refs=True)["refs"]
    rms = [sweep.run_group(profile, val, lambda n: FocController(params, n, p), i_ref=refs)["tracking_rms_a"] for p in (None, net)]
    info = {"improvement_over_the_foc_pct": float(100 * np.median(1 - rms[1] / rms[0])), "validation_conditions": val.n_env, "macs": net.macs, "seconds": round(r["seconds"], 1), "quick_example": quick}
    folder = artifact.create(out, profile, params, net, metrics={"validation": info}, training={"method": cfg["method"], "seed": seed, "updates": r["updates"], "config_sha256": artifact.sha256(text.encode())}, name="residual")
    return folder, info
