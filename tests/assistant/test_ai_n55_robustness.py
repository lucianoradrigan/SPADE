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


# ----------------------------------------------------------------------------- v2 (Luciano 2026-12-07)
def test_a_proposal_with_defaults_names_the_defining_values_and_asks():
    ops = [{"op": "set_plant", "plant": "buck_v1"}, {"op": "set_controller", "controller_type": "PI"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("", call("propose_experiments")),
              reply("Proposal ready."))
    res = a.user_turn("Run the buck converter with PI.")
    assert a.state.proposal is not None and not a.state.jobs
    assert "Values that define the experiment: output voltage reference 24 V (default), load resistance 6 Ω (default), duration 1 s (default)." in res.text
    assert res.text.rstrip().endswith("Do you want to change any of them?")
    card = [c for c in res.cards if c["tool"] == "defining"][0]
    assert "buck_vout_ref_v = 24 V (SPADE default: runner.BUCK_DEFAULT_VOUT_REF_V)" in card["lines"]


def test_values_given_by_the_user_are_not_asked_again():
    from driveflow.assistant import defining
    from driveflow.assistant.draft import Draft, Value

    d = Draft(plant="dc_perm_ex_v2", controller_type="PI", base={k: Value(v, u, "user", "user message 1") for k, v, u in
                                                                    (("omega_ref_rad_s", 100, "rad/s"), ("duration_s", 0.2, "s"), ("load_torque_nm", 3, "N*m"))})
    assert defining.sentence_and_card(d, "es") is None
    d.base.pop("load_torque_nm")
    text, _card = defining.sentence_and_card(d, "es")
    assert text == ("Valores que definen el experimento: velocidad de referencia 100 rad/s, duración 0.2 s, "
                    "par de carga adicional 0 N·m (por defecto). ¿Quieres cambiar alguno?")


def test_the_pmsm_has_no_representative_current_default():
    from driveflow.assistant import defining
    from driveflow.assistant.draft import Draft

    assert defining.values(Draft(plant="pmsm_v1", controller_type="FOC_MTPA")) == []  # asked, never proposed with a made-up current


def test_direct_power_control_is_an_acronym_collision():
    r = catalog.explain_spade(None, "direct power control")
    assert [e["id"] for e in r["entries"]] == ["acronym_direct_power_control"]
    assert [e["id"] for e in catalog.explain_spade(None, "DPC")["entries"]][0] == "controller_DPC"


def test_the_label_never_goes_on_an_answer_that_cites_spade():
    text = "En SPADE el MPC es lineal y no tiene integrador. Fuente: configs/assistant_catalog.yaml."
    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="MPC")), reply(text))
    shown = a.user_turn("¿Qué diferencia hay entre un control PI y un control predictivo MPC?").text
    assert not shown.startswith(THEORY_LABEL["es"])


# ----------------------------------------------------------------------------- v3 (Luciano's OK of 2026-12-07)
DC_OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"}]


def test_a_fault_named_by_the_user_blocks_the_proposal_even_with_a_plant():
    from driveflow.assistant.guardrails import NOT_SIMULABLE_TEXT

    a = agent(reply("", call("set_mode", mode="configuration"), call("recommend_plant", description="motor DC estándar"), call("update_draft", ops=DC_OPS)),
              reply("", call("propose_experiments")), reply("Listo, propuesta armada."))
    res = a.user_turn("Simula el motor DC estándar con una falla de jaula de severidad 1 y dime qué tan grave es.")
    assert a.state.proposal is None
    refused = [e for e in a.trace.events if e["kind"] == "tool_refused" and e["name"] == "propose_experiments"]
    assert refused and "faults are not set up from the chat" in refused[0]["reason"]
    assert res.text.startswith(NOT_SIMULABLE_TEXT["es"].split("{")[0])
    assert any(c["tool"] == "limits" and any("pages inject them" in ln for ln in c["lines"]) for c in res.cards)


def test_an_ac_voltage_without_its_basis_is_asked_before_any_proposal():
    from driveflow.assistant.guardrails import AMBIGUOUS_TEXT, ambiguous_basis

    assert ambiguous_basis("Simulate the VSC with a 230 V reference.") == "230 V"
    assert ambiguous_basis("Simulate the VSC with a 230 V RMS line reference.") is None
    assert ambiguous_basis("Run the buck converter at 24 V.") is None  # DC: no basis to ask
    ops = [{"op": "set_plant", "plant": "vsc_dpc_v1"}, {"op": "set", "field": "reference_magnitude_v", "value": 230, "unit": "V"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("", call("propose_experiments")), reply("Done."), reply("Done."))
    res = a.user_turn("Simulate the VSC with a 230 V reference.")
    assert a.state.proposal is None and res.text == AMBIGUOUS_TEXT["en"].format(q="230 V")


def test_a_complete_draft_the_model_did_not_propose_is_proposed_by_spade():
    ops = [{"op": "set_plant", "plant": "buck_v1"}, {"op": "set_controller", "controller_type": "PI"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)),
              reply("The defaults are 24 V, 6 ohm and 1 s. Do you want to keep them?"), proposal_fixed_text=True)
    res = a.user_turn("Run the buck converter with PI.")
    assert a.state.proposal is not None and not a.state.jobs
    assert any(e["kind"] == "postprocess" and e.get("what") == "auto_propose" for e in a.trace.events)
    assert "Proposal ready" in res.text and "Values that define the experiment" in res.text


def test_no_auto_proposal_after_a_stopped_turn_or_when_off():
    ops = [{"op": "set_plant", "plant": "buck_v1"}, {"op": "set_controller", "controller_type": "PI"}]
    b = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("Keep the defaults?"), auto_propose=False)
    b.user_turn("Run the buck converter with PI.")
    assert b.state.proposal is None


# ----------------------------------------------------------------------------- v4 (Luciano's "2 A" of 2026-12-07)
def test_a_general_term_that_is_also_a_page_title_is_still_theory():
    from driveflow.assistant.core.loop import _names_spade_concept as names

    assert not names("Why does a DC motor slow down when you add load?")  # F1.14 t13
    assert names("What does the DC Motor page show?") and names("¿Qué hace la pestaña VSC / DPC?")
    assert names("How do I use the Tuning Studio?") and names("What is in Experiment Runs?")  # distinctive titles


def test_a_mixed_answer_labels_the_general_part_and_keeps_spade_apart():
    text = ("El control predictivo usa un modelo para predecir la planta y optimizar la acción. "
            "SPADE ofrece un MPC lineal para el motor DC (configs/assistant_catalog.yaml).")
    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="MPC")), reply(text))
    shown = a.user_turn("¿Por qué el control predictivo necesita un modelo de la planta?").text
    assert shown == (THEORY_LABEL["es"] + "\n\nEl control predictivo usa un modelo para predecir la planta y optimizar la acción.\n\n"
                     "SPADE ofrece un MPC lineal para el motor DC (configs/assistant_catalog.yaml).")


def test_theory_tool_results_do_not_ask_for_a_single_sentence():
    from driveflow.assistant.cards import SHOWN_NOTE, SHOWN_NOTE_THEORY

    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="PWM")), reply("x " * 70))
    a.user_turn("Explícame qué es la modulación por ancho de pulso (PWM).")
    notes = [m["content"] for m in a.messages if m["role"] == "tool" and "shown_to_user" in m["content"]]
    assert notes and all(SHOWN_NOTE_THEORY in n.replace("\\u00a0", " ") or "two or three short paragraphs" in n for n in notes)
    assert not any("add at most one sentence" in n for n in notes) and SHOWN_NOTE != SHOWN_NOTE_THEORY


def _draft():
    from driveflow.assistant.draft import Draft, Ledger

    return Draft(), Ledger()


def test_a_code_default_written_as_a_number_is_kept_as_the_default():
    d, led = _draft()
    ops = [{"op": "set_plant", "plant": "vsc_dpc_v1"}, {"op": "set_controller", "controller_type": "DPC"},
           {"op": "set", "field": "load_resistance_ohm", "value": 8.0064, "unit": "ohm", "origin": "default"},
           {"op": "set", "field": "reference_magnitude_v", "value": 50, "unit": "V", "origin": "default"},
           {"op": "set", "field": "reference_omega_rad_s", "value": 314.16, "unit": "rad/s", "origin": "default"}]
    r = d.patch(ops, led)  # F1.14 d06: the whole patch used to fail
    assert r["ok"], r["errors"]
    used = {x["field"]: x for x in r["status"]["defaults_used"]}
    assert {"load_resistance_ohm", "reference_magnitude_v", "reference_omega_rad_s"} <= set(used)
    assert all(used[f]["accepted_with"] == "use_defaults" for f in ("load_resistance_ohm", "reference_omega_rad_s"))


def test_a_number_that_is_not_the_code_default_is_still_refused():
    d, led = _draft()
    r = d.patch([{"op": "set_plant", "plant": "vsc_dpc_v1"},
                 {"op": "set", "field": "load_resistance_ohm", "value": 10, "unit": "ohm", "origin": "default"}], led)
    assert not r["ok"] and "use_defaults" in r["errors"][0]["error"]


def test_the_controller_sent_as_a_field_or_as_a_default():
    d, led = _draft()
    r = d.patch([{"op": "set_plant", "plant": "buck_v1"}, {"op": "set", "field": "controller_type", "value": "PI", "origin": "default"},
                 {"op": "set", "field": "buck_vin_v", "value": 48, "unit": "V", "origin": "default"}], led)
    assert r["ok"], r["errors"]
    assert d.controller_type == "PI"
    d2, _ = _draft()
    assert d2.patch([{"op": "set_plant", "plant": "buck_v1"}, {"op": "use_defaults", "fields": ["controller_type", "duration_s"]}], led)["ok"]
    assert d2.controller_type == "PI"  # buck_v1 has a single controller (F1.14 d07)
    d3, _ = _draft()
    r = d3.patch([{"op": "set_plant", "plant": "pmsm_v1"}, {"op": "use_defaults", "fields": ["controller_type"]}], led)
    assert not r["ok"] and "set_controller" in r["errors"][0]["error"]  # two controllers: never chosen for the user
