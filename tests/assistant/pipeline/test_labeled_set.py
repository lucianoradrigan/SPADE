"""B1 (PLAN_V040): structure of the labeled set (never its test texts' answers)."""

from collections import Counter
from pathlib import Path

import yaml

SET = Path(__file__).with_name("labeled.yaml")
INTENTS = {"theory", "spade_usage", "overview", "configure", "propose", "change_value", "not_simulable", "impossible",
           "not_documented", "conversation", "clarify"}


def test_size_languages_and_split():
    items = yaml.safe_load(SET.read_text(encoding="utf-8"))["items"]
    assert len(items) >= 300
    langs = Counter(r["lang"] for r in items)
    assert langs["en"] == langs["es"]
    assert {r["intent"] for r in items} <= INTENTS and "confirm" not in {r["intent"] for r in items}
    test = sum(r["part"] == "test" for r in items) / len(items)
    assert 0.38 <= test <= 0.42
    assert len({r["id"] for r in items}) == len(items)


def test_every_value_names_a_field_and_its_form():
    for r in yaml.safe_load(SET.read_text(encoding="utf-8"))["items"]:
        for v in r.get("values", []):
            assert v["field"] and v["form"] in ("absolute", "relative") and v["text"]
