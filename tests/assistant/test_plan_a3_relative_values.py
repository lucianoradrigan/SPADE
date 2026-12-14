"""PLAN_V040 A3 (AI-N62): relative values resolved in Python. The texts are written for these tests or are the v5/v6
units that showed AI-N62 (u04, d17, d20, u01); none is from the A3 request set (r01-r14), which is reserved."""

from driveflow.assistant import prefill, relative, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, Agent
from driveflow.assistant.core.policy import SessionState
from driveflow.assistant.draft import PatchError

import pytest


def test_relative_phrases_and_their_kind():
    got = relative.find("At rated speed, with three quarters of the nominal torque.")
    assert [(r.kind, r.factor) for r in got] == [("speed", 1.0), ("torque", 0.75)]
    assert [(r.kind, r.factor) for r in relative.find("Simula el motor DC estándar con PI al doble de la velocidad nominal.")] == [("speed", 2.0)]
    assert [(r.kind, r.factor) for r in relative.find("una carga del 40 % del par nominal")] == [("torque", 0.4)]
    assert [(r.kind, r.factor) for r in relative.find("a 0,8 veces la velocidad nominal")] == [("speed", 0.8)]


def test_without_a_rating_word_nothing_is_relative():
    assert relative.find("Run it with 5 % noise for half a second at 100 rad/s.") == []


def _state(text):
    st = SessionState()
    st.ledger.add_user_message(1, text)
    tools.update_draft(st, [{"op": "set_plant", "plant": "dc_perm_ex_v2"}])
    return st


def test_the_draft_accepts_a_relative_value_with_the_users_phrase_as_origin():
    st = _state("Simulate the stock DC motor with PI at a quarter of the rated speed.")
    r = tools.update_draft(st, [{"op": "set", "field": "omega_ref_rad_s", "value": 75, "unit": "rad/s", "origin": "user"}])
    assert r["ok"], r
    v = st.draft.base["omega_ref_rad_s"]
    assert v.value == 75 and "a quarter" in v.source and "rated speed 300" in v.source


def test_a_value_the_user_did_not_give_is_still_refused():
    st = _state("Simulate the stock DC motor with PI at a quarter of the rated speed.")
    r = tools.update_draft(st, [{"op": "set", "field": "omega_ref_rad_s", "value": 150, "unit": "rad/s", "origin": "user"}])
    assert not r["ok"] and "did not write" in r["errors"][0]["error"]


def test_a_relative_value_above_the_motors_limit_is_refused_with_the_limit():
    st = _state("Simula el motor DC estándar con PI al doble de la velocidad nominal.")
    r = tools.update_draft(st, [{"op": "set", "field": "omega_ref_rad_s", "value": 600, "unit": "rad/s", "origin": "user"}])
    assert not r["ok"] and "limit 400" in r["errors"][0]["error"]


def test_the_prefill_sets_a_resolved_value_and_leaves_one_beyond_the_limit():
    d = tools.describe_plant(SessionState(), "dc_perm_ex_v2")
    ops, left = prefill.ops_for("Simulate the standard DC motor with PI at 100 rad/s and a load of 25 % of rated torque.", d)
    assert {"op": "set", "field": "load_torque_nm", "value": 4.0, "unit": "N*m", "origin": "user"} in ops
    ops, left = prefill.ops_for("Simula el motor DC estándar con PI al doble de la velocidad nominal.", d)
    assert not [o for o in ops if o.get("field") == "omega_ref_rad_s"] and "doble" in left


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def test_in_the_loop_the_prefill_records_the_relative_value_and_repeats_the_language_note():
    from driveflow.assistant import catalog, objective

    ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("Ready.")] * 6}, strict=False), ALL, guards=DEFAULT_GUARDS)
    a.user_turn("Simulate the stock DC motor with PI at half the rated speed.")
    assert a.state.draft.base["omega_ref_rad_s"].value == 150.0
    notes = [m["content"] for m in a.messages if m["role"] in ("system", "user") and "write every message" in m.get("content", "").lower()]
    assert len(notes) >= 2 and all("English" in n for n in notes)
