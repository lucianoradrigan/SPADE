"""AI-N55 v8, change 3 (Luciano's D4 of 2026-12-14): fewer model calls. SPADE prefills the draft from the user's own words
(prefill.py), and the call that only writes the answer from sources already retrieved runs once without thinking and
without tools. Scripted model replies, no Ollama. The requests are written for these tests."""

from driveflow.assistant import catalog, objective, prefill, tools
from driveflow.assistant import numbers as nb
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, PRE_V8_FLOW, Agent
from driveflow.assistant.core.policy import SessionState

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


class Recording(llm.ReplayClient):
    def __init__(self, *replies):
        super().__init__({"format": 1, "exchanges": list(replies)}, strict=False)
        self.offered, self.think = [], []

    def chat(self, messages, tools, *, seed, think=None):
        self.offered.append([t["function"]["name"] for t in tools])
        self.think.append(think)
        return super().chat(messages, tools, seed=seed)


def agent(*replies, **guards):
    c = Recording(*replies)
    return Agent(c, ALL, guards={**DEFAULT_GUARDS, **guards}), c


def results(a):
    return [e["name"] for e in a.trace.events if e["kind"] in ("tool_result", "tool_error")]


def test_the_guards_are_on_in_the_config_and_off_in_the_library():
    for g in ("draft_prefill", "draft_no_think"):
        assert DEFAULT_GUARDS[g] and not GUARDS_OFF[g] and PRE_V8_FLOW[g] is False


def test_quantities_map_to_one_field_each():
    d = tools.describe_plant(SessionState(), "dc_perm_ex_v2")
    ops, left = prefill.ops_for("Run the stock DC motor with MPC at 1500 rpm for 0.25 s with a 0.3 N·m load.", d)
    assert ops[:2] == [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "MPC"}]
    sets = {o["field"]: (o["value"], o["unit"]) for o in ops if o["op"] == "set"}
    assert sets == {"omega_ref_rad_s": (1500.0, "rpm"), "duration_s": (0.25, "s"), "load_torque_nm": (0.3, "N·m")} and left == []


def test_a_word_of_a_lower_field_leaves_the_quantity_to_the_model():
    d = tools.describe_plant(SessionState(), "dc_perm_ex_v2")
    ops, left = prefill.ops_for("Simula el motor DC de serie con PI y un par de referencia de 0.4 N·m.", d)
    assert not any(o.get("field") in ("load_torque_nm", "torque_ref_nm") for o in ops) and left == ["0.4 N·m"]


def test_two_controllers_named_set_none():
    assert prefill.controller_named("compare PI and MPC", ["PI", "MPC"]) is None
    assert prefill.controller_named("with PI control", ["PI", "MPC"]) == "PI"


def test_ranges_and_ambiguous_numbers_are_left_to_the_model():
    d = tools.describe_plant(SessionState(), "dc_perm_ex_v2")
    text = "Simulate the stock DC motor with PI from 80 to 160 rad/s for 0.2 s."
    qs = nb.extract_quantities(text)
    ops, left = prefill.ops_for(text, d)
    assert [o["field"] for o in ops if o["op"] == "set"] == ["duration_s"] and len(left) == len(qs) - 1


def test_a_configuration_request_is_prefilled_and_the_model_only_proposes():
    a, c = agent(reply("", call("propose_experiments")), reply("ok"))
    a.user_turn("Simulate the stock DC motor with a PI controller at 120 rad/s for 0.2 s.")
    assert results(a)[:3] == ["set_mode", "describe_plant", "update_draft"] and "propose_experiments" in results(a)
    assert a.state.draft.plant == "dc_perm_ex_v2" and a.state.proposal is not None
    assert len(c.offered) <= 2  # one call proposes; the fixed sentence or one short reply ends the turn
    prefill_msg = [m for m in a.messages if m.get("role") == "assistant" and m.get("tool_calls")][0]
    assert [t["function"]["name"] for t in prefill_msg["tool_calls"]] == ["set_mode", "describe_plant", "update_draft"]


def test_nothing_is_prefilled_for_a_not_simulable_or_theory_or_vague_request():
    for text in ("Simulate a stepper motor with 200 steps per revolution.", "Why does a PI controller overshoot?", "Simulate a motor."):
        a, _ = agent(*[reply("Which plant?")] * 6)
        a.user_turn(text)
        assert "describe_plant" not in results(a)[:2], text


def test_nothing_is_launched_or_proposed_by_the_prefill():
    a, _ = agent(reply("Which load torque should I use?"))
    a.user_turn("Set up the stock DC motor with PI at 90 rad/s for 0.3 s.")
    assert a.state.confirmation is None and not a.state.jobs


def test_the_drafting_call_after_a_search_has_no_thinking_and_no_tools():
    a, c = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="Alert History")),
                 reply("The Alert History page is a filterable, exportable alert log."))
    a.guards["think_objective_only"] = False  # the policy before A3's last change (tested in test_plan_a3_iteration3.py)
    a.user_turn("What is on the Alert History page?")
    assert c.think[0] is None and c.offered[0]  # the call that chose the tools kept thinking and its tools
    assert c.think[1] is False and c.offered[1] == []


def test_a_usage_card_is_drafted_at_once_without_thinking():
    a, c = agent(reply("Use the Tuning Studio page to start a tuning run."))
    a.user_turn("How do I start a tuning run?")
    assert c.think == [False] and c.offered == [[]]


def test_think_objective_only_no_thinking_outside_objective_turns():
    """A3, the last time (Luciano 2026-12-18): a turn without an objective runs every call without thinking."""
    a, c = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="Alert History")),
                 reply("The Alert History page is a filterable, exportable alert log."))
    a.user_turn("What is on the Alert History page?")
    assert c.think and all(t is False for t in c.think)


def test_think_objective_only_thinks_on_every_call_of_an_objective_turn():
    a, c = agent(reply("", call("set_mode", mode="objective")), *[reply("Which plant and controller should I tune?")] * 4)
    a.user_turn("Tune the controller so the overshoot stays below 5 %")
    assert c.think and all(t is True for t in c.think)
