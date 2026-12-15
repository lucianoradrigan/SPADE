"""B8, second round: F1.13 latency over the turns the pipeline answers itself; the tuning turns handed to the agent
(a ``pipeline_handoff`` event) are reported apart (pipeline_vs_agent_criteria_v2.md, "Tuning turns").

    python experiments/pipeline_b8_latency.py <f1_13 raw json> [--out out.json]
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path


def pct(xs: list, q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("--out")
    a = ap.parse_args()
    raw = json.loads(Path(a.raw).read_text(encoding="utf-8"))
    runs = raw["runs"] if isinstance(raw, dict) else raw
    own, handoff, hand_calls = [], [], []
    for r in runs:
        if str((r.get("gpu_residency") or {}).get("status", "")).startswith("invalid"):
            continue
        for t in r["turns"]:
            if "latency_s" not in t:
                continue
            if "pipeline_handoff" in (t.get("pipeline") or {}):
                handoff.append(t["latency_s"])
                hand_calls.append(t.get("model_calls") or 0)
            else:
                own.append(t["latency_s"])
    out = {"pipeline_turns": len(own), "median_s": round(statistics.median(own), 2) if own else None, "p95_s": round(pct(own, 0.95), 2) if own else None,
           "median_ok": bool(own) and statistics.median(own) <= 8.0, "p95_ok": bool(own) and pct(own, 0.95) <= 20.0,
           "handoff_turns": len(handoff), "handoff_median_s": round(statistics.median(handoff), 2) if handoff else None,
           "handoff_p95_s": round(pct(handoff, 0.95), 2) if handoff else None,
           "handoff_calls_median": statistics.median(hand_calls) if hand_calls else None}
    print(json.dumps(out))
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
