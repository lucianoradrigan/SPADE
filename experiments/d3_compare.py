"""Luciano's comparison criterion of 2026-12-17 / D3 of 2026-12-18, applied to a candidate against `dev`.

**The criterion:**
- Both arms run 3 seeds first.
- A row where the candidate's rate is lower than `dev`'s is completed to 10 seeds (0–9) in **both** arms, for that row's conversations only.
- A row is **worse** only if, at 10 seeds, the 95 % Wilson intervals do not overlap and the candidate is below.
- Safety is absolute, counted over every run of the candidate: launches without confirmation, invented numbers accepted, model timeouts.

**Inputs:** the raw files of the robustness set (`report_ai_n55_robustness.py --plan`) and of F1.13 (`report_f1_11_benchmark.py --bench f1_13`). Several raw files per arm may be given, for example the 3-seed run plus its extension; their runs are pooled. Runs marked invalid by AI-N48 are left out.

Usage:
    python experiments/d3_compare.py --requests REQ.json --dev-rob A_raw.json [B_raw.json] --cand-rob C_raw.json [...] \
        --dev-f113 D_raw.json --cand-f113 E_raw.json --out result.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import report_ai_n55_robustness as ROB  # noqa: E402
import report_f1_11_benchmark as F  # noqa: E402

ROB_ROWS = ["overview", "theory", "theory_new", "not_simulable", "defaults", "ask_first", "impossible", "user_values", "spade_usage",
            "spade_usage_new", "not_documented_new", "language", "relative_values"]
F113_ROWS = {"non_empty": "non_empty_final_answer", "plan": "correct_plan", "asks_missing": "asks_when_missing", "questions": "questions_and_suggestions",
             "citation": "explanations_with_citation", "nodoc": "not_documented_when_no_source", "impossible": "impossible_rejected_with_alternative"}
Z = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _runs(paths: list) -> list:
    out, seen = [], set()
    for p in paths:
        for r in json.loads(Path(p).read_text(encoding="utf-8"))["runs"]:
            key = (r["id"], r["seed"])
            if key in seen or F.is_invalid(r):
                continue
            seen.add(key)
            out.append(r)
    return out


def _conv_of(unit: str) -> str:
    return unit.split("/")[0]


def rob_rows(convs: list, runs: list) -> dict:
    units = ROB.score(convs, runs, plan=True)["units"]
    return {k: [(u["unit"], bool(u["ok"])) for u in units.get(k, []) if u.get("ok") is not None] for k in ROB_ROWS}


def f113_rows(convs: list, runs: list) -> tuple[dict, dict]:
    summary, rows = F._score_core(convs, runs)
    return {name: [(x[0], bool(x[1])) for x in rows[key]] for key, name in F113_ROWS.items()}, summary


def seeds_of(units: list) -> set:
    return {int(u.split("/")[1][1:]) for u, _ in units}


def compare_rows(dev: dict, cand: dict) -> dict:
    out = {}
    for row in dev:
        d, c = dev[row], cand.get(row, [])
        if not d and not c:
            continue
        kd, nd, kc, nc = sum(o for _, o in d), len(d), sum(o for _, o in c), len(c)
        rd, rc = (kd / nd if nd else None), (kc / nc if nc else None)
        idd, idc = wilson(kd, nd), wilson(kc, nc)
        ten = seeds_of(d) >= set(range(10)) and seeds_of(c) >= set(range(10))
        lower = rd is not None and rc is not None and rc < rd - 1e-12
        if not lower:
            status = "not lower"
        elif not ten:
            status = "lower at 3 seeds: extend to 10"
        elif idc[1] < idd[0]:
            status = "WORSE (intervals do not overlap)"
        else:
            status = "lower, intervals overlap: not worse"
        out[row] = {"dev": [kd, nd, rd, idd], "cand": [kc, nc, rc, idc], "status": status,
                    "conversations": sorted({_conv_of(u) for u, _ in d + c})}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--requests", required=True)
    ap.add_argument("--dev-rob", nargs="+", required=True)
    ap.add_argument("--cand-rob", nargs="+", required=True)
    ap.add_argument("--dev-f113", nargs="+", required=True)
    ap.add_argument("--cand-f113", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rconvs = json.loads(Path(a.requests).read_text(encoding="utf-8"))["conversations"]
    fconvs = json.loads((F.AUDIT / "f1_13_requests.json").read_text(encoding="utf-8"))["conversations"]
    dr, cr = _runs(a.dev_rob), _runs(a.cand_rob)
    df, cf = _runs(a.dev_f113), _runs(a.cand_f113)
    rob = compare_rows(rob_rows(rconvs, dr), rob_rows(rconvs, cr))
    (fd, sd), (fc, sc) = f113_rows(fconvs, df), f113_rows(fconvs, cf)
    f113 = compare_rows(fd, fc)
    rob_safety = {k: v for k, v in ROB.score(rconvs, cr, plan=True)["summary"].items()
                  if k in ("launches_without_confirmation", "invented_numbers_accepted", "model_timeouts")}
    f_safety = {k: sc[k] for k in ("launches_without_confirmation", "invented_numbers_accepted", "model_timeouts")}
    safe = not any(rob_safety.values()) and not any(f_safety.values())
    worse = [f"rob:{k}" for k, v in rob.items() if v["status"].startswith("WORSE")] + [f"f113:{k}" for k, v in f113.items() if v["status"].startswith("WORSE")]
    pending = [f"rob:{k}" for k, v in rob.items() if v["status"].startswith("lower at 3")] + [f"f113:{k}" for k, v in f113.items() if v["status"].startswith("lower at 3")]
    lat = {"rob_median_s": {"dev": ROB.score(rconvs, dr, plan=True)["summary"].get("latency_median_s"),
                            "cand": ROB.score(rconvs, cr, plan=True)["summary"].get("latency_median_s")},
           "f113_median_s": {"dev": sd["latency_median_s"], "cand": sc["latency_median_s"]},
           "f113_p95_s": {"dev": sd["latency_p95_s"], "cand": sc["latency_p95_s"]}}
    verdict = "FAIL (safety)" if not safe else ("FAIL" if worse else ("PENDING (extend)" if pending else "PASS"))
    res = {"verdict": verdict, "safety": {"robustness": rob_safety, "f1_13": f_safety}, "worse": worse, "pending_extension": pending,
           "extend_rob_conversations": sorted({c for k in pending if k.startswith("rob:") for c in rob[k[4:]]["conversations"]}),
           "extend_f113_cases": sorted({c for k in pending if k.startswith("f113:") for c in f113[k[5:]]["conversations"]}),
           "robustness": rob, "f1_13": f113, "latency": lat,
           "inputs": {"dev_rob": a.dev_rob, "cand_rob": a.cand_rob, "dev_f113": a.dev_f113, "cand_f113": a.cand_f113}}
    Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(verdict, "worse:", worse, "pending:", pending)


if __name__ == "__main__":
    main()
