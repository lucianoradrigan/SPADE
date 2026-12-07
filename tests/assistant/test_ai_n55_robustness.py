"""AI-N55 (2026-12-07): "how does SPADE work / what can I simulate" had no catalog entry (the cards showed audit
tables, a planning document quoting the system prompt and the model's own instruction note); general theory was
refused; a not-simulable request got made-up questions. Scripted model replies, no Ollama."""

from driveflow.assistant import catalog, glossary, objective, tools
from driveflow.assistant.cards import card_from_tool as build_cards
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, THEORY_LABEL, Agent
from driveflow.assistant.guardrails import NOT_SIMULABLE_TEXT

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, **guards):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards={**DEFAULT_GUARDS, **guards})


def test_the_new_guards_are_on_in_the_config_and_off_in_the_library():
    assert DEFAULT_GUARDS["theory_answers"] and DEFAULT_GUARDS["not_simulable_text"]
    assert not GUARDS_OFF["theory_answers"] and not GUARDS_OFF["not_simulable_text"]


def test_spade_overview_lists_what_can_be_simulated_from_the_code():
    r = catalog.explain_spade(None, "SPADE platform")
    e = r["entries"][0]
    assert r["documented"] and e["id"] == "spade"
    assert {x.split(" ")[0] for x in e["simulations"]} == {"dc_perm_ex_v2", "dc_pmg132_v2", "pmsm_v1", "vsc_dpc_v1", "buck_v1"}
    card = build_cards("explain_spade", {"topic": "SPADE"}, r)[0]
    assert any(ln.startswith("can simulate: pmsm_v1") and "FOC_MTPA" in ln for ln in card["lines"])


def test_the_overview_never_hides_a_more_specific_entry_nor_triggers_the_glossary():
    assert [e["id"] for e in catalog.explain_spade(None, "SPADE Tuning Studio")["entries"]] == ["tuning_studio"]
    assert glossary.lookup("Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s.") == []


def test_planning_documents_are_not_searched_and_the_model_note_is_not_shown():
    assert catalog.EXCLUDED_DOCS.match("docs/planning/PLAN_AGENTE_ASISTENTE_2026-11-02.md")
    card = build_cards("explain_spade", {"topic": "flux observer"}, catalog.explain_spade(None, "flux observer"))[0]
    assert card["lines"] == ["SPADE's catalog has no entry for this topic."]


def test_general_theory_labelled_as_such_is_kept_whole():
    text = ("Esto es contexto general, no documentación de SPADE. El FOC transforma las corrientes a ejes dq. "
            "Así el par depende de iq y el flujo de id, y se controlan por separado.")
    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="field-oriented control")), reply(text))
    shown = a.user_turn("¿Qué es el control por orientación de campo (field-oriented control)?").text
    assert "El FOC transforma las corrientes a ejes dq. Así el par depende de iq y el flujo de id, y se controlan por separado." in shown
    assert shown.startswith(("Esto es contexto general", THEORY_LABEL["es"]))
    b = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="field-oriented control")), reply(text), reply(text), theory_answers=False)
    assert "El FOC transforma" not in b.user_turn("¿Qué es el control por orientación de campo (field-oriented control)?").text


def test_a_question_that_names_spade_keeps_the_card_answer():
    text = "This is general background, not SPADE's documentation. SPADE can do everything."
    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="SPADE")), reply(text))
    assert a.user_turn("What can SPADE simulate?").text != text


def test_a_not_simulable_request_names_the_substitutes():
    a = agent(reply("", call("set_mode", mode="configuration"), call("recommend_plant", description="motor de inducción")),
              reply("Necesito la velocidad nominal, el torque nominal y el voltaje. ¿Me los das?"),
              reply("Necesito la velocidad nominal. ¿Me la das?"))
    res = a.user_turn("Simula el motor de inducción con FOC")
    assert res.text.startswith(NOT_SIMULABLE_TEXT["es"].split("{")[0]) and "pmsm_v1" in res.text and "nominal" not in res.text
    assert any(c["tool"] == "limits" and any("induction motors are not simulated" in ln for ln in c["lines"]) for c in res.cards)
    assert a.state.proposal is None and not a.state.jobs


def test_theory_questions_are_detected_only_without_spade_names():
    from driveflow.assistant.core.loop import is_theory_question as t

    assert t("What is field-oriented control and why does it decouple torque and flux?")
    assert t("¿Qué es el control predictivo MPC y en qué se diferencia de un PI?") and t("¿Cómo funciona un convertidor buck?")
    for x in ("how i work spade?", "What is S-21 and which plants does it affect?", "¿Qué es la planta dc_pmg132_v2?", "Simula el PMSM con FOC"):
        assert not t(x), x


def test_a_theory_question_gets_the_note_in_the_users_language_and_the_whole_answer():
    text = "Field-oriented control rotates the currents into the dq frame. Torque follows iq and flux follows id, so each has its own loop."
    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="field-oriented control")), reply(text))
    shown = a.user_turn("What is field-oriented control and why does it decouple torque and flux?").text
    notes = [m["content"] for m in a.messages if m["role"] == "system" and "general theory question" in m["content"]]
    assert notes and "in English" in notes[0]
    assert shown == THEORY_LABEL["en"] + "\n\n" + text
