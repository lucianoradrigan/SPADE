"""AI-N63 (PLAN_V040 A2): the assistant's internal tool names never reach the user (guardrails.strip_internal_names,
guard internal_names: config on, library off). Scripted model replies, no Ollama. The texts are written for these tests."""

from driveflow.assistant import catalog, guardrails, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def test_every_tool_of_the_assistant_has_a_user_facing_name():
    names = {t.name for t in ALL}
    assert names <= set(guardrails.INTERNAL_NAMES)


def test_a_mention_is_replaced_by_what_the_tool_does_in_the_users_language():
    assert guardrails.strip_internal_names("The explain_spade result lists the PMSM page.", "en") == (
        "The SPADE's description result lists the PMSM page.", ["explain_spade"])
    text, found = guardrails.strip_internal_names("SPADE tiene `propose_tuning` y describe_tunable para esto.", "es")
    assert text == "SPADE tiene la propuesta de sintonía y la lista de controladores sintonizables para esto."
    assert found == ["propose_tuning", "describe_tunable"]


def test_a_call_or_a_sentence_about_calling_a_tool_is_removed():
    text, found = guardrails.strip_internal_names('Call explain_spade(topic="PI") first. PI is a classic controller.', "en")
    assert text == "PI is a classic controller." and found == ["explain_spade"]
    text, _ = guardrails.strip_internal_names("Voy a llamar a search_docs para buscarlo. El PI es un controlador clásico.", "es")
    assert text == "El PI es un controlador clásico."


def test_text_without_internal_names_is_unchanged():
    t = "The PMSM / FOC page compares MTPA with i_d = 0. Sources: app_pages/pmsm.py"
    assert guardrails.strip_internal_names(t, "en") == (t, [])


def test_the_guard_is_on_in_the_config_and_off_in_the_library():
    from driveflow.assistant.config import load_config

    assert DEFAULT_GUARDS["internal_names"] and not GUARDS_OFF["internal_names"] and load_config()["guards"]["internal_names"]


def test_in_the_loop_the_user_never_sees_an_internal_name():
    script = {"format": 1, "exchanges": [reply("SPADE tunes the DC motor's PI; describe_tunable lists what can be tuned.")]}
    a = Agent(llm.ReplayClient(script, strict=False), ALL, guards={**GUARDS_OFF, "internal_names": True})  # this guard alone
    res = a.user_turn("What can SPADE tune?")
    assert res.text == "SPADE tunes the DC motor's PI; the list of tunable controllers lists what can be tuned."
    ev = [e for e in a.trace.events if e["kind"] == "postprocess" and e.get("what") == "internal_names"]
    assert ev and ev[0]["removed"] == ["describe_tunable"]
    off = Agent(llm.ReplayClient(script, strict=False), ALL, guards=GUARDS_OFF)
    assert "describe_tunable" in off.user_turn("What can SPADE tune?").text  # the library default keeps the earlier behaviour
