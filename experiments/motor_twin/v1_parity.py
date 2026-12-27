"""V1 (2026-12-27): C1 and C2 on the 1,000 conditions of ``parity_b`` (criteria.md, section 5.8).

    python -m experiments.motor_twin.v1_parity artifacts   # `foc`, `foc_tuned` and `residual`
    python -m experiments.motor_twin.v1_parity defects     # one number of the C core 1 % higher
    python -m experiments.motor_twin.v1_parity duration    # C1 of `foc` with the duration used before
    python -m experiments.motor_twin.v1_parity evidence    # the same numbers as evidence of each artifact, for the gate
    python -m experiments.motor_twin.v1_parity report"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf
import json
import sys
import time

import numpy as np

from driveflow.twin import randomize
from driveflow.twin.export import artifact
from driveflow.twin.gate import evidence
from driveflow.twin.library import SHIPPED
from experiments.motor_twin import common

HEAVY = common.HEAVY / "v1"
NAMES = ("foc", "foc_tuned", "residual")
DEFECTS = {"kp_q": "kp_q", "ki_q": "ki_q_ts", "kp_w": "kp_w"}
WORKERS = 4


def _save(name: str, data: dict):
    HEAVY.mkdir(parents=True, exist_ok=True)
    (HEAVY / f"{name}.json").write_text(json.dumps({"core_sha256": artifact.core_sha256(), **data}) + "\n", encoding="utf-8")


def artifacts():
    for name in NAMES:
        t0, art = time.time(), artifact.load(SHIPPED / name)
        _save(name, {"artifact": art["manifest"]["id"], **evidence.parity(art["profile"], art["controller"], workers=WORKERS)})
        print(name, f"{time.time() - t0:.0f} s", flush=True)


def defects():
    art = artifact.load(SHIPPED / "foc")
    for label, key in DEFECTS.items():
        t0, core = time.time(), art["controller"] | {key: 1.01 * art["controller"][key]}
        _save(f"defect_{label}", {"artifact": art["manifest"]["id"], "defect": f"{key} x 1.01", **evidence.parity(art["profile"], art["controller"], core_values=core, quantized=False, workers=WORKERS)})
        print(label, f"{time.time() - t0:.0f} s", flush=True)


def _to_the_end(index):
    art = artifact.load(SHIPPED / "foc")
    c, (foc, _) = randomize.conditions(evidence.C_PARTITION, index), evidence.reference(art["controller"])
    return evidence.open_loop_error(evidence.record(art["profile"], c, int(evidence.last_periods(c).max()), foc), c.omega_ref_rad_s, art["controller"], foc)


def duration():
    with cf.ProcessPoolExecutor(WORKERS) as pool:
        per = np.concatenate(list(pool.map(_to_the_end, [range(k, k + 50) for k in range(0, 1000, 50)])))
    _save("duration", {"per_condition": per.tolist()})


def _load(name: str) -> dict:
    d = json.loads((HEAVY / f"{name}.json").read_text(encoding="utf-8"))
    if d["core_sha256"] != artifact.core_sha256():
        sys.exit(f"{name}: the C sources changed, measure again")
    return d


def _row(label: str, d: dict) -> str:
    j, q = evidence.judge(d), d.get("C2_quantized")
    v = common.verdict
    return f"| {label} | {j['C1'][1]} of 1,000 | {j['C1'][2]:.1e} | {v(j['C1'][0])} | {j['C2'][1]} of 1,000 | {j['C2'][2]:.3f} % | {j['C2'][3]:.4f} % | {v(j['C2'][0])} | " + (f"{q['i_q_rmse_pct_of_i_max']:.3f} %; {q['omega_rmse_pct_of_nominal']:.4f} %" if q else "—") + " |"


def write_evidence():
    """What ``gate --measure`` would write: the same function on the same conditions, without measuring twice."""
    for n in NAMES:
        art, d = artifact.load(SHIPPED / n), _load(n)
        if d.pop("artifact") != art["manifest"]["id"]:
            sys.exit(f"{n}: another artifact")
        d.pop("core_sha256")
        print(evidence.write(art, "parity", {**d, "static": evidence.static_review()}, "python -m experiments.motor_twin.v1_parity artifacts, then evidence"))


HEAD = "| | C1 ≤ 1e-5 | C1, worst | C1 | i_q ≤ 0.1 % | i_q, worst | ω, worst | C2 | C2 with 16,384 counts, no limit |\n|---|---|---|---|---|---|---|---|---|"


def report():
    art, bad = {n: _load(n) for n in NAMES}, {k: _load(f"defect_{k}") for k in DEFECTS}
    for n in NAMES:
        if art[n]["artifact"] != artifact.load(SHIPPED / n)["manifest"]["id"]:
            sys.exit(f"{n}: another artifact")
    judged, defects = {n: evidence.judge(d) for n, d in art.items()}, {k: evidence.judge(d) for k, d in bad.items()}
    seen = {k: not (j["C1"][0] and j["C2"][0]) for k, j in defects.items()}
    foc_ok = judged["foc"]["C1"][0] and judged["foc"]["C2"][0]
    old = np.array(_load("duration")["per_condition"])
    out = sorted(range(1000), key=lambda k: -art["foc"]["C1"]["per_condition"][k])[: 1000 - judged["foc"]["C1"][1]]
    iq = art["foc"]["C2"]["per_condition"]["i_q"]
    body = f"""Criterion: [`criteria.md`](criteria.md), section 5.8, committed before measuring. **The rule was fixed after seeing `validation` and an exploration with the `tuning` seeds 18000–18999 (Luciano, 2026-12-27).** The 1,000 conditions of `parity_b`, seeds 62000–62999, were new.

**Designed FOC: {'C1 and C2 are met' if foc_ok else 'NOT met'}. {'The rule finds the three defects of 1 %, so the gate adopts it.' if all(seen.values()) else 'The rule misses a defect of 1 % (' + ', '.join(k for k, s in seen.items() if not s) + '): the gate keeps its previous rule.'}**

Limits: C1 ≤ 1e-5 in 98 % of the conditions and ≤ 2.3e-4 in all; C2 i_q ≤ 0.1 % in 98 % and ≤ 0.5 % in all, ω ≤ 0.1 % in all.

{HEAD}
{chr(10).join(_row(f"`{n}`", art[n]) for n in NAMES)}

## Does the rule still find a defect?

Designed FOC, the same conditions, one number of the C core 1 % higher.

{HEAD}
{chr(10).join(_row(f"`{k}` × 1.01", bad[k]) for k in DEFECTS)}

- Found by: {'; '.join(f"`{k}`: " + (' and '.join(c for c in ('C1', 'C2') if not j[c][0]) or '**neither**') for k, j in defects.items())}.
- **C2 alone would let `kp_q` and `ki_q` through.** C1 is the criterion that finds small errors of the arithmetic.

## The conditions of `foc` above 1e-5 (S-28)

| Seed | C1 | C2 of that condition, i_q |
|---|---|---|
{chr(10).join(f"| {62000 + k} | {art['foc']['C1']['per_condition'][k]:.1e} | {iq[k]:.3f} % |" for k in out)}

- With the duration used before (to the end of a batch of 50), C1 of `foc`: {int((old <= 1e-5).sum())} of 1,000 inside 1e-5, worst {old.max():.1e}.
- S-28 stays open. The rule accepts its size; it does not correct it."""
    common.write("v1_parity", "V1 — C1 and C2 on 1,000 conditions", {"seeds": [62000, 62999], "limits": {"share": evidence.C_SHARE, "C1": evidence.C1_LIMITS, "C2_i_q_pct": evidence.C2_IQ_LIMITS_PCT, "C2_omega_pct": evidence.C2_OMEGA_LIMIT_PCT}, "foc_met": foc_ok, "defects_found": seen,
                 "artifacts": {n: {"judged": judged[n], "C2_quantized": art[n]["C2_quantized"]} for n in NAMES}, "defects": defects, "foc_c1": art["foc"]["C1"]["per_condition"], "foc_c2_i_q": iq, "c1_previous_duration": old}, body, "python -m experiments.motor_twin.v1_parity report")


if __name__ == "__main__":
    {"artifacts": artifacts, "defects": defects, "duration": duration, "evidence": write_evidence, "report": report}[sys.argv[1]]()
