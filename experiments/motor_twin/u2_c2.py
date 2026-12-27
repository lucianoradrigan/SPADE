"""U2 (2026-12-27): criterion C2 with an encoder that is not quantized (criteria.md, section 5.5).

    python -m experiments.motor_twin.u2_c2 confirm   # 100 `validation` conditions no parity had used, and the sensitivity
    python -m experiments.motor_twin.u2_c2 report    # after `gate --measure` or `measure_parity` of the three artifacts"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import sys

import numpy as np

from driveflow.twin import randomize
from driveflow.twin.export import artifact
from driveflow.twin.gate import evidence
from driveflow.twin.library import SHIPPED
from driveflow.twin.plant.sensors import SensorConfig
from driveflow.twin.plant.twin_plant import PERIOD_S
from experiments.motor_twin import common

NAMES = ("foc", "foc_tuned", "residual")
FRESH, STANDARD = range(20, 120), range(evidence.C_CONDITIONS)
WRONG = {"none": {}, "kp_q 1 % higher": {"kp_q": 1.01}, "ki_q 1 % higher": {"ki_q_ts": 1.01}, "kp_w 1 % higher": {"kp_w": 1.01}}
HEAVY = common.HEAVY / "u2"


def _job(job):
    """One comparison. ``wrong`` multiplies one number of the C core only."""
    name, index, counts, wrong = job
    art = artifact.load(SHIPPED / name)
    c, values = randomize.conditions("validation", index), art["controller"]
    core = values | {k: values[k] * f for k, f in WRONG[wrong].items()}
    return {"artifact": name, "seeds": [20000 + index[0], 20000 + index[-1]], "core_defect": wrong, **evidence.loop_difference(art["profile"], values, c, int(np.ceil(c.duration_s / PERIOD_S).max()), counts, core)}


def confirm():
    quantized = SensorConfig().encoder_counts
    jobs = [("foc", FRESH, None, "none"), ("foc", FRESH, quantized, "none")] + [("foc", STANDARD, q, w) for w in list(WRONG)[1:] for q in (None, quantized)]
    with cf.ProcessPoolExecutor(2) as pool:
        rows = list(pool.map(_job, jobs))
    HEAVY.mkdir(parents=True, exist_ok=True)
    (HEAVY / "confirm.json").write_text(json.dumps({"artifact": artifact.load(SHIPPED / "foc")["manifest"]["id"], "core_sha256": artifact.core_sha256(), "rows": rows}, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rows, indent=1))


def report():
    data = json.loads((HEAVY / "confirm.json").read_text(encoding="utf-8"))
    foc = artifact.load(SHIPPED / "foc")
    if data["artifact"] != foc["manifest"]["id"] or data["core_sha256"] != artifact.core_sha256():
        sys.exit("run `confirm` again: the artifact or the C sources changed")
    (new, old), wrong = data["rows"][:2], data["rows"][2:]
    par = {}
    for n in NAMES:
        par[n], why = evidence.read(artifact.load(SHIPPED / n), "parity")
        if par[n] is None:
            sys.exit(f"{n}: {why}")
    ok = lambda r: r["i_q_rmse_pct_of_i_max"] <= evidence.C2_LIMITS_PCT[0] and r["omega_rmse_pct_of_nominal"] <= evidence.C2_LIMITS_PCT[1]
    pair = lambda r: f"{r['i_q_rmse_pct_of_i_max']:.3f} %; {r['omega_rmse_pct_of_nominal']:.4f} %"
    row = lambda name, seeds, a, b: f"| `{name}` | {seeds} | {pair(a)} | {common.verdict(ok(a))} | {pair(b)} |"
    met = ok(par["foc"]["C2"]) and ok(new)
    q = lambda w, counts: next(r for r in wrong if r["core_defect"] == w and (r["encoder"] == evidence.C2_ENCODER) == counts)
    body = f"""Criterion: [`criteria.md`](criteria.md), section 5.5, committed before measuring. **The rule was changed after seeing T3 and an exploration with the `tuning` seeds 17000–17019 (i_q 0.40 % with the quantization, 0.02 % without it); Luciano authorized it on 2026-12-27.** T3 keeps its verdict, judged with the previous C2.

**Outcome for the designed FOC: {'C2 is met on both sets.' if met else 'C2 is NOT met.'}** Limits: 0.1 % of I_max for i_q and 0.1 % of nominal for ω, in the worst condition.

| Artifact | `validation` seeds | **C2**: i_q; ω, encoder not quantized | Result | With 16,384 counts, no limit |
|---|---|---|---|---|
{chr(10).join(row(n, "20000–20019, the gate's", par[n]["C2"], par[n]["C2_quantized"]) for n in NAMES)}
{row("foc", "20020–20119, confirmation", new, old)}

C1 did not change: {', '.join(f"`{n}` {par[n]['C1']['value']:.1e}" for n in NAMES)} (limit 1e-5).

## Does the criterion still see a defect?

Designed FOC, seeds 20000–20019, with one number of the C core changed. Reported, no limit.

| Defect in the C core | C2: i_q; ω | With 16,384 counts |
|---|---|---|
| none | {pair(par["foc"]["C2"])} | {pair(par["foc"]["C2_quantized"])} |
{chr(10).join(f"| {w} | {pair(q(w, True))} | {pair(q(w, False))} |" for w in list(WRONG)[1:])}

- With the quantized encoder a small defect is hidden by the difference that is already there without any defect.
- C1 remains the criterion that finds small errors of the arithmetic: it compares both controllers over the same inputs."""
    common.write("u2_c2", "U2 — C2 without the quantization of the encoder", {"met": met, "limits_pct": evidence.C2_LIMITS_PCT, "gate": {n: {"C1": par[n]["C1"]["value"], "C2": par[n]["C2"], "C2_quantized": par[n]["C2_quantized"]} for n in NAMES}, "confirmation": new, "confirmation_quantized": old, "sensitivity": wrong}, body, "python -m experiments.motor_twin.u2_c2 report")


if __name__ == "__main__":
    {"confirm": confirm, "report": report}[sys.argv[1]]()
