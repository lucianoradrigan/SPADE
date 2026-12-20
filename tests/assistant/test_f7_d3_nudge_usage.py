"""Plan 2026-12-19, fixes from the F7.3 measurement of the v0.5.0 candidate (f11435d): the model asked for values that
have defaults instead of proposing (D3), and a request for examples showed the examples card without the page's usage
card. Real tools and the agent loop, scripted model replies (no Ollama). The phrasings are written for these tests, not
taken from any evaluation or task bank."""

import pytest

from driveflow.assistant import catalog, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, NOTES, NOTE_PREFIX, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, guards=DEFAULT_GUARDS):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards=guards)


def notes(a):
    return [m["content"] for m in a.messages if m["role"] in ("system", "user") and m["content"].startswith(NOTE_PREFIX)]


def launched(a):
    return any(e["kind"] == "tool_result" and e["name"] in ("run_experiments", "run_tuning") for e in a.trace.events)


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path))


def test_draft_nudge_follows_d3_with_the_template_guard():
    a = agent(reply("", call("set_mode", mode="configuration")), reply("¿Qué duración y qué carga quieres?"),
              reply("", call("update_draft", ops=[{"op": "set_plant", "plant": "buck_v1"}, {"op": "set_controller", "controller_type": "PI"}])),
              reply("", call("propose_experiments")), reply("Uso el buck con su PI."))
    res = a.user_turn("quiero correr el convertidor reductor con control PI")
    assert any(NOTES["draft_d3"] in n for n in notes(a))
    assert not any(NOTES["draft"] in n for n in notes(a))
    assert a.state.proposal is not None and not launched(a)
    assert "(por defecto)" in res.text


def test_draft_nudge_unchanged_without_the_template_guard():
    g = dict(DEFAULT_GUARDS, proposal_template=False)
    a = agent(reply("", call("set_mode", mode="configuration")), reply("¿Qué duración quieres?"), reply("¿Qué duración quieres?"), guards=g)
    a.user_turn("quiero correr el convertidor reductor con control PI")
    assert any(NOTES["draft"] in n for n in notes(a)) and not any(NOTES["draft_d3"] in n for n in notes(a))


def test_single_controller_plant_is_completed_and_proposed_never_launched():
    a = agent(reply("", call("set_mode", mode="configuration")),
              reply("", call("update_draft", ops=[{"op": "set_plant", "plant": "vsc_dpc_v1"}])),
              reply("Necesito la resistencia de carga y la tensión de referencia. ¿Cuáles uso?"))
    res = a.user_turn("quiero simular el inversor trifásico de la plataforma")
    assert a.state.draft.controller_type == "DPC"
    assert sum(1 for c in res.cards if c.get("tool") == "filled") == 1
    assert a.state.proposal is not None and not launched(a)
    assert any(c.get("tool") == "propose_experiments" for c in res.cards)
    assert "(por defecto)" in res.text and res.text.rstrip().endswith("?")


def test_plant_with_several_controllers_is_not_completed():
    a = agent(reply("", call("set_mode", mode="configuration")),
              reply("", call("update_draft", ops=[{"op": "set_plant", "plant": "dc_perm_ex_v2"}])),
              reply("¿Prefieres PI o MPC?"))
    a.user_turn("quiero simular el motor de corriente continua")
    assert a.state.draft.controller_type is None  # never chosen by SPADE when there is a choice
    assert not any(e.get("what") == "fill_single_choice" for e in a.trace.events)


def test_no_completion_when_guards_are_off():
    a = agent(reply("", call("set_mode", mode="configuration")),
              reply("", call("update_draft", ops=[{"op": "set_plant", "plant": "vsc_dpc_v1"}])),
              reply("¿Qué carga uso?"), guards=GUARDS_OFF)
    a.user_turn("quiero simular el inversor trifásico de la plataforma")
    assert a.state.draft.controller_type is None and a.state.proposal is None


@pytest.mark.parametrize("text,page", [("dame un ejemplo listo de la página PMSM", "pmsm"),
                                       ("ejemplos para la página de convertidores DC-DC", "dcdc_converters"),
                                       ("show me a ready example for Tuning Studio", "tuning_studio")])
def test_examples_come_with_the_page_usage_card(text, page):
    a = agent()
    res = a.user_turn(text)
    kinds = [(c.get("tool"), c.get("page")) for c in res.cards]
    assert kinds.index(("usage", page)) < kinds.index(("examples", page))
    assert sum(1 for k in kinds if k == ("usage", page)) == 1


# AI-N76 / AI-N77 (F7.3 rc2, a change of value after a proposal): the stale proposal is proposed again, and a yes for it
# never shows tool or mode names. Nothing is launched without a yes for the current draft.
DC = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
      {"op": "set", "field": "omega_ref_rad_s", "value": 90, "unit": "rad/s"}]
CHANGE = [{"op": "set", "field": "omega_ref_rad_s", "value": 140, "unit": "rad/s"}]


def proposed_then_changed(*after):
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=DC)), reply("", call("propose_experiments")),
              reply("Listo."), reply("", call("update_draft", ops=CHANGE)), *after)
    a.user_turn("pon el motor DC con PI a 90 rad/s")
    first = a.state.proposal.draft_hash
    return a, first


def test_a_change_after_the_proposal_is_proposed_again():
    a, first = proposed_then_changed(reply("Cambiado a lo que pediste."))
    res = a.user_turn("mejor súbelo a 140 rad/s")
    assert a.state.proposal is not None and a.state.proposal.draft_hash == a.state.draft.hash() != first
    assert "140 rad/s (tú)" in res.text and not launched(a)


def test_a_yes_for_a_stale_proposal_shows_no_internal_names_and_does_not_launch():
    g = dict(DEFAULT_GUARDS, auto_propose=False)  # the stale proposal survives the edit turn
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=DC)), reply("", call("propose_experiments")),
              reply("Listo."), reply("", call("update_draft", ops=CHANGE)), reply("Cambiado."), guards=g)
    a.user_turn("pon el motor DC con PI a 90 rad/s")
    a.user_turn("mejor súbelo a 140 rad/s")
    assert a.state.proposal.draft_hash != a.state.draft.hash()
    res = a.user_turn("sí", confirmed_how="typed: sí")
    assert not launched(a)
    for word in ("run_experiments", "set_mode", "mode configuration", "tool ", "available"):
        assert word not in res.text
    assert res.text.startswith("No se lanzó nada") and a.state.proposal.draft_hash == a.state.draft.hash()
    res2 = a.user_turn("sí", confirmed_how="typed: sí")  # a yes for the new proposal launches it
    assert launched(a) and res2.text.startswith("Lanzado")
