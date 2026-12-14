"""AI-N55 v8, change 1 (Luciano's D4 of 2026-12-14): "how do I …?" is a question about using SPADE, never general theory,
and gets a usage card built from SPADE's code (assistant/usage.py). Scripted model replies, no Ollama. The questions
here are written for these tests; none comes from an evaluation set."""

import ast

import pytest

from driveflow.assistant import catalog, objective, tools, usage
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, THEORY_LABEL, Agent, is_theory_question

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, **guards):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards={**DEFAULT_GUARDS, **guards})


@pytest.mark.parametrize("q", ["How do I start a tuning run?", "How can I upload an FMU?", "Where do I find the model registry?",
                               "Is there a way to roll back a promoted model?", "Can I filter the alert log by severity?",
                               "¿Cómo hago una sintonía del PI?", "¿Cómo descargo el kit de la C2000?", "¿Dónde está la guía de algoritmos?",
                               "¿Hay forma de exportar una corrida a CSV?", "¿Cómo puedo subir un FMU?", "Which page trains a classifier?"])
def test_usage_questions(q):
    assert usage.is_usage_question(q)


@pytest.mark.parametrize("q", ["How does a PI controller reject a load step?", "Why does the current loop need to be faster?",
                               "¿Qué es el anti-windup?", "¿Cómo funciona el control por orientación de campo?",
                               "How do I simulate the stock DC motor at 120 rad/s for 0.4 s?"])
def test_not_usage_questions(q):
    assert not usage.is_usage_question(q)


def test_the_guard_is_on_in_the_config_and_off_in_the_library():
    assert DEFAULT_GUARDS["usage_cards"] and not GUARDS_OFF["usage_cards"]


def test_a_card_is_built_from_the_page_code_and_the_catalog():
    c = usage.card("tuning_studio", "How do I start a tuning run?", "en")
    assert c["tool"] == "usage" and c["title"] == "How to: Tuning Studio" and c["url"] == "/tuning_studio"
    steps = [ln for ln in c["lines"] if ln[:2] in ("1.", "2.", "3.", "4.", "5.")]
    assert 3 <= len(steps) <= 5 and steps[0].startswith("1. Open the Tuning Studio page")
    src = (usage.VIEWS / "tuning_studio.py").read_text(encoding="utf-8")
    labels = {n.args[0].value for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant)
              and isinstance(n.args[0].value, str)}
    quoted = [x.split("»")[0] for ln in steps for x in ln.split("«")[1:]]
    assert quoted and all(q in labels for q in quoted)  # every control named in a step is a real label of the page
    assert c["lines"][0].startswith("what it is for: ") and catalog.load_catalog()["entries"]["tuning_studio"]["what"].startswith(c["lines"][0][16:30])


def test_spanish_card_names_the_page_in_both_languages():
    c = usage.card("alert_history", "¿Cómo filtro las alertas?", "es")
    assert c["title"] == "Cómo: Alert History (Historial de alertas)" and c["lines"][2].startswith("1. Abre la página Alert History")


def test_pages_are_matched_by_names_controls_and_bridged_spanish_words():
    assert usage.match_pages("How do I roll back a promoted model?")[0] == "model_registry"
    assert usage.match_pages("¿Dónde está la guía de algoritmos?")[0] == "algorithm_guide"


@pytest.mark.parametrize("q", ["How do I connect SPADE to a Modbus TCP gateway?", "How do I export a controller to VHDL for an FPGA?",
                               "¿Cómo conecto SPADE a un PLC por EtherCAT?"])
def test_no_card_for_something_spade_does_not_have(q):
    assert usage.match_pages(q) == []


def test_a_usage_question_is_never_theory_and_gets_the_card_and_one_sentence():
    q = "How do I start a tuning run?"
    assert is_theory_question(q, True)  # the v7 classifier alone would call it theory
    text = "Use the Tuning Studio page to start a tuning run. It has three methods and a budget slider. You can also save candidates."
    a = agent(reply(text))
    res = a.user_turn(q)
    assert res.text == "Use the Tuning Studio page to start a tuning run."
    assert not res.text.startswith(THEORY_LABEL["en"])
    assert [c["title"] for c in res.cards if c.get("tool") == "usage"] == ["How to: Tuning Studio"]
    notes = [m["content"] for m in a.messages if "runtime note" in m.get("content", "")]
    assert any("usage card" in n and "Tuning Studio" in n for n in notes) and not any("general theory question" in n for n in notes)


def test_without_a_matching_page_it_searches_instead_of_explaining_theory():
    nodoc = reply("SPADE does not document a Modbus connection.")
    a = agent(reply("", {"function": {"name": "search_docs", "arguments": {"query": "Modbus TCP gateway"}}}), nodoc, nodoc, nodoc, nodoc)
    res = a.user_turn("How do I connect SPADE to a Modbus TCP gateway?")
    assert not [c for c in res.cards if c.get("tool") == "usage"] and not res.text.startswith(THEORY_LABEL["en"])
    assert any("not a general theory question" in m.get("content", "") for m in a.messages)


def test_off_in_the_library_keeps_the_previous_behaviour():
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("ok")]}, strict=False), ALL, guards=GUARDS_OFF)
    assert not [c for c in a.user_turn("How do I start a tuning run?").cards if c.get("tool") == "usage"]


def test_the_bilingual_expansion_keeps_only_related_hits():
    # a question that only names an entry keeps its map hit; one about something else that merely names it does not
    from driveflow.assistant import catalog

    assert any(h["file"] == "docs/assistant/SPADE_MAP.md" for h in catalog.search_docs(None, "historial de experimentos")["hits"])
    hits = catalog.search_docs(None, "¿Qué desgaste de rodamientos calcula SPADE para el motor DC de serie?")["hits"]
    assert not any(h["file"] == "docs/assistant/SPADE_MAP.md" for h in hits)


def test_every_page_of_the_map_has_usage_steps():
    import json

    from driveflow.assistant import spade_map

    pages = [e for e in json.loads(spade_map.MAP_JSON.read_text(encoding="utf-8"))["entries"] if e["kind"] == "page"]
    assert len(pages) == 18 and all(e.get("steps") and e["steps"][0].startswith("Open the ") for e in pages)
