"""AI-N56 (2026-12-07): the assistant answered in Spanish to requests in English (F1.13 base m03; robustness s02, s04),
and SPADE's own detector read short Spanish follow-ups and the Run button as English. Now one language per
conversation, told to the model every turn. Scripted model replies, no Ollama."""

from driveflow.assistant import answer, catalog, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, FIXED_TEXT, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def reply(content=""):
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": {"role": "assistant", "content": content}, "prompt_eval_count": 3, "eval_count": 2}}


def test_turn_language_reads_the_cases_that_failed():
    assert answer.turn_language("Usa dc_perm_ex_v2 y esas tres velocidades.", "es") == "es"
    assert answer.turn_language("Usa dc_perm_ex_v2, esas tres cargas a 95 rad/s.", None) == "es"
    assert answer.turn_language("Run the buck converter with PI.", None) == "en"
    assert answer.turn_language("Simulate the stock DC motor with MPC.", None) == "en"
    assert answer.turn_language("The rated torque is 20 N*m and the rated speed 220 rad/s.", "en") == "en"
    assert answer.turn_language("RUN", "es") == "es" and answer.turn_language("dc_perm_ex_v2", "en") == "en"  # no signal: keep


def test_every_turn_tells_the_model_the_conversations_language():
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("Hello."), reply("Sure.")]}, strict=False), ALL, guards=DEFAULT_GUARDS)
    a.user_turn("Run the buck converter with PI.")
    a.user_turn("ok")
    notes = [m["content"] for m in a.messages if m["role"] == "system" and "The user writes in" in m["content"]]
    # one note per turn; PLAN_V040 A3 repeats it after the prefill's tool results, so a configuration turn may have two
    assert len(notes) >= 2 and all("English" in n for n in notes)


def test_the_run_button_keeps_spanish():
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("Hola.")]}, strict=False), ALL, guards=DEFAULT_GUARDS)
    a.user_turn("Simula el motor DC estándar con PI.")
    a.lang_before_run = a.lang
    assert a.lang == "es"
    # a confirmation from the interface never changes the language
    import driveflow.assistant.answer as ans
    assert ans.turn_language("/run", a.lang) == "es"


def test_off_the_language_follows_each_message_as_before():
    g = {**DEFAULT_GUARDS, "language_note": False}
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("Hola.")]}, strict=False), ALL, guards=g)
    a.user_turn("Run the buck converter with PI.")
    assert not [m for m in a.messages if "The user writes in" in str(m.get("content"))]
    assert FIXED_TEXT["launch"]["en"]  # unchanged texts
