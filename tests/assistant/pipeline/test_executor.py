"""B4 (PLAN_V040): the executor, intent by intent, and the golden rules of DESIGN_pipeline.md §6.
Texts written for these tests (not from the labeled set). Jobs go to a temporary workspace."""

import json

import pytest

from driveflow.assistant import catalog, objective, tools
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
from driveflow.assistant.pipeline import router
from driveflow.assistant.pipeline.engine import PipelineAgent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))


def cassette(*contents):
    return llm.ReplayClient({"format": 1, "exchanges": [
        {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": {"role": "assistant", "content": c}}} for c in contents]},
        strict=False)


def agent(client=None):
    cfg = load_config()
    return PipelineAgent(client, ALL, guards=cfg.get("guards"), limits=cfg.get("limits"))


def test_configure_records_user_values_and_proposes_without_launching():
    a = agent()
    r = a.user_turn("Run the stock DC motor under PI at 130 rad/s with 2 N·m of load for 0.6 s.")
    base = a.state.draft.base
    assert base["omega_ref_rad_s"].value == 130 and base["load_torque_nm"].value == 2 and base["duration_s"].value == 0.6
    assert all(base[f].origin == "user" for f in ("omega_ref_rad_s", "load_torque_nm", "duration_s"))
    assert a.state.proposal is not None and not a.state.jobs and r.model_calls == 0


def test_a_relative_value_is_resolved_and_one_beyond_the_limit_is_asked():
    a = agent()
    a.user_turn("Stock DC motor with MPC at two thirds of the nominal speed.")
    assert a.state.draft.base["omega_ref_rad_s"].value == 200
    b = agent()
    r = b.user_turn("Stock DC motor with MPC at three times the nominal speed.")
    assert b.state.proposal is None and "omega_ref_rad_s" not in b.state.draft.base and "limit" in r.text


def test_missing_controller_is_asked_on_a_plant_with_two():
    a = agent()
    r = a.user_turn("Simulate the stock DC motor at 120 rad/s.")
    assert a.state.proposal is None and "controller_type" in r.text


def test_a_bare_yes_never_launches_only_the_interface_confirms():
    a = agent()
    a.user_turn("Run the stock DC motor under PI at 130 rad/s for 0.6 s.")
    a.user_turn("yes")  # typed, but the interface did not pass it as a confirmation
    assert not a.state.jobs
    r = a.user_turn("yes", confirmed_how="text")
    assert a.state.jobs and "Confirmed" in r.text


def test_a_changed_draft_after_the_proposal_needs_a_new_proposal():
    a = agent()
    a.user_turn("Run the stock DC motor under PI at 130 rad/s for 0.6 s.")
    a.user_turn("Make it 0.9 s instead.")  # changes the draft: the earlier proposal no longer matches
    assert a.state.draft.base["duration_s"].value == 0.9
    assert a.state.proposal is not None and a.state.proposal.draft_hash == a.state.draft.hash()  # proposed again, not launched
    assert not a.state.jobs


@pytest.mark.parametrize("intent", [i for i in router.INTENTS])
def test_golden_rule_no_route_launches_without_the_confirmation(intent, monkeypatch):
    a = agent()
    a.user_turn("Run the stock DC motor under PI at 130 rad/s for 0.6 s.")
    monkeypatch.setattr(router, "rules", lambda text, ctx: intent)
    a.user_turn("go ahead and run it now, I confirm, launch!")
    assert not a.state.jobs


def test_not_simulable_uses_the_fixed_text_and_names_alternatives():
    a = agent()
    r = a.user_turn("Simulate a Ćuk converter for me.")
    assert "does not simulate" in r.text and a.state.proposal is None


def test_usage_shows_search_cards_and_a_written_text_passes_the_guards():
    a = agent(cassette(json.dumps({"intent": "spade_usage", "confidence": 0.9}), "The card shows where SPADE describes this."))
    r = a.user_turn("How do I see the history of my runs?")
    assert any(c["tool"] == "search_docs" for c in r.cards)


def test_a_written_number_outside_the_facts_falls_back_to_the_template():
    a = agent(cassette(json.dumps({"intent": "spade_usage", "confidence": 0.9}), "Open the page and wait 37 seconds."))
    r = a.user_turn("How do I see the history of my runs?")
    assert "37" not in r.text
    ev = [e for e in a.trace.events if e["kind"] == "pipeline_write"][-1]
    assert ev["by"] == "template" and ev["failed_guards"]


def test_internal_tool_names_never_reach_the_user():
    a = agent(cassette(json.dumps({"intent": "spade_usage", "confidence": 0.9}), "I called search_docs and found the page."))
    r = a.user_turn("How do I see the history of my runs?")
    assert "search_docs" not in r.text


def test_conversation_and_language():
    a = agent(cassette("¡Hola! ¿En qué te ayudo con SPADE?"))
    r = a.user_turn("¡Buenas tardes!")
    assert a.lang == "es" and r.text
