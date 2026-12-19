"""AI-N74 (2026-12-19, Luciano's test): "update_draft() got an unexpected keyword argument 'op'" reached the user and the
draft stayed empty. The model sent one operation as the arguments themselves; the TypeError went into the limits card.

These tests make the tool call as the model makes it, through the real tools and the agent loop (no fake tool)."""

from driveflow.assistant import catalog, guardrails, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS
ERR = "update_draft() got an unexpected keyword argument 'op'"


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards=DEFAULT_GUARDS)


def _shown(res) -> str:
    return res.text + " " + " ".join(" ".join(c.get("lines", [])) + c.get("title", "") for c in res.cards)


def test_one_operation_sent_as_the_arguments_is_applied():
    a = agent(reply("", call("set_mode", mode="configuration")),
              reply("", call("update_draft", op="set_plant", plant="dc_perm_ex_v2")),
              reply("Listo."))
    res = a.user_turn("simula el motor dc")
    assert a.state.draft.plant == "dc_perm_ex_v2"
    assert "unexpected keyword" not in _shown(res) and "bad arguments" not in _shown(res)


def test_one_operation_object_in_place_of_the_list_is_applied():
    a = agent(reply("", call("set_mode", mode="configuration")),
              reply("", call("update_draft", ops={"op": "set_plant", "plant": "dc_perm_ex_v2"})),
              reply("Listo."))
    a.user_turn("simula el motor dc")
    assert a.state.draft.plant == "dc_perm_ex_v2"


def test_the_list_form_still_works():
    a = agent(reply("", call("set_mode", mode="configuration")),
              reply("", call("update_draft", ops=[{"op": "set_plant", "plant": "dc_perm_ex_v2"}])),
              reply("Listo."))
    a.user_turn("simula el motor dc")
    assert a.state.draft.plant == "dc_perm_ex_v2"


def test_a_code_error_never_reaches_the_user_and_a_friendly_line_does():
    a = agent(reply("", call("set_mode", mode="configuration")),
              reply("", call("describe_plant", bogus=1)),
              reply("No pude: describe_plant() got an unexpected keyword argument 'bogus'. Lo intento otra vez."),
              reply("No pude: describe_plant() got an unexpected keyword argument 'bogus'. Lo intento otra vez."))
    res = a.user_turn("simula el motor dc")
    shown = _shown(res)
    assert "bogus" not in shown and "unexpected keyword" not in shown and "bad arguments" not in shown
    assert guardrails.FRIENDLY_ERROR["es"] in res.text


def test_wrong_update_draft_arguments_get_an_instruction_not_a_code_error():
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", bogus=1)), reply("Listo."))
    res = a.user_turn("simula el motor dc")
    errs = [e for e in a.trace.events if e["kind"] == "tool_error"]
    assert errs and "ops" in errs[0]["error"] and not errs[0].get("code_error")
    assert "bogus" not in _shown(res)


def test_the_limits_card_drops_code_errors_and_keeps_the_tools_reasons():
    ev = [{"result": {"error": ERR}}, {"result": {"error": f"bad arguments: {ERR}"}},
          {"result": {"error": "identical update_draft call already made in this turn; use its result above"}},
          {"result": {"not_simulable": {"reason": "faults are not set up from the chat", "closest_substitutes": []}}}]
    assert guardrails._evidence_limits(ev) == ["faults are not set up from the chat"]


def test_code_error_detector():
    for t in (ERR, "KeyError: 'x'", "Traceback (most recent call last)", "bad arguments: foo"):
        assert guardrails.is_code_error(t), t
    for t in ("faults are not set up from the chat", "Error en régimen permanente", "the field speed is out of range"):
        assert not guardrails.is_code_error(t), t
