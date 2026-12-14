"""AI-N55 v8 request sets (ai_n55_v8_criteria.md): unique IDs across every set, at least 12 requests per new row, and every
new request among the reserved cases (A3 of 2026-12-14)."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
A = ROOT / "docs/audit/assistant"


def _v8():
    return json.loads((A / "f1_14_robustness_v8_requests.json").read_text(encoding="utf-8"))["conversations"]


def _blind():
    return json.loads((A / "v8_blind_review/requests.json").read_text(encoding="utf-8"))["requests"]


def test_ids_are_unique_across_the_v8_set_and_the_blind_set():
    ids = [c["id"] for c in _v8()] + [c["id"] for c in _blind()]
    assert not [i for i, n in Counter(ids).items() if n > 1]


def test_every_new_row_has_at_least_12_requests_half_in_each_language():
    new = [c for c in _v8() if c.get("set", "").startswith("v8 new")]
    for kind in ("spade_usage", "spade_explain"):
        rows = [c for c in new if c["kind"] == kind]
        assert len(rows) >= 12 and Counter(c["lang"] for c in rows) == {"en": len(rows) // 2, "es": len(rows) // 2}


def test_the_v7_set_is_repeated_with_only_its_platform_ids_renamed():
    """v7's platform_knowledge p01-p16 collided with the v3 impossible p01-p04 (the impossible row had no units in v7)."""
    v7 = json.loads((A / "f1_14_robustness_v7_requests.json").read_text(encoding="utf-8"))["conversations"]
    v8 = _v8()[:len(v7)]
    for a, b in zip(v7, v8):
        assert {**a, "id": b["id"]} == b
        assert b["id"] == (("pk" + a["id"][1:]) if a["kind"] == "platform_knowledge" else a["id"])
    assert [c["id"] for c in v8 if c["kind"] == "impossible"][:4] == ["p01", "p02", "p03", "p04"]


def test_the_blind_set_has_the_mix_of_a4():
    b = _blind()
    assert len(b) == 20 and Counter(c["kind"] for c in b) == {"theory": 7, "how_do_i": 7, "configuration": 6}
    assert Counter(c["lang"] for c in b) == {"en": 10, "es": 10}


def test_every_new_request_is_reserved():
    lines = (A / "f1_17_retrain_v3/eval_holdout_ids.txt").read_text(encoding="utf-8").splitlines()
    reserved = {tuple(x.split("\t", 2)) for x in lines if x and not x.startswith("#")}
    for c in [c for c in _v8() if c.get("set", "").startswith("v8 new")]:
        assert ("robustness_v8", c["id"], c["turns"][0]) in reserved, c["id"]
    for c in _blind():
        assert ("blind_v8", c["id"], c["turns"][0]) in reserved, c["id"]
