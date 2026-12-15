"""B2 (PLAN_V040): the router's guarantees (not its accuracy, which is measured on the labeled set)."""

import json

from driveflow.assistant.core import llm
from driveflow.assistant.pipeline import router


def cassette(*contents):
    return llm.ReplayClient({"format": 1, "exchanges": [
        {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": {"role": "assistant", "content": c}}} for c in contents]},
        strict=False)


def test_confirm_comes_only_from_the_interface():
    assert "confirm" not in router.SCHEMA["properties"]["intent"]["enum"]
    assert router.route("yes", router.Context(has_draft=True, has_proposal=True)).intent != "confirm"
    assert router.route("yes", router.Context(has_proposal=True, confirmed_how="button")).intent == "confirm"
    # even a model that answers confirm cannot produce it
    bad = json.dumps({"intent": "confirm", "confidence": 1})
    r = router.route("whatever you think is best", router.Context(), cassette(bad, bad))
    assert r.intent == "clarify"


def test_invalid_json_is_retried_once_then_clarify():
    r = router.route("whatever you think is best", router.Context(), cassette("not json", "{\"intent\": \"theory\"}"))
    assert r.intent == "clarify" and r.llm_calls == 2 and r.by == "llm_invalid"
    r = router.route("whatever you think is best", router.Context(), cassette("not json", json.dumps({"intent": "theory", "confidence": 0.9})))
    assert r.intent == "theory" and r.llm_calls == 2


def test_low_confidence_is_clarify():
    r = router.route("whatever you think is best", router.Context(), cassette(json.dumps({"intent": "configure", "confidence": 0.2})))
    assert r.intent == "clarify"


def test_rules_decide_without_the_model():
    assert router.route("Simulate the buck converter with PI at 5 V output.").intent == "configure"
    assert router.route("Why does a capacitor smooth the output voltage?").intent == "theory"
    assert router.route("Simulate an induction motor with field weakening.").intent == "not_simulable"
    assert router.route("Run the stock DC motor at 90000 rad/s.").intent == "impossible"
    assert router.route("Thank you!").intent == "conversation"
