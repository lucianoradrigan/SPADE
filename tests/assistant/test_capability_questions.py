"""AI-N71 (hotfix v0.4.1, H2): capability questions are answered from the catalog and the code, not by the not-simulable
guard; the guard keeps applying to requests to simulate what SPADE lacks. Scripted model replies, no Ollama. The
questions were written for these tests (H2 of the hotfix instructions); none comes from an evaluation set."""

import pytest

from driveflow.assistant import capability, catalog, objective, tools
from driveflow.assistant import guardrails as gr
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, **guards):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards={**DEFAULT_GUARDS, **guards})


def test_guard_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["capability_answers"] and not GUARDS_OFF["capability_answers"]


@pytest.mark.parametrize("q,k", [("¿qué fallas detecta SPADE?", "faults"), ("¿Qué fallas puede detectar SPADE?", "faults"),
                                 ("what can SPADE diagnose?", "faults"), ("can spade detect a bearing fault?", "faults"),
                                 ("¿qué controladores tiene?", "controllers"), ("which controllers does SPADE have?", "controllers"),
                                 ("¿qué plantas puedo simular?", "plants"), ("what plants can I simulate?", "plants"),
                                 ("what can SPADE do?", "general")])
def test_capability_questions_are_recognised(q, k):
    assert capability.kind(q) == k


@pytest.mark.parametrize("q", ["simula un motor de inducción", "¿puedo simular un convertidor boost?",
                               "simula una falla de rodamiento en el motor DC", "simulate the dc motor at 150 rad/s with a PI",
                               "¿cómo funciona un controlador PI?"])
def test_other_requests_are_not_capability_questions(q):
    assert capability.kind(q) is None


@pytest.mark.parametrize("q,lang", [("¿qué fallas detecta SPADE?", "es"), ("what can SPADE diagnose?", "en")])
def test_fault_question_is_answered_from_the_catalog_not_blocked(q, lang):
    a = agent()
    res = a.user_turn(q)
    assert res.model_calls == 0 and res.text == capability.TEXT["faults"][lang]
    assert not res.text.startswith(gr.NOT_SIMULABLE_TEXT[lang][:20])
    c = next(c for c in res.cards if c["title"] == "Faults SPADE diagnoses (simulated)")
    assert c["lines"][0].startswith("Classes: healthy, outer_race, inner_race, ball, cage")


def test_controllers_and_plants_cards_come_from_the_code():
    from driveflow.assistant.draft import ASSISTANT_PLANTS
    from driveflow.datagen.scenario import Scenario

    ctrl = capability.card("controllers")["lines"]
    assert len(ctrl) == len({c for c, _p in Scenario._VALID_PAIRS})
    plants = capability.card("plants")["lines"]
    assert [ln.split(" ")[0] for ln in plants[:-1]] == list(ASSISTANT_PLANTS)


def test_a_plants_question_that_names_a_missing_machine_says_so():
    res = agent().user_turn("¿qué motores puedo simular? ¿hay de inducción?")
    assert res.text.startswith(capability.TEXT["plants"]["es"]) and res.text.endswith(gr.NOT_SIMULABLE_LINE["es"].format(x="motores de inducción"))


@pytest.mark.parametrize("q,lang", [("simula un motor de inducción", "es"), ("simulate a boost converter", "en")])
def test_simulation_of_what_spade_lacks_is_still_blocked(q, lang):
    a = agent(*[reply("ok")] * 4)
    res = a.user_turn(q)
    assert res.text.startswith(gr.NOT_SIMULABLE_TEXT[lang].split(";")[0])


def test_simulating_a_fault_from_the_chat_is_still_blocked():
    a = agent(*[reply("ok")] * 4)
    res = a.user_turn("simula una falla de rodamiento en el motor DC")
    assert res.text.startswith(gr.NOT_SIMULABLE_TEXT["es"].split(";")[0])
