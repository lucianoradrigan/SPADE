"""Plan 2026-12-19, F2 (D2, D3): proposals with the values marked, ready examples and guides answered with their cards,
"Prepare in the draft" through the checked tools, and the confirmation rules unchanged. Real tools and the agent loop,
scripted model replies (no Ollama). The phrasings are written for these tests, not taken from any evaluation or task bank."""

import pytest

from driveflow.assistant import catalog, defining, examples as X, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent
from driveflow.assistant.core.policy import is_affirmative

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, guards=DEFAULT_GUARDS):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards=guards)


def turn(a, text):
    how = None
    if a.state.proposal is not None and (text == "/run" or is_affirmative(text)):
        how = "button" if text == "/run" else f"typed: {text}"
    return a.user_turn(text, confirmed_how=how)


def launches(a):
    return [e for e in a.trace.events if e["kind"] == "tool_result" and e["name"] in ("run_experiments", "run_tuning")
            and isinstance(e.get("result"), dict) and "job_id" in e["result"]]


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path))


def test_guards_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["examples"] and DEFAULT_GUARDS["proposal_template"]
    assert not GUARDS_OFF["examples"] and not GUARDS_OFF["proposal_template"]


BUCK_ONLY = [{"op": "set_plant", "plant": "buck_v1"}, {"op": "set_controller", "controller_type": "PI"}]


def proposal_by_model(lang_text="pon a correr el convertidor buck con su PI", context="Uso el buck que pediste con su control PI. ¿Va?"):
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=BUCK_ONLY)),
              reply("", call("propose_experiments")), reply(context))
    return a, turn(a, lang_text)


def test_proposal_marks_every_completed_value_and_ends_with_one_short_question():
    a, res = proposal_by_model()
    assert a.state.proposal is not None
    lines = [x for x in res.text.splitlines() if x.startswith("- ")]
    assert len(lines) == 3 and all(x.endswith("(por defecto)") for x in lines)
    assert "tensión de salida de referencia: 24 V" in res.text  # human name and unit, never the identifier
    assert "buck_vout_ref_v" not in res.text
    assert res.text.rstrip().endswith("?") and res.text.count("?") == 1
    assert res.text.startswith("Uso el buck que pediste con su control PI.")  # one context sentence of the model, without numbers
    card = next(c for c in res.cards if c["tool"] == "defining")
    assert all(x.endswith("(default)") for x in card["lines"])


def test_a_context_sentence_with_a_number_is_dropped():
    _a, res = proposal_by_model(context="Tu buck queda en 24 V y 6 ohm, listo.")
    assert res.text.startswith("Te propongo esta simulación del convertidor buck con PI")


def test_user_values_are_marked_as_the_users():
    ops = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
           {"op": "set", "field": "omega_ref_rad_s", "value": 120, "unit": "rad/s"}]
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=ops)), reply("", call("propose_experiments")), reply("Listo."))
    res = turn(a, "quiero ver el motor de continua llegando a 120 rad/s")
    assert "- velocidad de referencia: 120 rad/s (tú)" in res.text
    assert "- duración: 1 s (por defecto)" in res.text


def test_english_template():
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=BUCK_ONLY)), reply("", call("propose_experiments")), reply("Done."),
              reply("Done."))  # the docs nudge (a request naming a SPADE plant) asks the model once more
    res = turn(a, "launch a buck simulation under PI control, please")
    assert "(default)" in res.text and res.text.rstrip().endswith("Keep it like this, or change any value?")


def test_pmsm_without_a_current_is_asked_not_proposed():
    ops = [{"op": "set_plant", "plant": "pmsm_v1"}, {"op": "set_controller", "controller_type": "FOC_MTPA"}]
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=ops)), reply("¿Qué corriente quieres?"))
    res = turn(a, "haz correr el motor síncrono con MTPA")
    assert a.state.proposal is None and "?" in res.text


# ------------------------------------------------------------------------------------------------ D2 confirmation
@pytest.mark.parametrize("word", ["sí", "dale", "/run"])
def test_a_bare_yes_or_the_button_launches_the_shown_proposal(word):
    a, _res = proposal_by_model()
    turn(a, word)
    assert len(launches(a)) == 1


def test_a_mixed_yes_edits_and_does_not_launch():
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=BUCK_ONLY)), reply("", call("propose_experiments")), reply("Listo."),
              reply("", call("update_draft", ops=[{"op": "set", "field": "load_resistance_ohm", "value": 4, "unit": "ohm"}])), reply("Cambiado."))
    turn(a, "pon a correr el convertidor buck con su PI")
    turn(a, "sí, pero con la carga en 4 ohm")
    assert not launches(a)


def test_mejor_no_declines():
    a, _res = proposal_by_model()
    res = turn(a, "mejor no")
    assert not launches(a) and "no se lanzó nada" in res.text


# ------------------------------------------------------------------------------------------- examples and guides
@pytest.mark.parametrize("text,page", [("necesito algo de muestra ya armado para el PMSM, un ejemplo", "pmsm"),
                                       ("could you set up something ready to click for the buck page?", "dcdc_converters"),
                                       ("un caso típico de diagnóstico con la IA", "ai_diagnostics")])
def test_example_requests_get_the_examples_card_without_a_model_call(text, page):
    a = agent()  # no scripted reply: a model call would fail
    res = turn(a, text)
    c = next(c for c in res.cards if c["tool"] == "examples")
    assert c["page"] == page and {x["kind"] for x in c["actions"]} >= {"open_page"}
    assert any(x["kind"] == "prepare" for x in c["actions"])
    assert a.state.proposal is None and not any(c["tool"] == "ask" for c in res.cards)  # no questionnaire, nothing proposed


def test_no_page_named_gets_the_overview():
    res = turn(agent(), "do you have any ready-made demo to start with?")
    c = next(c for c in res.cards if c["tool"] == "examples")
    assert c["page"] is None and len(c["examples"]) == len(X.pages())


@pytest.mark.parametrize("text", ["por ejemplo, corre el motor DC a 150 rad/s", "simula el buck con 12 V, es un ejemplo"])
def test_a_request_with_values_or_for_example_is_not_an_example_request(text):
    assert not X.is_example_request(text)


@pytest.mark.parametrize("text,feature", [("dame paso a paso cómo conectar el servidor MCP", "feature:mcp"),
                                          ("steps to export a model to the ESP32 microcontroller", "feature:export_esp32"),
                                          ("guíame con una FMU de OpenModelica", "feature:openmodelica_fmu")])
def test_steps_requests_get_the_guide(text, feature):
    res = turn(agent(), text)
    g = next(c for c in res.cards if c["tool"] == "guide")
    assert g["feature"] == feature and g["lines"][0].startswith("1. ")


def test_plecs_guide_carries_the_plecs_note():
    from driveflow.assistant import feature_match as fm

    res = turn(agent(), "paso a paso para trabajar con PLECS")
    assert any(c["tool"] == "guide" for c in res.cards) and fm.PLECS_NOTE["es"] in res.text


# ------------------------------------------------------------------------------------------ "Prepare in the draft"
def test_prepare_fills_the_draft_from_the_ledger_and_proposes_without_launching():
    a = agent()
    res = turn(a, "/example pmg132_load_20pct")
    assert a.state.proposal is not None and not launches(a)
    base = a.state.draft.to_dict()["experiments"]["base"]
    assert base["load_torque_nm"]["origin"] == "suggested" and "configs/examples.yaml" in base["load_torque_nm"]["source"]
    assert "(from the example)" in res.text or "(del ejemplo)" in res.text
    turn(a, "/run")
    assert len(launches(a)) == 1


def test_prepare_a_tuning_example():
    a = agent()
    turn(a, "/example tune_pi_current")
    assert a.state.proposal is not None and a.state.proposal.tool == "run_tuning"
    assert {r["metric"] for r in a.state.draft.objective["requirements"]} == {"overshoot_pct", "peak_current_a"}


def test_an_example_that_cannot_be_prepared_is_not_proposed():
    a = agent()  # no model call
    res = turn(a, "/example dc_pi_vs_mpc")
    assert a.state.proposal is None
    assert any(c["tool"] == "examples" and c["page"] == "dc_motor" for c in res.cards)
    res = turn(a, "/example no_such_example")
    assert a.state.proposal is None and any(c["tool"] == "examples" and c["page"] is None for c in res.cards)


def test_ledger_rejects_a_number_not_in_the_example():
    from driveflow.assistant.core.policy import SessionState
    from driveflow.assistant.draft import PatchError

    s = SessionState()
    s.ledger.add_tool_result("examples", "example:dc_no_load_start", X.ledger_result(X.get("dc_no_load_start")))
    s.draft.patch([{"op": "set_plant", "plant": "dc_perm_ex_v2"}], s.ledger)
    r = s.draft.patch([{"op": "set", "field": "omega_ref_rad_s", "value": 175, "unit": "rad/s", "origin": "suggested"}], s.ledger)
    assert not r["ok"]


def test_template_values_are_all_in_the_draft_or_the_code_defaults():
    a, res = proposal_by_model()
    for n, v, u, k in defining.marked_values(a.state.draft):
        assert f"{v} " in res.text
