"""PLAN_V040 round, block A: the request sets of A1 and A3 (experiments/plan_v040_requests_src.py) have unique IDs, at
least 12 new requests per new row with both languages, repeat the v7 set unchanged, and every new request is reserved."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
A = ROOT / "docs/audit/assistant"


def load(name):
    return json.loads((A / "plan_v040" / name).read_text(encoding="utf-8"))["conversations"]


def test_ids_are_unique_in_each_set():
    for name in ("a1_requests.json", "a3_requests.json"):
        ids = Counter(c["id"] for c in load(name))
        assert not [i for i, n in ids.items() if n > 1], name


def test_new_rows_have_at_least_12_requests_in_both_languages():
    for name, tag in (("a1_requests.json", "A1 new"), ("a3_requests.json", "A3 new")):
        new = [c for c in load(name) if c.get("set", "").startswith(tag)]
        langs = Counter(c["lang"] for c in new)
        assert len(new) >= 12 and langs["en"] >= 6 and langs["es"] >= 6, (name, langs)


def test_the_v7_set_is_repeated_unchanged():
    v8 = json.loads((A / "f1_14_robustness_v8_requests.json").read_text(encoding="utf-8"))["conversations"]
    v7 = [c for c in v8 if not c.get("set", "").startswith("v8 new")]
    for name in ("a1_requests.json", "a3_requests.json"):
        assert [_unamended(c) for c in load(name) if not c.get("set", "").startswith(("A1 new", "A3 new"))] == v7


def _unamended(c):
    """criteria_amendment_bank_g.md (Luciano 2026-12-23): u07 / u10 of the A3 set carry only ``load_pct`` and ``amended``."""
    if c.get("amended", "").startswith("Luciano 2026-12-23") and c["id"] in ("u07", "u10"):
        return {k: v for k, v in c.items() if k not in ("load_pct", "amended")}
    return c


def test_only_u07_and_u10_carry_the_bank_g_amendment():
    assert sorted(c["id"] for c in load("a3_requests.json") if "load_pct" in c or "amended" in c) == ["u07", "u10"]
    assert not [c for c in load("a1_requests.json") if "load_pct" in c or "amended" in c]


def test_every_new_request_is_reserved():
    held = {tuple(x.split("\t", 2)) for x in (A / "f1_17_retrain_v3/eval_holdout_ids.txt").read_text(encoding="utf-8").splitlines()
            if x and not x.startswith("#")}
    for name, bank, tag in (("a1_requests.json", "plan_a1", "A1 new"), ("a3_requests.json", "plan_a3", "A3 new")):
        for c in load(name):
            if c.get("set", "").startswith(tag):
                assert (bank, c["id"], c["turns"][0]) in held


def test_the_realistic_conversations_of_2026_12_are_reserved():
    """Round 2026-12-18 T2.5: every user turn of the 20 conversations is in eval_holdout_ids.txt."""
    held = {tuple(x.split("\t", 2)) for x in (A / "f1_17_retrain_v3/eval_holdout_ids.txt").read_text(encoding="utf-8").splitlines()
            if x and not x.startswith("#")}
    convs = json.loads((A / "conversations_2026-12/requests.json").read_text(encoding="utf-8"))["conversations"]
    assert len(convs) == 20 and all(3 <= len(c["turns"]) <= 6 for c in convs)
    for c in convs:
        for i, t in enumerate(c["turns"]):
            assert ("conversations_2026_12", f"{c['id']}/t{i}", t) in held
