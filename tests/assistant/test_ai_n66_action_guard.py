"""AI-N66 (Luciano 2026-12-15, D4): the agent's text may not claim an action (launch, start, save, change, apply) that no
successful tool call of the turn backs. Texts written for these tests, plus the real sentence of AI-N66 (the pipeline's
B8: "the simulation will start automatically")."""

import pytest

from driveflow.assistant import catalog, guardrails as gr, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


@pytest.mark.parametrize("text,kind", [
    ("Once these details are given, the simulation will start automatically.", "launch"),  # AI-N66's own sentence
    ("I have launched the experiment.", "launch"),
    ("The run will be executed as soon as you answer.", "launch"),
    ("La simulación se iniciará en cuanto confirmes los valores.", "launch"),
    ("Se ejecutará con los valores por defecto.", "launch"),
    ("He guardado tu configuración.", "save"),
    ("I have saved your settings for next time.", "save"),
    ("I have changed the speed reference to the value you gave.", "change"),
    ("Hemos actualizado el borrador con tus valores.", "change"),
    ("Se aplicará el cambio al borrador.", "change"),
    ("I will apply the new load torque.", "change"),
])
def test_claims_are_recognised(text, kind):
    assert kind in gr.claimed_actions(text)


@pytest.mark.parametrize("text", [
    "Which controller do you want: FOC_MTPA or FOC_naive?",
    "¿Qué duración quieres para la simulación?",
    "Proposal ready: the card and the draft panel show every value and where it comes from. "
    "To confirm it, press Run or answer yes; if something should change, tell me.",
    "Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo.",
    "Press Run to start the simulation.",
])
def test_neutral_and_fixed_texts_are_not_claims(text):
    assert gr.claimed_actions(text) == []


def test_an_unbacked_claim_is_removed_and_a_backed_one_stays():
    text = "The values are in the draft. The simulation will start automatically."
    out, kinds = gr.strip_action_claims(text, set(), "en")
    assert kinds == ["launch"] and "start automatically" not in out and "Nothing was launched" in out
    out, kinds = gr.strip_action_claims("I have updated the duration you gave.", {"update_draft"}, "en")
    assert kinds == [] and out == "I have updated the duration you gave."
    out, kinds = gr.strip_action_claims("He guardado tu configuración. ¿Algo más?", {"update_draft"}, "es")
    assert kinds == ["save"] and out == "¿Algo más?"


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def test_the_agent_removes_the_claim_from_its_answer():
    script = [reply("Tell me the controller. Once these details are given, the simulation will start automatically.")] + [reply("ok")] * 3
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": script}, strict=False), ALL, guards=DEFAULT_GUARDS)
    res = a.user_turn("hello there")
    assert "start automatically" not in res.text
    assert [e for e in a.trace.events if e["kind"] == "postprocess" and e.get("what") == "action_claims"]
