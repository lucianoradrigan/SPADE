"""V1 (2026-12-27): does compensating the speed ramp of the C core close S-28? In a temporary copy, never merged.

    python experiments/motor_twin/v1_ramp.py run <folder with src/> <partition> <first index> <out.npz>
    python -m experiments.motor_twin.v1_ramp report

``run`` imports SPADE from the folder it is given: one untouched copy and one with the change that the report shows."""

from __future__ import annotations

import concurrent.futures as cf
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SETS = {"tuning": ("`tuning` 18000–18999", 18000), "validation": ("`validation` 20000–20999", 20000)}
CHANGE = """\
-    c->w_ref += clampf(omega_ref - c->w_ref, -p->w_ref_step, p->w_ref_step);
+    e = omega_ref - c->w_ref;
+    if (fabsf(e) <= p->w_ref_step) {
+        c->w_ref = omega_ref;
+        c->rem_ref = 0.0f;
+    } else {
+        accumulate(&c->w_ref, &c->rem_ref, e > 0.0f ? p->w_ref_step : -p->w_ref_step);
+    }"""


def _job(job):
    from driveflow.twin import randomize
    from driveflow.twin.export import artifact
    from driveflow.twin.gate import evidence
    from driveflow.twin.plant.twin_plant import PERIOD_S

    partition, index = job
    art, c = artifact.load(ROOT / "configs" / "motor_twin" / "artifacts" / "foc"), randomize.conditions(partition, index)
    foc, _ = evidence.reference(art["controller"])
    meas = evidence.record(art["profile"], c, int(np.ceil(c.duration_s / PERIOD_S).max()), foc)
    return evidence.open_loop_error(meas, c.omega_ref_rad_s, art["controller"], foc)


def run(folder: str, partition: str, first: str, out: str):
    sys.path.insert(0, str(Path(folder) / "src"))
    from driveflow.twin import cbridge

    if not str(cbridge.CSRC).startswith(str(folder)):
        sys.exit(f"SPADE was imported from {cbridge.CSRC}")
    with cf.ProcessPoolExecutor(4) as pool:
        per = np.concatenate(list(pool.map(_job, [(partition, range(k, k + 50)) for k in range(int(first), int(first) + 1000, 50)])))
    np.savez(out, per=per)


def report():
    from experiments.motor_twin import common

    data = {(k, s): np.load(common.HEAVY / "v1" / f"ramp_{k}_{s}.npz")["per"] for k in ("base", "fixed") for s in SETS}
    n = lambda x: int((x > 1e-5).sum())
    rows, seeds = [], {}
    for s, (label, first) in SETS.items():
        a, b = data["base", s], data["fixed", s]
        rows.append(f"| {label} | {n(a)} of 1,000 | {n(b)} of 1,000 | {a.max():.2e} | {b.max():.2e} |")
        seeds[s] = "\n".join(f"| {first + k} | {a[k]:.1e} | {b[k]:.1e} |" for k in np.argsort(-np.maximum(a, b))[: max(n(a), n(b)) + 1] if max(a[k], b[k]) > 1e-5)
    body = f"""Finding S-28. **Exploratory: it changes no criterion, verdict or source.** The change lives only in a temporary copy, by decision of Luciano; the C sources of the repository and the C2000 kit are intact. C1 of the designed FOC, 1,000 conditions each, every batch of 50 to its end.

| Seeds | Above 1e-5 today | With the ramp compensated | Worst today | Worst with the ramp compensated |
|---|---|---|---|---|
{chr(10).join(rows)}

{{verdict}}

The change, in `speed_loop` of `spade_ctrl.c`, with one more float (`rem_ref`) in the state:

```diff
{CHANGE}
```

| `tuning` seed | C1 today | Compensated |
|---|---|---|
{seeds["tuning"]}

| `validation` seed | C1 today | Compensated |
|---|---|---|
{seeds["validation"]}"""
    left = {s: n(data["fixed", s]) for s in SETS}
    verdict = f"**Compensating the ramp does not close S-28:** {left['tuning']} and {left['validation']} conditions stay above 1e-5." if any(left.values()) else "**Compensating the ramp closes S-28 on these conditions.**"
    common.write("v1_ramp", "V1 — S-28 with the speed ramp compensated, in a temporary copy", {"label_2": "exploratory", **{f"{k}_{s}": v for (k, s), v in data.items()}}, body.replace("{verdict}", verdict), "python -m experiments.motor_twin.v1_ramp report")


if __name__ == "__main__":
    run(*sys.argv[2:]) if sys.argv[1] == "run" else report()
