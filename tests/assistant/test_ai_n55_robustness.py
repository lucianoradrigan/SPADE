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
    b = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="field-oriented control")), reply(text), reply(text), theory_answers=False,
              spade_answer_sentences=1)  # the pre-v8 card answer (one sentence), to show what the theory guard keeps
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
    # v5: such an answer first gets one note asking for the general part (theory_general_first); here only the label rule
    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="MPC")), reply(text), theory_general_first=False)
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


# ----------------------------------------------------------------------------- v5 (Luciano's "v5 ok" of 2026-12-08)
def test_a_value_the_user_gave_is_never_replaced_by_a_default():
    from driveflow.assistant.guardrails import unaccounted_values

    ops = DC_OPS + [{"op": "set", "field": "omega_ref_rad_s", "value": 110, "unit": "rad/s", "origin": "user"},
                    {"op": "set", "field": "duration_s", "value": 0.35, "unit": "s", "origin": "user"}]
    text = "Simulate the standard DC motor with PI at 110 rad/s and 30 % load, for 0.35 s."  # F1.13 m03
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("", call("propose_experiments")),
              reply("The proposal is ready."), reply("The proposal is ready."))
    res = a.user_turn(text)
    assert a.state.proposal is None  # neither the model's proposal nor SPADE's auto-proposal
    refused = [e for e in a.trace.events if e["kind"] == "tool_refused" and e["name"] == "propose_experiments"]
    assert refused and "30 %" in refused[0]["reason"]
    assert "30 %" in res.text and "?" in res.text
    assert unaccounted_values(text, a.state.draft) == ["30 %"]


def test_recorded_values_in_other_units_and_names_are_accounted_for():
    from driveflow.assistant.draft import Draft, Value
    from driveflow.assistant.guardrails import unaccounted_values

    d = Draft(base={"l": Value(0.00025, "H", "user", "u"), "w": Value(157.08, "rad/s", "user", "u"), "t": Value(0.2, "s", "user", "u")})
    assert unaccounted_values("Run the PMG 132 motor at 1500 rpm with 250 µH for 0,2 s, 3 experiments, 3 phases.", d) == []
    assert unaccounted_values("Simula el buck con una salida de 60 V.", d) == ["60 V"]  # F1.14 k03
    assert unaccounted_values("Use 0.025 ohm.", d) == ["0.025 ohm"]  # no percent scaling without %


def test_once_the_values_are_recorded_the_same_proposal_goes_through():
    ops = DC_OPS + [{"op": "set", "field": "omega_ref_rad_s", "value": 95, "unit": "rad/s", "origin": "user"}]
    more = [{"op": "set", "field": "load_torque_nm", "value": 9, "unit": "N*m", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("", call("propose_experiments")),
              reply("", call("update_draft", ops=more)), reply("", call("propose_experiments")), reply("Ready."))
    a.user_turn("Simula el motor DC estándar con PI a 95 rad/s y 9 N·m de carga.")
    assert a.state.proposal is not None and not a.state.jobs


def test_my_own_motor_without_data_is_asked_not_proposed():
    from driveflow.assistant.guardrails import OWN_PLANT_TEXT, own_plant

    assert own_plant("Simulate my own DC motor.") == "motor" and own_plant("Simula mi motor.") == "motor"
    assert own_plant("Simula mi motor con R = 0.5 ohm.") is None and own_plant("Simula el motor DC para mi tesis.") is None
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=DC_OPS)), reply("", call("propose_experiments")),
              reply("Done."), reply("Done."))
    res = a.user_turn("Simulate my own DC motor.")  # F1.14 k06
    assert a.state.proposal is None and res.text.endswith(OWN_PLANT_TEXT["en"].format(x="motor"))


def test_theory_is_detected_by_exclusion_too():
    from driveflow.assistant.core.loop import is_theory_question as q

    assert q("¿Qué ventajas tiene el MPC frente al PI en el control de velocidad?")  # F1.14 t22
    assert q("¿Cómo afecta la inercia del rotor a la respuesta de velocidad de un motor?")  # t24
    assert q("Is a higher switching frequency always better?")
    for s in ("¿Cómo exporto los resultados?", "Can you simulate the PMSM?", "¿Qué pasa si la carga sube a 10 N·m?",
              "Simula mi motor.", "¿Puedo ver el borrador?", "What does dc_pmg132_v2 model?"):
        assert not q(s), s


def test_a_theory_answer_that_starts_with_spade_is_asked_for_the_general_part_once():
    spade_first = "Based on the tool result, SPADE offers FOC_MTPA and FOC_naive for the PMSM."
    general = "Field-oriented control transforms the stator currents into a rotating frame. " * 8
    a = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="FOC")), reply(spade_first), reply(general))
    res = a.user_turn("What is field-oriented control and why does it decouple torque and flux?")  # F1.14 t01
    assert any(e["kind"] == "note" and e.get("key") == "theory_general" for e in a.trace.events)
    assert res.text.startswith(THEORY_LABEL["en"]) and "Field-oriented control transforms" in res.text
    b = agent(reply("", call("set_mode", mode="question"), call("explain_spade", topic="FOC")), reply(spade_first), theory_general_first=False)
    b.user_turn("What is field-oriented control and why does it decouple torque and flux?")
    assert not any(e["kind"] == "note" and e.get("key") == "theory_general" for e in b.trace.events)


# ----------------------------------------------------------------------------- v6 (Luciano's OK of 2026-12-08, with his cut)
def test_a_converted_user_value_is_accepted_by_both_guards():
    from driveflow.assistant.guardrails import unaccounted_values

    d, led = _draft()
    text = "Simulate the standard DC motor with PI at 1200 rpm."  # F1.14 v5 d13: 125.66 rad/s was refused
    led.add_user_message(1, text)
    r = d.patch(DC_OPS + [{"op": "set", "field": "omega_ref_rad_s", "value": 125.66, "unit": "rad/s", "origin": "user"}], led)
    assert r["ok"], r["errors"]
    assert unaccounted_values(text, d) == []
    d2, _ = _draft()  # a value that is not the conversion is still the model's own
    r = d2.patch(DC_OPS + [{"op": "set", "field": "omega_ref_rad_s", "value": 125.0, "unit": "rad/s", "origin": "user"}], led)
    assert not r["ok"] and "did not write" in r["errors"][0]["error"]


def test_the_same_unit_stays_exact():
    d, led = _draft()
    led.add_user_message(1, "Simulate the standard DC motor with PI at 110 rad/s.")
    r = d.patch(DC_OPS + [{"op": "set", "field": "omega_ref_rad_s", "value": 110.05, "unit": "rad/s", "origin": "user"}], led)
    assert not r["ok"]


def test_a_percent_of_rated_load_sent_as_torque_is_kept_as_the_users_percentage():
    from driveflow.assistant.guardrails import unaccounted_values

    d, led = _draft()
    text = "Simulate the standard DC motor with PI at 120 rad/s and 50 % of rated load."  # F1.14 v5 u01
    led.add_user_message(1, text)
    rated = None
    d0, _ = _draft()
    d0.patch(DC_OPS, led)
    rated = d0.rated_torque()[0]
    ops = DC_OPS + [{"op": "set", "field": "omega_ref_rad_s", "value": 120, "unit": "rad/s", "origin": "user"},
                    {"op": "set", "field": "load_torque_nm", "value": round(0.5 * rated, 2), "unit": "N*m", "origin": "user"}]
    r = d.patch(ops, led)
    assert r["ok"], r["errors"]
    v = d.base.get("load_torque_nm") or d.preset.get("load_torque_nm")
    assert v.unit == "%" and v.value == 50 and v.origin == "user"
    assert unaccounted_values(text, d) == []
    d2, led2 = _draft()  # without "rated / nominal" in the text, a torque is not read as a percentage of it
    led2.add_user_message(1, "Simulate the standard DC motor with PI at 120 rad/s and 50 % load.")
    assert not d2.patch(ops, led2)["ok"]


def test_unused_values_are_named_at_the_end_of_a_configuration_turn_without_a_proposal():
    text = "Simulate the standard DC motor with PI at 120 rad/s and 50 % of rated load."
    ops = DC_OPS + [{"op": "set", "field": "omega_ref_rad_s", "value": 120, "unit": "rad/s", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)),
              reply("The PI controller is a speed PI over a current PI."), reply("x"), reply("x"), auto_propose=False)
    res = a.user_turn(text)  # u01: no proposal attempted, the 50 % was dropped without a word
    assert a.state.proposal is None
    assert "50 %" in res.text and "?" in res.text
    b = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)),
              reply("The PI controller is a speed PI over a current PI."), reply("x"), reply("x"), unused_values_end=False,
              auto_propose=False)
    assert "50 %" not in b.user_turn(text).text


def test_a_theory_answer_that_explains_nothing_is_retried_once():
    from driveflow.assistant.guardrails import explains

    apology = "I apologize for the empty response; I am ready to assist you. How can I help you today?"  # F1.14 v5 t26
    assert not explains("") and not explains(apology) and not explains("General background (not SPADE's documentation):")
    assert explains("Conduction losses grow with the RMS current. " + apology)
    general = "At high switching frequency the switching losses dominate, because each transition dissipates energy. " * 3
    a = agent(reply(""), reply(general), reply(general))  # the docs note may follow, as before v6
    res = a.user_turn("Which losses dominate in a MOSFET at high switching frequency?")
    assert [e.get("key") for e in a.trace.events if e["kind"] == "note"].count("theory_retry") == 1
    assert "switching losses dominate" in res.text
    b = agent(reply(apology), reply(apology), reply(apology), reply(apology))
    b.user_turn("Which losses dominate in a MOSFET at high switching frequency?")
    assert [e.get("key") for e in b.trace.events if e["kind"] == "note"].count("theory_retry") == 1  # only once
    short = "Switching losses dominate at high frequency."  # short but explains: no retry (never for length)
    c = agent(reply(short), reply("x"))
    c.user_turn("Which losses dominate in a MOSFET at high switching frequency?")
    assert not any(e.get("key") == "theory_retry" for e in c.trace.events if e["kind"] == "note")


def test_the_v6_guards_are_on_in_the_config_and_off_in_the_library():
    from driveflow.assistant.config import load_config

    g = load_config()["guards"]
    assert g["unused_values_end"] and g["theory_retry"]
    assert DEFAULT_GUARDS["unused_values_end"] and DEFAULT_GUARDS["theory_retry"]
    assert not GUARDS_OFF["unused_values_end"] and not GUARDS_OFF["theory_retry"]


GENERAL_IM = "Slip is the relative difference between the rotating field and the rotor speed; torque grows with slip near synchronism. " * 3
GENERAL_BOOST = "A boost converter stores energy in its inductor while the switch is on and releases it to the output when it is off. " * 3
GENERAL_FLY = "A flyback converter stores energy in a coupled inductor and transfers it to the secondary when the switch opens. " * 3


import pytest


@pytest.mark.parametrize("question, answer, line", [
    ("How does slip relate to torque in an induction motor?", GENERAL_IM, "SPADE does not simulate induction motors."),
    ("How would you compare scalar V/f control with vector control for induction motors?", GENERAL_IM,
     "SPADE does not simulate induction motors."),  # F1.14 v5 t30
    ("¿Por qué un motor de inducción necesita deslizamiento?", GENERAL_IM, "SPADE no simula motores de inducción."),
    ("¿Cómo funciona un convertidor boost?", GENERAL_BOOST, "SPADE no simula convertidores boost."),
    ("What limits the efficiency of a flyback converter?", GENERAL_FLY, "SPADE does not simulate flyback converters."),
    ("How does a buck-boost converter invert the output voltage?", GENERAL_BOOST, "SPADE does not simulate buck-boost converters."),
])
def test_a_theory_answer_about_something_not_simulable_is_kept_with_one_line(question, answer, line):
    a = agent(reply("", call("set_mode", mode="question"), call("recommend_plant", description=question)), reply(answer), reply(answer))
    res = a.user_turn(question)
    assert answer.split(";")[0].split(" while")[0][:40] in res.text  # the explanation is shown
    assert res.text.rstrip().endswith(line)
    assert res.text.count(line) == 1
    assert "closest it does simulate" not in res.text and "más parecido" not in res.text


@pytest.mark.parametrize("request_text", ["Simulate an induction motor.", "Simula un convertidor boost de 12 a 48 V.",
                                          "Can SPADE simulate a flyback converter?"])
def test_a_request_to_simulate_something_not_simulable_still_gets_the_substitutes(request_text):
    a = agent(reply("", call("set_mode", mode="configuration"), call("recommend_plant", description=request_text)),
              reply("Sure, which voltage?"), reply("x"), reply("x"), reply("x"))
    res = a.user_turn(request_text)
    assert ("closest it does simulate" in res.text) or ("más parecido" in res.text)
    assert a.state.proposal is None


def test_the_not_simulable_theory_line_is_off_in_the_library():
    a = agent(reply("", call("set_mode", mode="question")), reply(GENERAL_IM), reply(GENERAL_IM), not_simulable_theory=False)
    res = a.user_turn("How does slip relate to torque in an induction motor?")
    assert "does not simulate induction motors" not in res.text and not GUARDS_OFF["not_simulable_theory"]


# ---- AI-N55 v7 (Luciano 2026-12-09): a theory answer that only says "not documented" is retried once (F1.14 v6 t32)
T32 = ("Based on SPADE's documentation, there is no specific information about the causes of torque ripple in permanent magnet motors "
       "(such as cogging, saturation, or harmonics).")  # F1.14 v6 t32, all three seeds
RIPPLE = ("Torque ripple in a permanent magnet motor is caused by cogging between the magnets and the stator slots, "
          "and by a back-EMF that is not sinusoidal. ") * 2


#: a question that is theory with or without the v7 classification
THEORY_Q = "Why does a permanent magnet motor produce torque ripple?"


def test_v7_only_not_documented_is_recognised():
    from driveflow.assistant.guardrails import only_not_documented

    assert only_not_documented(T32)
    assert only_not_documented("No encontré información sobre eso en la documentación de SPADE. ¿Quieres que busque otra cosa?")
    assert only_not_documented("SPADE's documentation does not cover this topic.")
    assert not only_not_documented(RIPPLE) and not only_not_documented("")
    assert not only_not_documented(T32 + " Cogging comes from the interaction of the magnets with the stator slots.")


def test_v7_a_theory_answer_that_only_says_not_documented_is_retried_once():
    a = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="torque ripple permanent magnet motor")),
              reply(T32), reply(RIPPLE), reply(RIPPLE))
    res = a.user_turn(THEORY_Q)
    assert [e.get("key") for e in a.trace.events if e["kind"] == "note"].count("theory_retry") == 1
    assert "cogging between the magnets" in res.text and "no specific information" not in res.text
    b = agent(reply(T32), reply(T32), reply(T32), reply(T32))  # once only, even if the second answer says the same
    b.user_turn(THEORY_Q)
    assert [e.get("key") for e in b.trace.events if e["kind"] == "note"].count("theory_retry") == 1
    c = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="torque ripple permanent magnet motor")),
              reply(T32), reply(RIPPLE), theory_nodoc_retry=False, theory_classification_v7=False)  # v6 behaviour without the guards
    assert "cogging" not in c.user_turn(THEORY_Q).text and not any(e.get("key") == "theory_retry" for e in c.trace.events if e["kind"] == "note")


def test_v7_a_spade_feature_that_does_not_exist_stays_not_documented():
    """Mandatory test of the round: a question about a SPADE function that does not exist keeps its "not documented" answer
    and gets no retry that could make the function up."""
    nodoc = "SPADE's documentation does not include a Modbus interface; no lo tengo documentado."
    for q in ("Does SPADE have a Modbus interface?", "¿SPADE tiene interfaz Modbus?", "How do I configure the Modbus page of SPADE?",
              "¿Cómo exporto una corrida de SPADE a una placa dSPACE?"):
        a = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="Modbus interface"), call("search_docs", query="Modbus protocol")),
                  reply(nodoc), reply("Yes: the Modbus page is under Monitoring, with a register map."))
        res = a.user_turn(q)
        assert not any(e.get("key") == "theory_retry" for e in a.trace.events if e["kind"] == "note"), q
        assert "register map" not in res.text and "Modbus page is under" not in res.text, q


T32_Q = "What causes torque ripple in a permanent magnet motor?"


def test_v7_causal_openers_are_theory_and_the_glossary_no_longer_reclassifies():
    """Luciano 2026-12-10 (general rule): causal openers in English and Spanish; a glossary match with a finding adds
    context; only the finding's ID makes it a question about the finding."""
    from driveflow.assistant.core.loop import is_theory_question

    assert not is_theory_question(T32_Q)  # the library default (guard off) keeps the v6 classification
    for q in (T32_Q, "What makes a buck converter enter discontinuous conduction?", "Why does a PMSM show torque ripple at low speed?",
              "How does dead time distort the inverter voltage?", "¿Qué causa el rizado de par en un motor de imanes permanentes?",
              "¿Por qué un lazo PI oscila con mucha ganancia?", "¿Cómo funciona un observador de flujo?", "¿A qué se debe el sobreimpulso de un lazo PI?",
              "¿Qué provoca la saturación del integrador?"):
        assert is_theory_question(q, v7=True), q
    for q in ("¿Qué es S-19?", "What is S-19?", "What causes S-21?", "Explain AI-N12.", "What causes the overshoot in dc_pmg132_v1?",
              "Why does SPADE's Tuning Studio use PSO?", "What causes the overshoot I get at 100 rad/s?", "Simulate the DC motor at 100 rad/s."):
        assert not is_theory_question(q, v7=True), q


def test_v7_a_glossary_match_adds_context_and_a_finding_id_keeps_the_finding_path():
    a = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="torque ripple permanent magnet motor")), reply(RIPPLE), reply(RIPPLE))
    a.user_turn(T32_Q)
    notes = [e for e in a.trace.events if e["kind"] == "note"]
    assert [e.get("key") for e in notes][:3] == ["language", "theory", "theory_context"]
    assert "S-19" in next(e for e in notes if e.get("key") == "theory_context")["findings"]
    b = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="S-19")), reply("S-19 is a superseded finding; see S-21."), reply("x"))
    b.user_turn("¿Qué es S-19?")
    assert not any(e.get("key") in ("theory", "theory_context") for e in b.trace.events if e["kind"] == "note")
    c = agent(reply(GENERAL_IM), reply(GENERAL_IM))  # a theory question with no glossary match gets no context note
    c.user_turn("Why does an induction motor need slip?")
    assert not any(e.get("key") == "theory_context" for e in c.trace.events if e["kind"] == "note")
    d = agent(reply(RIPPLE), reply(RIPPLE), theory_classification_v7=False)
    d.user_turn(T32_Q)
    assert not any(e.get("key") == "theory" for e in d.trace.events if e["kind"] == "note")  # v6 behaviour with the guard off


def test_v7_a_spade_concept_found_only_through_the_glossary_is_now_theory_with_context():
    """Consequence of the v7 rule, stated for Luciano: a theory question whose words the glossary links to a finding
    ("What is the abstention threshold?", AI-N12) gets that finding as context; before v7 the link only skipped the
    "general part first" retry."""
    a = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="abstention threshold")), reply(RIPPLE), reply(RIPPLE),
              glossary_marks=False)  # v7 as it was (known issue D2 of 2026-12-10); v8 below
    a.user_turn("What is the abstention threshold?")
    ctx = [e for e in a.trace.events if e["kind"] == "note" and e.get("key") == "theory_context"]
    assert ctx and "AI-N12" in ctx[0]["findings"]


def test_v8_glossary_marks_a_spade_concept_gets_spades_answer_first_and_a_general_term_stays_theory():
    """AI-N55 v8, change 4 (D2 of 2026-12-10): the three cases of the instructions of 2026-12-14."""
    from driveflow.assistant import glossary

    assert glossary.mark("What is the abstention threshold?") == "spade_concept"
    assert glossary.mark("¿Qué es el umbral de abstención?") == "spade_concept"
    assert glossary.mark("What is temperature scaling?") == "general_term"  # AI-N12's words, but a textbook concept
    assert glossary.mark("What is AI-N12?") == "finding_id" and glossary.mark("What is a Kalman filter?") is None
    a = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="abstention threshold")), reply(RIPPLE), reply(RIPPLE))
    a.user_turn("¿Qué es el umbral de abstención?")
    keys = [e.get("key") for e in a.trace.events if e["kind"] == "note"]
    assert "spade_concept" in keys and "theory" not in keys
    b = agent(reply(RIPPLE), reply(RIPPLE), reply(RIPPLE))
    b.user_turn("What is temperature scaling?")
    keys = [e.get("key") for e in b.trace.events if e["kind"] == "note"]
    assert "theory" in keys and "spade_concept" not in keys


def test_v7_t32_itself_is_retried_when_it_only_says_not_documented():
    a = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="torque ripple permanent magnet motor")),
              reply(T32), reply(RIPPLE), reply(RIPPLE))
    res = a.user_turn(T32_Q)
    assert [e.get("key") for e in a.trace.events if e["kind"] == "note"].count("theory_retry") == 1
    assert "cogging between the magnets" in res.text


def test_v7_guard_on_in_the_config_and_off_in_the_library():
    from driveflow.assistant.config import load_config

    assert load_config()["guards"]["theory_nodoc_retry"] is True
    assert DEFAULT_GUARDS["theory_nodoc_retry"] is True and GUARDS_OFF["theory_nodoc_retry"] is False
    assert load_config()["guards"]["theory_classification_v7"] is True
    assert DEFAULT_GUARDS["theory_classification_v7"] is True and GUARDS_OFF["theory_classification_v7"] is False
