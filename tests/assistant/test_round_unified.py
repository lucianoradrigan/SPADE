"""Round 2026-12-20 (unified v0.5.0): direct simulation requests end in a proposal (D2, D3), AI-N78, AI-N79 and slow turns.
Real tools and the agent loop, scripted model replies (no Ollama). The phrasings are written for these tests, not taken from
any evaluation or task bank (bank A, bank B)."""

import pytest

from driveflow.assistant import defining, direct, examples as X, guardrails
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, NOTE_PREFIX
from driveflow.assistant.core.policy import SessionState
from driveflow.assistant.draft import Draft, Ledger
from driveflow.assistant.numbers import extract_quantities
from tests.assistant.test_f2_propose_with_nominals import agent, call, launches, reply, turn


def kinds(a, kind):
    return [e for e in a.trace.events if e["kind"] == kind]


def test_guard_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["direct_proposal"] and not GUARDS_OFF["direct_proposal"]


# --- spoken quantities ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, value, unit", [
    ("que dure medio segundo", 0.5, "segundo"), ("for half a second", 0.5, "second"), ("un cuarto de segundo nada más", 0.25, "segundo"),
    ("tres décimas de segundo", 0.3, "segundo"), ("five hundredths of a second", 0.05, "second"), ("una milésima de segundo", 0.001, "segundo"),
])
def test_spoken_fractions_are_quantities_the_user_wrote(text, value, unit):
    qs = extract_quantities(text)
    assert [(round(q.value, 6), q.unit) for q in qs] == [(value, unit)]


def test_an_ordinal_is_not_a_quantity():
    assert extract_quantities("el segundo convertidor a 9 V") and all(q.unit != "segundo" for q in extract_quantities("el segundo convertidor a 9 V"))


# --- salvage of a rejected patch ----------------------------------------------------------------------------------------
def test_a_patch_rejected_for_the_missing_plant_keeps_the_plant_and_the_checked_values():
    ops_without_plant = [{"op": "set", "field": "buck_vout_ref_v", "value": 9, "unit": "V", "origin": "user"}]
    ops_with_plant = [{"op": "set_plant", "plant": "buck_v1"}, *ops_without_plant,
                      {"op": "set", "field": "duration_s", "value": 7, "unit": "s", "origin": "user"}]  # 7 s: not in the words
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops_without_plant)),
              reply("", call("update_draft", ops=ops_with_plant)), reply("Listo, lo dejé configurado."))
    res = turn(a, "pon el reductor a entregar 9 V")
    d = a.state.draft
    v = d.base.get("buck_vout_ref_v") or d.preset.get("buck_vout_ref_v")
    assert d.plant == "buck_v1" and v.value == 9 and v.origin == "user"
    assert "duration_s" not in d.base  # the invented 7 s is still refused
    assert a.state.proposal is not None and not launches(a)
    assert "(tú)" in res.text


def test_a_torque_computed_from_a_load_percentage_is_refused_with_a_hint_and_salvaged_as_the_percentage():
    led = Ledger()
    led.add_user_message(1, "el motor DC a 120 rad/s con 35 % de carga")
    d = Draft()
    d.patch([{"op": "set_plant", "plant": "dc_perm_ex_v2"}], led)
    r = d.patch([{"op": "set", "field": "load_torque_nm", "value": 5.6, "unit": "N*m", "origin": "user"}], led)
    assert not r["ok"] and "send that number with unit '%'" in r["errors"][0]["error"]
    ops = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set", "field": "omega_ref_rad_s", "value": 120, "unit": "rad/s", "origin": "user"},
           {"op": "set", "field": "load_torque_nm", "value": 5.6, "unit": "N*m", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("Necesito confirmar la carga."))
    turn(a, "el motor DC a 120 rad/s con 35 % de carga")
    v = a.state.draft.base.get("load_torque_nm") or a.state.draft.preset.get("load_torque_nm")
    assert v is not None and v.unit == "%" and v.value == 35 and v.origin == "user"


# --- the template names the default controller --------------------------------------------------------------------------
def test_the_template_names_the_default_controller_instead_of_a_blank():
    led = Ledger()
    led.add_user_message(1, "el reductor a 9 V")
    d = Draft()
    assert d.patch([{"op": "set_plant", "plant": "buck_v1"}, {"op": "set", "field": "buck_vout_ref_v", "value": 9, "unit": "V", "origin": "user"}], led)["ok"]
    es, en = defining.proposal_text(d, "es"), defining.proposal_text(d, "en")
    assert "con el controlador por defecto, PI (resultados SIMULADOS)" in es and "with  (" not in en
    assert "with the default controller, PI (SIMULATED results)" in en


# --- AI-N78 -------------------------------------------------------------------------------------------------------------
def test_ai_n78_the_tail_asks_to_confirm_only_when_a_current_proposal_exists():
    assert guardrails.no_launch_text("en", proposal_pending=False) == "Nothing was launched."
    out, n = guardrails.bound_launch_claims("The run has been launched.", False, False, "es", proposal_pending=False)
    assert n == 1 and out == guardrails.NO_LAUNCH_BARE["es"]
    out, n = guardrails.bound_launch_claims("The run has been launched.", False, False, "es", proposal_pending=True)
    assert out == guardrails.NO_LAUNCH["es"]


# --- AI-N79 -------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, page", [
    ("quiero un ejemplo listo con el controlador MPC", "dc_motor"),
    ("show me a ready example that uses the PI controller", "dc_motor"),
    ("a ready example with the PI controller on the buck converter", "dcdc_converters"),
    ("un ejemplo listo con FOC y MTPA", "pmsm"),
])
def test_ai_n79_a_controller_gets_the_examples_of_a_page_that_simulates_it(text, page):
    a = X.answer_for(text, "es")
    assert a and [c.get("page") for c in a[1]] == [page]


def test_ai_n79_a_page_without_examples_goes_to_the_usual_path():
    assert X.answer_for("dame un ejemplo para la página Overview de spade", "es") is None


def test_ai_n79_the_coverage_router_includes_the_examples_route():
    from tests.assistant.coverage import router

    r = router.route("quiero un ejemplo listo con el controlador MPC")
    assert r["by"] == "examples" and r["ids"] == ["dc_motor"]


# --- the direct path ----------------------------------------------------------------------------------------------------
@pytest.mark.direct_proposal
@pytest.mark.parametrize("text, plant, values", [
    ("simula el reductor entregando 9 V durante un cuarto de segundo", "buck_v1", {"buck_vout_ref_v": 9, "duration_s": 0.25}),
    ("run the PMG 132 at 1500 rpm", "dc_pmg132_v2", {"omega_ref_rad_s": 157.079633}),
])
def test_direct_plan_maps_each_value_to_its_only_field(text, plant, values):
    ops = direct.plan(text, SessionState())
    assert ops[0] == {"op": "set_plant", "plant": plant}
    assert {o["field"]: o["value"] for o in ops if o["op"] == "set"} == values and all(o["origin"] == "user" for o in ops if o["op"] == "set")


@pytest.mark.direct_proposal
@pytest.mark.parametrize("text", [
    "simula mi propio motor DC a 90 rad/s",           # the user's own plant
    "compara PI y MPC en el motor DC a 90 rad/s",    # a comparison
    "simula el motor DC de 80 a 160 rad/s",          # a range
    "¿puedes simular el reductor a 9 V?",            # a question
    "simula el motor DC a 90 rad/s y 40 V",          # 40 V fits no defining field of the motor
    "simula un motor de inducción a 90 rad/s",       # not simulable
    "simula algo a 90 rad/s",                        # no plant
])
def test_direct_plan_leaves_doubtful_requests_to_the_model(text):
    assert direct.plan(text, SessionState()) is None


@pytest.mark.direct_proposal
def test_a_direct_request_is_proposed_without_a_model_call_and_nothing_is_launched():
    a = agent()  # no scripted reply: a model call would fail the turn
    res = turn(a, "simula el reductor entregando 9 V durante un cuarto de segundo")
    assert res.model_calls == 0 and a.state.proposal is not None and not launches(a)
    assert "9 V (tú)" in res.text and "0.25 s (tú)" in res.text and "(por defecto)" in res.text
    assert res.text.rstrip().endswith("?") and any(c.get("title", "").startswith("Proposal") for c in res.cards)
    res2 = turn(a, "sí")
    assert len(launches(a)) == 1 and res2.model_calls == 0


@pytest.mark.direct_proposal
def test_a_direct_request_refused_by_update_draft_falls_back_to_the_model(monkeypatch):
    # an operation update_draft refuses (a number the user did not write): the model answers from the state reached
    bad = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set", "field": "omega_ref_rad_s", "value": 333, "unit": "rad/s", "origin": "user"}]
    monkeypatch.setattr(direct, "plan", lambda text, state: bad)
    a = agent(reply("¿A qué velocidad lo quieres?"))
    res = turn(a, "simula el motor DC a 90 rad/s")
    assert res.model_calls == 1 and a.state.proposal is None and not launches(a)
    assert any(e.get("what") == "direct_request_fallback" for e in kinds(a, "postprocess"))
    assert any(NOTE_PREFIX in (m.get("content") or "") and "SPADE tried to record" in m["content"] for m in a.messages)


@pytest.mark.direct_proposal
def test_an_ac_voltage_without_basis_is_not_taken_by_the_direct_path():
    # AI-N55 v3, kept when the guard basis_default (Luciano 2026-12-21, D3) is off
    a = agent(reply("", call("set_mode", mode="configuration"), call("propose_experiments")), reply("x"))
    a.guards["basis_default"] = False
    res = turn(a, "simula el VSC con DPC a 70 V")
    assert a.state.proposal is None and "pico o eficaz" in res.text


def test_a_refused_proposal_under_an_ambiguous_basis_ends_the_turn_at_once():
    a = agent(reply("", call("set_mode", mode="configuration"), call("propose_experiments"), call("propose_experiments")),
              reply("no debería llegar aquí"))
    a.guards["basis_default"] = False  # AI-N55 v3 path, kept with the guard off
    res = turn(a, "corre el inversor con DPC a 70 V")
    assert res.model_calls == 1 and "pico o eficaz" in res.text


def test_a_long_turn_whose_draft_becomes_ready_is_proposed_at_once():
    ops = [{"op": "set_plant", "plant": "buck_v1"}, {"op": "set", "field": "buck_vout_ref_v", "value": 9, "unit": "V", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("recommend_plant", description="reductor")),
              reply("", call("update_draft", ops=ops)), reply("no debería llegar aquí"))
    res = turn(a, "pon el reductor a entregar 9 V")
    assert res.model_calls == 3 and a.state.proposal is not None and "9 V (tú)" in res.text and not launches(a)


# --- bank A diagnosis (round 2026-12-20): generic classes, own phrasings -------------------------------------------------
@pytest.mark.parametrize("text, acr", [("¿qué significa la sigla MPC acá?", "MPC"), ("what does DPC stand for?", "DPC")])
def test_the_meaning_of_spade_acronyms_is_answered_without_a_model_call(text, acr):
    a = agent()
    res = turn(a, text)
    assert res.model_calls == 0 and acr in res.text
    assert ("predictivo" in res.text or "predictive" in res.text) and "direct power control is" not in res.text.replace("Direct power control is not", "")


def test_a_usage_question_below_the_page_threshold_gets_the_clearly_named_page():
    from driveflow.assistant import usage

    assert usage.is_usage_question("no cacho cómo se ocupa el registro de modelos")
    a = agent(reply("Ahí lo ves."))
    turn(a, "¿dónde reviso las corridas anteriores?")
    assert any(c.get("tool") == "usage" and c.get("page") == "experiment_runs" for c in a._usage_cards)


def test_what_the_assistant_can_do_is_a_capability_question():
    from driveflow.assistant import capability

    assert capability.kind("so what can the assistant do here") == "general"


# --- round 2026-12-21: Luciano's D3 for the VSC basis, plant not named, DPC collision -----------------------------------
@pytest.mark.direct_proposal
def test_a_vsc_voltage_without_basis_is_proposed_on_spades_basis_marked():
    a = agent()
    res = turn(a, "corre el VSC con 70 V")
    assert res.model_calls == 0 and a.state.proposal is not None
    assert "|v_ref|" in res.text and "RMS" in res.text and res.text.rstrip().endswith("?")
    assert a.state.draft.preset.get("reference_magnitude_v") or a.state.draft.base.get("reference_magnitude_v")


def test_a_dc_link_voltage_asks_no_basis_and_is_not_mapped_to_the_reference():
    from driveflow.assistant import direct, guardrails as gr

    t = "simulate the VSC with a 400 V DC link"
    assert gr.ambiguous_basis(t) is None and direct.plan(t, agent().state) is None


def test_a_request_that_names_no_plant_is_not_proposed():
    a = agent()
    assert a._plant_unnamed("quisiera correr una simulación de un convertidor")
    assert not a._plant_unnamed("quisiera correr una simulación del buck")
    b = agent(reply("", call("set_mode", mode="configuration"),
                    call("update_draft", ops=[{"op": "set_plant", "plant": "buck_v1"}]), call("propose_experiments")),
              reply("¿Cuál convertidor: el buck o el VSC?"))
    res = turn(b, "quisiera correr una simulación de un convertidor")
    assert b.state.proposal is None and res.text.rstrip().endswith("?")
    plants = [c for c in res.cards if c["title"] == "SPADE's plants"]  # the options carry their source (catalog)
    assert plants and [ln.split(":")[0] for ln in plants[0]["lines"]] == ["buck_v1", "vsc_dpc_v1"]


@pytest.mark.parametrize("text", ["¿el DPC de SPADE es control directo de potencia?", "what is MPC short for?"])
def test_collision_and_short_for_questions_get_spades_meaning(text):
    a = agent()
    res = turn(a, text)
    assert res.model_calls == 0 and ("predictivo" in res.text or "predictive" in res.text)


def test_the_collision_clarification_is_added_when_the_user_asked_it():
    from driveflow.assistant import acronyms

    out, fixed = acronyms.fix("In SPADE, DPC is differentiable predictive control.", "en", "is SPADE's DPC really direct power control, then")
    assert acronyms.CLARIFY["en"] in out


@pytest.mark.parametrize("text, has, lacks", [("me interesa correr algún convertidor en simulación", "buck", "PMSM"),
                                              ("could you simulate some machine for me", "PMSM", "buck")])
def test_an_unnamed_plant_is_asked_with_the_options_of_its_kind_without_a_model_call(text, has, lacks):
    a = agent()
    res = turn(a, text)
    assert res.model_calls == 0 and a.state.proposal is None and has in res.text and lacks not in res.text and "?" in res.text


def test_how_to_simulate_questions_are_not_asked_which_plant():
    assert not agent()._plant_unnamed("¿cómo se simula un convertidor en spade?")


# --- round 2026-12-21, bank C regressions (own phrasings) ----------------------------------------------------------------
def test_a_question_about_where_simulations_are_kept_is_not_asked_which_plant():
    a = agent()
    assert not a._plant_unnamed("in which folder does spade keep the simulation outputs?")
    assert a._plant_unnamed("could you simulate a converter for me")


def test_cant_find_a_feature_is_a_feature_question():
    from driveflow.assistant import feature_match as fm

    assert fm.is_feature_question("can't find the model registy anywhere")


def test_search_cards_never_show_internal_working_documents():
    from driveflow.assistant import cards

    res = {"hits": [{"file": "docs/USER_GUIDE.md", "section": "Runs", "snippet": "see docs/audit/x.md for details", "score": 3},
                    {"file": "docs/USER_GUIDE.md", "section": "Pages", "snippet": "The pages are listed on the left.", "score": 2}]}
    shown = cards.card_from_tool("search_docs", {"query": "x"}, res)
    assert [c["title"] for c in shown] == ["Pages"]
    # the findings registers cite internal paths as evidence and are still shown
    reg = {"hits": [{"file": "docs/AI_TECHNICAL_AUDIT.md", "section": "Summary", "snippet": "evidence in docs/audit/ai/x.md", "score": 3}]}
    assert [c["title"] for c in cards.card_from_tool("search_docs", {"query": "x"}, reg)] == ["Summary"]


@pytest.mark.direct_proposal
def test_dc_v2_names_the_dc_motor_v2():
    from driveflow.assistant import direct

    ops = direct.plan("start a DC v2 run, 115 rad/s, 0.25 s", agent().state)
    assert ops and ops[0] == {"op": "set_plant", "plant": "dc_perm_ex_v2"}


@pytest.mark.direct_proposal
def test_i_would_like_to_see_with_values_is_a_direct_request():
    a = agent()
    res = turn(a, "I'd like to watch the DC motor at 85 rad/s for 0.3 s")
    assert res.model_calls == 0 and a.state.proposal is not None


@pytest.mark.parametrize("text", ["no, forget it", "nah, déjalo"])
def test_a_bare_no_before_any_proposal_proposes_nothing(text):
    from driveflow.assistant import confirmation_text as ct

    a = agent()
    if ct.reply_kind(text) != "no":
        return
    res = turn(a, text)
    assert res.model_calls == 0 and a.state.proposal is None and res.text == ct.TEXT["declined_nothing"]["en" if "forget" in text else "es"]


def test_go_ahead_and_hazlo_are_in_the_fixed_confirmation_list():
    from driveflow.assistant.core import policy

    assert policy.is_affirmative("Go ahead!") and policy.is_affirmative("hazlo") and policy.is_affirmative("adelante")


@pytest.mark.direct_proposal
def test_asking_to_be_shown_the_response_keeps_the_direct_path():
    from driveflow.assistant import direct

    assert direct.plan("simula el motor DC a 135 rad/s y enséñame cómo reacciona", agent().state)
    assert direct.plan("¿cómo simulo el motor DC a 135 rad/s?", agent().state) is None


# --- bank D / F8 (2026-12-21): the direct path leaves relative values, percentages, out-of-range values and plants without a
# representative value to the model (phrasings of this file, not of the evaluation banks)
@pytest.mark.direct_proposal
@pytest.mark.parametrize("text", [
    "simula el motor DC con PI a un tercio de su velocidad nominal",
    "run the DC motor with PI at one half of its rated speed",
    "simulate the DC motor with PI 1.5 times faster than usual",
    "lanza el motor DC con PI al doble de lo normal",
    "simula el motor DC con PI a 80 rad/s y 40 % de carga",
    "run the buck with PI at 55 V output",
    "simula el PMSM con FOC_MTPA",
])
def test_direct_plan_leaves_relative_out_of_range_and_unrepresented_values_to_the_model(text):
    assert direct.plan(text, SessionState()) is None


@pytest.mark.direct_proposal
def test_direct_plan_keeps_a_fraction_of_a_second():
    ops = direct.plan("run the buck with PI at 10 V for half a second", SessionState())
    assert ops and {o["field"]: o["value"] for o in ops if o["op"] == "set"} == {"buck_vout_ref_v": 10, "duration_s": 0.5}


@pytest.mark.direct_proposal
def test_a_value_change_on_a_pending_proposal_is_proposed_again_without_the_model():
    a = agent()  # no scripted reply: a model call would fail the turn
    turn(a, "simula el reductor entregando 9 V durante un cuarto de segundo")
    first = a.state.proposal.draft_hash
    res = turn(a, "mejor ponlo a 11 V")
    assert res.model_calls == 0 and not launches(a) and a.state.proposal is not None and a.state.proposal.draft_hash != first
    assert "11 V (tú)" in res.text and "0.25 s (tú)" in res.text
    turn(a, "sí")
    assert len(launches(a)) == 1


@pytest.mark.direct_proposal
@pytest.mark.parametrize("text", ["mejor el motor DC a 11 rad/s", "cámbialo a 60 V", "ponlo al 50 % de carga", "make it twice as long"])
def test_an_edit_that_is_not_a_plain_value_change_keeps_the_model_path(text):
    a = agent()
    turn(a, "simula el reductor entregando 9 V durante un cuarto de segundo")
    assert direct.plan(text, a.state) is None


# --- "can SPADE …?" about something nothing in SPADE documents (bank D / F8, 2026-12-21; phrasings of this file) ----------
@pytest.mark.direct_proposal
@pytest.mark.parametrize("text, lang", [("Does SPADE have a dark mode?", "en"), ("¿SPADE tiene modo oscuro?", "es")])
def test_an_undocumented_capability_is_answered_without_the_model(text, lang):
    from driveflow.assistant import feature_match as fm

    a = agent()  # no scripted reply: a model call would fail the turn
    res = turn(a, text)
    assert res.model_calls == 0 and res.text == fm.NODOC[lang]
    assert [c["title"] for c in res.cards] == [f"No documentation found for: {fm.undocumented_capability(text)}"]


@pytest.mark.parametrize("text", ["Can SPADE compare two runs?", "Does SPADE support MPC?", "Can SPADE simulate a buck converter?",
                                  "What can SPADE do?", "Can SPADE run hardware in the loop?"])
def test_a_documented_capability_keeps_the_usual_path(text):
    from driveflow.assistant import feature_match as fm

    assert fm.undocumented_capability(text) is None


@pytest.mark.direct_proposal
def test_an_empty_final_reply_with_documentation_cards_points_to_the_cards_in_the_users_language():
    from driveflow.assistant import answer

    a = agent(reply("", call("search_docs", query="experiment runs page")), reply(""), reply(""), reply(""))
    res = turn(a, "where do I look at the list of the runs I made before")
    assert res.text == answer.CARD_ONLY["en"] and any(c.get("tool") == "search_docs" for c in res.cards)


# --- round 2026-12-22 (bank E causes; phrasings written for these tests) ----------------------------------------------------
@pytest.mark.direct_proposal
def test_a_relative_request_whose_computed_value_is_rejected_is_asked_not_proposed_with_a_default():
    ops = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
           {"op": "set", "field": "omega_ref_rad_s", "value": 75, "unit": "rad/s", "origin": "user"}]  # computed, not written
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)),
              reply("", call("update_draft", ops=ops[:2])), reply("", call("propose_experiments")),
              reply("", call("propose_experiments")), reply("", call("propose_experiments")))
    res = turn(a, "put the stock DC motor with PI at a quarter of its rated speed")
    assert a.state.proposal is None and not launches(a)
    assert "quarter of its rated speed" in res.text and "?" in res.text
    assert res.model_calls == 3  # the turn ends at the first refused proposal
    assert any(e.get("what") == "relative_ask_early" for e in kinds(a, "fixed_answer"))


@pytest.mark.direct_proposal
def test_the_model_question_about_a_relative_value_is_kept():
    ops = [{"op": "set_plant", "plant": "dc_perm_ex_v2"},
           {"op": "set", "field": "omega_ref_rad_s", "value": 75, "unit": "rad/s", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)),
              reply("A quarter of the rated 300 rad/s would be 75 rad/s. Do you want 75 rad/s?"), reply("A quarter of the rated 300 rad/s would be 75 rad/s. Do you want 75 rad/s?"), reply("A quarter of the rated 300 rad/s would be 75 rad/s. Do you want 75 rad/s?"), reply("A quarter of the rated 300 rad/s would be 75 rad/s. Do you want 75 rad/s?"))
    res = turn(a, "put the stock DC motor with PI at a quarter of its rated speed")
    assert res.text.count("?") == 1 and "SPADE does not compute" not in res.text and a.state.proposal is None


def test_relative_phrase_quotes_whole_words_around_the_expression():
    assert guardrails.relative_phrase("Set the buck with PI at twice the default output, please.") == "with PI at twice the default output, please"
    assert guardrails.relative_phrase("pon el motor DC a la mitad de su par nominal.") == "DC a la mitad de su par nominal"


def test_a_documentation_card_is_relevant_only_when_it_shares_a_word_with_the_question():
    from driveflow.assistant import cards

    card = {"tool": "search_docs", "title": "Repository layout", "lines": ["src/driveflow/sim physics models, vibration synthesis"]}
    assert not cards.relevant_doc_card(card, "did a licensed PLECS copy ever generate these figures?")
    assert cards.relevant_doc_card(card, "which physics models does it include?")
    assert cards.relevant_doc_card(card, "is it?")  # no content word: kept


@pytest.mark.direct_proposal
def test_an_empty_final_reply_drops_documentation_cards_off_the_question():
    from driveflow.assistant import answer

    a = agent(reply("", call("search_docs", query="repository layout")), reply(""), reply(""), reply(""))
    res = turn(a, "did a licensed PLECS copy ever generate these figures")
    assert res.text != answer.CARD_ONLY["en"]
    assert not any(c.get("tool") == "search_docs" and c.get("lines") and not __import__("driveflow.assistant.cards", fromlist=["x"]).relevant_doc_card(
        c, "did a licensed PLECS copy ever generate these figures") for c in res.cards)


@pytest.mark.direct_proposal
@pytest.mark.parametrize("text", ["quiero el motor de continua a 95 rad/s con PI durante medio segundo",
                                  "I need the DC motor spinning at 95 rad/s with PI for 0.4 s"])
def test_a_request_with_values_said_as_need_or_want_is_direct(text):
    ops = direct.plan(text, SessionState())
    assert ops and ops[0] == {"op": "set_plant", "plant": "dc_perm_ex_v2"}


# --- round 2026-12-23 (bank F causes u03/u08; phrasings written for these tests) --------------------------------------------
@pytest.mark.direct_proposal
@pytest.mark.parametrize("text, lang, val, reply_text", [
    ("give me the buck converter regulating 66 V at its output", "en", "66 V",
     "The output must stay below the 48 V input. Do you want 48 V or a lower value?"),
    ("pon el buck entregando 81 V a la salida", "es", "81 V", "La salida debe quedar bajo los 48 V de entrada."),
])
def test_an_out_of_range_value_of_the_user_is_named_before_the_limit(text, lang, val, reply_text):
    num = float(val.split()[0])
    ops = [{"op": "set_plant", "plant": "buck_v1"}, {"op": "set_controller", "controller_type": "PI"},
           {"op": "set", "field": "buck_vout_ref_v", "value": num, "unit": "V", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply(reply_text))
    res = turn(a, text)
    assert a.state.proposal is None and not launches(a)
    assert res.text.startswith(("You asked for " if lang == "en" else "Pediste ") + val) and "48 V" in res.text and "?" in res.text
    assert any(e.get("what") == "invalid_user_value" for e in kinds(a, "postprocess"))


@pytest.mark.direct_proposal
def test_an_out_of_range_value_is_named_once_even_when_the_model_named_it():
    ops = [{"op": "set_plant", "plant": "buck_v1"}, {"op": "set_controller", "controller_type": "PI"},
           {"op": "set", "field": "buck_vout_ref_v", "value": 66, "unit": "V", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)),
              reply("66 V is above the 48 V input of the buck. Which output do you want?"))
    res = turn(a, "give me the buck converter regulating 66 V at its output")
    assert res.text.count("66") == 1 and "?" in res.text  # the draft-number filter drops the model's copy; SPADE names it once


# --- round 2026-12-23 (bank G causes pk08 / g44; phrasings written for these tests) -----------------------------------------
@pytest.mark.parametrize("text, pct", [("the DC machine at 90 rad/s, loaded to 45 %", 45), ("motor DC a 90 rad/s cargado al 45 %", 45)])
def test_loaded_to_a_percentage_is_read_as_a_load_percentage_and_salvaged(text, pct):
    ops = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set", "field": "omega_ref_rad_s", "value": 90, "unit": "rad/s", "origin": "user"},
           {"op": "set", "field": "load_torque_nm", "value": 7.2, "unit": "N*m", "origin": "user"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("ok"), reply("ok"), reply("ok"))
    turn(a, text)
    v = a.state.draft.base.get("load_torque_nm") or a.state.draft.preset.get("load_torque_nm")
    assert v is not None and v.unit == "%" and v.value == pct and v.origin == "user"


@pytest.mark.direct_proposal
def test_a_reply_emptied_by_the_internal_name_filter_points_to_the_documentation_card():
    from driveflow.assistant import answer

    a = agent(reply("", call("search_docs", query="order of the assistant tools")),
              reply("propose_experiments, then run_experiments."), reply(""), reply(""))
    res = turn(a, "which assistant step has to come first before the launch tool")
    assert res.text == answer.CARD_ONLY["en"] and "could not produce" not in res.text
    assert any(c.get("tool") == "search_docs" and c.get("lines") for c in res.cards)


def test_unsetting_a_field_that_is_not_set_does_not_sink_the_patch():
    led = Ledger()
    led.add_user_message(1, "afina el PI del PMG 132 con poco sobrepaso")
    d = Draft()
    r = d.patch([{"op": "set_plant", "plant": "dc_pmg132_v2"}, {"op": "unset", "field": "dc_supply_v"},
                 {"op": "set", "field": "duration_s", "value": 1, "unit": "s", "origin": "default"}], led)
    assert r["ok"] and not r["errors"] and d.plant == "dc_pmg132_v2"
