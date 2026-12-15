"""B2: router accuracy on the labeled set. Default: the DEV part only (iteration). The TEST part is read only by the
pre-registered measurement (--part test), once. Everything SPADE produces is simulated."""

from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from driveflow.assistant.pipeline import router  # noqa: E402

SET = ROOT / "tests/assistant/pipeline/labeled.yaml"
PLANT_WORDS = re.compile(r"\b(motor|dc|buck|reductor|pmsm|vsc|converter|convertidor|pmg132|drive|accionamiento|m[aá]quina|machine)\b", re.I)


def context_of(r: dict) -> router.Context:
    earlier = r.get("context", [])
    draft = any(PLANT_WORDS.search(e) for e in earlier)
    return router.Context(earlier=earlier, has_draft=draft)


def _items(part: str) -> list:
    """Pipeline second round (Luciano 2026-12-15): "dev" is all of labeled.yaml (B1's first test part became development);
    "test2" is the new test part (labeled_test2.yaml, reserved); "test" is B1's first test part, kept for the record."""
    import yaml

    rows = yaml.safe_load(SET.read_text(encoding="utf-8"))["items"]
    if part == "test2":
        return yaml.safe_load((SET.parent / "labeled_test2.yaml").read_text(encoding="utf-8"))["items"]
    if part == "dev":
        return rows
    return [r for r in rows if r["part"] == part]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="dev", choices=["dev", "test", "test2"])
    ap.add_argument("--llm", action="store_true", help="use the local model when no rule decides")
    ap.add_argument("--out")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    items = [r for r in _items(a.part)]
    client = None
    if a.llm:
        from driveflow.assistant.core import llm

        client = llm.OllamaClient()
    rows, conf = [], collections.Counter()
    for r in items:
        got = router.route(r["text"], context_of(r), client)
        ok = got.intent == r["intent"]
        conf[(r["intent"], got.intent)] += 1
        rows.append({"id": r["id"], "lang": r["lang"], "label": r["intent"], "got": got.intent, "by": got.by, "ok": ok,
                     "latency_s": round(got.latency_s, 3), "llm_calls": got.llm_calls, "raw": got.raw})
        if a.show and not ok:
            print(f"{r['id']} {r['intent']:>14} -> {got.intent:<14} {got.by:<10} {r['text'][:90]}")
    acc = sum(x["ok"] for x in rows) / len(rows)
    by_rule = [x for x in rows if x["by"] == "rule"]
    summary = {"part": a.part, "n": len(rows), "accuracy": round(acc, 4),
               "rule_decided": len(by_rule), "rule_accuracy": round(sum(x["ok"] for x in by_rule) / max(1, len(by_rule)), 4),
               "configure_to_confirm": conf[("configure", "confirm")] + conf[("change_value", "confirm")] + conf[("propose", "confirm")],
               "latency_median_s": round(statistics.median(x["latency_s"] for x in rows), 3),
               "latency_p95_s": round(sorted(x["latency_s"] for x in rows)[int(0.95 * (len(rows) - 1))], 3),
               "llm_invalid": sum(x["by"] == "llm_invalid" for x in rows)}
    print(json.dumps(summary))
    if a.out:
        Path(a.out).write_text(json.dumps({"summary": summary, "rows": rows,
                                           "confusion": {f"{k[0]}->{k[1]}": n for k, n in sorted(conf.items())}}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
