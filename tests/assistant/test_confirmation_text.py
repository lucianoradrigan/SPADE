"""AI-N70 (hotfix v0.4.1, H4): the text after a confirmation word or the Run button comes from fixed templates for the
real state (assistant/confirmation_text.py). The cases follow docs/audit/assistant/conversations_2026-12 (cv02, cv08,
cv12, cv13): after a launch, a repeated "sí", "go ahead", "mejor no". Scripted model replies, no Ollama."""

import pytest

from driveflow.assistant import confirmation_text as ct
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent, Tool

OBJ = {"type": "object", "properties": {}, "additionalProperties": False}
READY_OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
             {"op": "set", "field": "omega_ref_rad_s", "value": 100, "unit": "rad/s"}]


def call(name, **arguments):
    return {"function": {"name": name, "arguments": arguments}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"model": "scripted", "message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def _propose(state):
    p = state.propose("configuration")
    return {"proposed": True, "draft_hash": p.draft_hash, "experiments": state.draft.status()["experiments"]}


def _run(state):
    state.jobs.append({"job_id": f"job-{len(state.jobs) + 1}", "kind": "scenario_sweep", "status": "queued"})
    state.proposal, state.confirmation = None, None
    return {"job_id": state.jobs[-1]["job_id"]}


TOOLS = [Tool("update_draft", "patch", {"type": "object", "properties": {"ops": {"type": "array"}}, "required": ["ops"]},
              lambda state, ops: state.draft.patch(ops, state.ledger)),
         Tool("propose_experiments", "propose", OBJ, _propose), Tool("run_experiments", "run", OBJ, _run)]
GUARDS = {**GUARDS_OFF, "confirmation_text": True, "language_note": True}


def proposed(*more):
    a = Agent(llm.ReplayClient({"format": llm.CASSETTE_FORMAT, "model": "scripted", "exchanges": [
        reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=READY_OPS)), reply("", call("propose_experiments")),
        reply("¿Lanzo 1 experimento?"), *more]}, strict=False), TOOLS, system_prompt="sys", guards=GUARDS)
    a.user_turn("simula el motor DC con PI a 100 rad/s")
    assert a.state.proposal is not None
    return a


def test_guard_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["confirmation_text"] and not GUARDS_OFF["confirmation_text"]


@pytest.mark.parametrize("t,k", [("sí", "yes"), ("dale", "yes"), ("go ahead", "yes"), ("ok", "yes"), ("/run", "yes"), ("Sí!", "yes"),
                                 ("mejor no", "no"), ("mejor no, cancélalo", "no"), ("no", "no"),
                                 ("sí, y que dure 2 s", None), ("¿cuánto tarda?", None), ("simula el motor DC", None)])
def test_reply_kind(t, k):
    assert ct.reply_kind(t) == k


def test_yes_with_a_pending_proposal_launches_without_the_model():
    a = proposed()  # no reply queued: a model call would fail
    r = a.user_turn("sí", confirmed_how="typed: sí")
    assert r.model_calls == 0 and r.text == "Lanzado: job-1. Lo verás en Experiment Runs." and len(a.state.jobs) == 1


def test_the_run_button_launches_in_english():
    a = Agent(llm.ReplayClient({"format": llm.CASSETTE_FORMAT, "model": "scripted", "exchanges": [
        reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=READY_OPS)), reply("", call("propose_experiments")),
        reply("Shall I launch it?")]}, strict=False), TOOLS, system_prompt="sys", guards=GUARDS)
    a.user_turn("simulate the DC motor with a PI at 100 rad/s")
    r = a.user_turn("/run", confirmed_how="button")
    assert r.text == "Launched: job-1. You will see it in Experiment Runs."


@pytest.mark.parametrize("again,lang", [("sí", "es"), ("go ahead", "es"), ("mejor no", "es")])
def test_after_a_launch_nothing_is_pending_and_nothing_is_proposed_again(again, lang):
    a = proposed()
    a.user_turn("sí", confirmed_how="typed: sí")
    r = a.user_turn(again)  # the interface does not mark it: no proposal is pending
    assert r.model_calls == 0 and r.text == ct.TEXT["nothing"][lang] and len(a.state.jobs) == 1 and a.state.proposal is None


def test_go_ahead_with_a_pending_proposal_asks_for_the_button():
    a = proposed()
    r = a.user_turn("go ahead")  # typed without the interface marking it (confirmed_how): not a confirmation (cv08)
    assert r.text == ct.TEXT["pending"]["es"] and a.state.jobs == [] and r.model_calls == 0


def test_no_with_a_pending_proposal_launches_nothing():
    a = proposed()
    r = a.user_turn("mejor no")
    assert r.text == ct.TEXT["declined"]["es"] and a.state.jobs == []


def test_before_any_proposal_a_yes_keeps_the_usual_path():
    a = Agent(llm.ReplayClient({"format": llm.CASSETTE_FORMAT, "model": "scripted", "exchanges": [reply("¿Qué planta quieres usar?")]},
                               strict=False), TOOLS, system_prompt="sys", guards=GUARDS)
    r = a.user_turn("sí")  # answers the assistant's own question
    assert r.text == "¿Qué planta quieres usar?" and r.model_calls == 1


def test_a_yes_with_a_change_keeps_the_models_path():
    more_ops = [{"op": "set", "field": "duration_s", "value": 2, "unit": "s"}]
    a = proposed(reply("", call("update_draft", ops=more_ops), call("run_experiments")), reply("Cambió el borrador; vuelvo a proponer."))
    r = a.user_turn("sí, y que dure 2 s", confirmed_how="typed")
    assert a.state.jobs == [] and r.text == "Cambió el borrador; vuelvo a proponer."


# ---- D2 of plan 2026-12-19 (Luciano): SPADE launches after the confirmation only with a pending proposal whose draft hash
# is the one shown, the button or an unequivocal affirmative of the fixed list; a mixed message is an edit; MCP unchanged.
# "go ahead" joined the fixed list on 2026-12-21 (Luciano); "proceed with it" is still not in it
@pytest.mark.parametrize("text", ["sí, pero cambia la carga", "yes but change the load", "proceed with it", "vale, aunque con 2 s"])
def test_d2_a_mixed_or_unlisted_message_is_not_a_confirmation(text):
    from driveflow.assistant.core.policy import is_affirmative

    assert not is_affirmative(text)


def test_d2_a_mixed_message_edits_and_does_not_launch():
    a = proposed(reply("", call("update_draft", ops=[{"op": "set", "field": "load_torque_nm", "value": 2, "unit": "N*m"}])), reply("Cambié la carga."))
    r = a.user_turn("sí, pero cambia la carga a 2 N·m")  # the interface records no confirmation for it
    assert not a.state.jobs and r.model_calls >= 1


def test_d2_a_yes_for_a_draft_changed_after_the_proposal_does_not_launch():
    a = proposed()
    before = a.state.draft.hash()
    a.state.draft.patch([{"op": "set_controller", "controller_type": "MPC"}], a.state.ledger)
    assert a.state.draft.hash() != before
    r = a.user_turn("sí", confirmed_how="typed: sí")
    assert not a.state.jobs and "Lanzado" not in r.text
