"""The new test part of B1 (pipeline second round, 2026-12-15): structure and reservation."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
ITEMS = yaml.safe_load((ROOT / "tests/assistant/pipeline/labeled_test2.yaml").read_text(encoding="utf-8"))["items"]


def test_at_least_120_requests_half_per_language_all_test():
    assert len(ITEMS) >= 120 and {r["part"] for r in ITEMS} == {"test"}
    assert sum(r["lang"] == "en" for r in ITEMS) == sum(r["lang"] == "es" for r in ITEMS)
    assert len({r["id"] for r in ITEMS}) == len(ITEMS)


def test_every_text_is_reserved():
    lines = (ROOT / "docs/audit/assistant/f1_17_retrain_v3/eval_holdout_ids.txt").read_text(encoding="utf-8").splitlines()
    reserved = {l.split("\t", 2)[2] for l in lines if l.startswith("pipeline_b1_test2\t")}
    assert all(t in reserved for r in ITEMS for t in [r["text"], *r.get("context", [])])
