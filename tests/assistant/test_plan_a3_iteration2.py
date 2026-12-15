"""PLAN_V040 A3, iteration 2 (Luciano 2026-12-15): an unresolved relative value blocks the proposal, and a proposal refused
for the user's values allows one more model call. Texts written for these tests (none from the reserved request sets)."""

from driveflow.assistant import guardrails as gr
from driveflow.assistant import tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, Agent
from driveflow.assistant.core.policy import SessionState


def _state(text):
    st = SessionState()
    st.ledger.add_user_message(1, text)
    tools.update_draft(st, [{"op": "set_plant", "plant": "dc_perm_ex_v2"}])
    return st


def test_a_relative_value_beyond_the_limit_is_unaccounted():
    text = "Run the stock DC motor with PI at three times the rated speed."
    st = _state(text)
    missing = gr.unaccounted_values(text, st.draft)
    assert len(missing) == 1 and "three times" in missing[0]


def test_a_resolved_relative_value_is_accounted_and_its_number_is_not_counted_twice():
    text = "Run the stock DC motor with PI at 50 % of the rated speed."
    st = _state(text)
    r = tools.update_draft(st, [{"op": "set", "field": "omega_ref_rad_s", "value": 150, "unit": "rad/s", "origin": "user"}])
    assert r["ok"], r
    assert gr.unaccounted_values(text, st.draft) == []


def test_the_proposal_is_refused_while_a_relative_phrase_is_unresolved():
    text = "Run the stock DC motor with PI at three times the rated speed."
    st = _state(text)
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": []}, strict=False), tools.CONFIG_TOOLS, guards=DEFAULT_GUARDS)
    st.mode = "configuration"
    a.state = st
    a._turn_user_text = text
    out, refused = a._execute(llm.ToolCall(name="propose_experiments", arguments={}, id="t1"))
    assert refused and "three times" in out["error"]


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def test_one_more_model_call_after_a_proposal_refused_for_the_users_numbers():
    from driveflow.assistant import catalog, objective

    ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS
    script = [reply("", call("propose_experiments")), reply("Which field is 9 kg?"), reply("What should 9 kg set?")] + [reply("ok")] * 3
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": script}, strict=False), ALL, guards=DEFAULT_GUARDS)
    res = a.user_turn("Simulate the stock DC motor with PI at 120 rad/s and 9 kg.")
    notes = [e for e in a.trace.events if e["kind"] == "note" and e.get("key") == "unaccounted_retry"]
    assert len(notes) == 1 and res.model_calls == 3
    assert a.state.proposal is None


def test_an_unresolved_relative_alone_is_asked_not_retried():
    from driveflow.assistant import catalog, objective

    ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS
    script = [reply("", call("propose_experiments")), reply("That is above the motor's limit of 400 rad/s.")] + [reply("ok")] * 3
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": script}, strict=False), ALL, guards=DEFAULT_GUARDS)
    res = a.user_turn("Simulate the stock DC motor with PI at three times the rated speed.")
    assert not [e for e in a.trace.events if e["kind"] == "note" and e.get("key") == "unaccounted_retry"]
    assert a.state.proposal is None and "three times" in res.text
