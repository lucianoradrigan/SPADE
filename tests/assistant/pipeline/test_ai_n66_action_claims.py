"""AI-N66 (Luciano 2026-12-15): the writer's text may not claim an action (launch, save, change, start) that is not in the
turn's facts; if it does, the deterministic template is used."""

import pytest

from driveflow.assistant.core import llm
from driveflow.assistant.pipeline import writer
from driveflow.assistant.pipeline.executor import Facts


@pytest.mark.parametrize("text,kind", [
    ("Once these details are given, the simulation will start automatically.", "launch"),
    ("I have launched the experiment.", "launch"),
    ("La simulación se iniciará en cuanto confirmes los valores.", "launch"),
    ("He guardado tu configuración.", "save"),
    ("I have changed the speed reference to the value you gave.", "change"),
    ("Hemos actualizado el borrador con tus valores.", "change"),
])
def test_claims_without_the_action_in_the_facts_are_caught(text, kind):
    assert kind in writer.unsupported_actions(text, Facts("ask_values", "en"))


def test_claims_backed_by_the_facts_pass():
    f = Facts("launched", "en", tools_used=["run_experiments"])
    assert writer.unsupported_actions("The experiment has been launched; it will run in the background.", f) == []
    g = Facts("ask_values", "en", tools_used=["update_draft"], recorded=[{"field": "duration_s"}])
    assert writer.unsupported_actions("I have updated the duration you gave.", g) == []


def test_a_neutral_question_is_not_a_claim():
    assert writer.unsupported_actions("Which controller do you want: FOC_MTPA or FOC_naive?", Facts("ask_values", "en")) == []
    assert writer.unsupported_actions("¿Qué duración quieres para la simulación?", Facts("ask_values", "es")) == []


def test_the_writer_falls_back_to_the_template_on_a_claim():
    class A:
        client = llm.ReplayClient({"format": 1, "exchanges": [{"request": {"messages": [], "tools": [], "seed": 0}, "reply": {
            "message": {"role": "assistant", "content": "Please choose a controller. Once you do, the simulation will start automatically."}}}]},
            strict=False)
        seed = 0
    f = Facts("ask_values", "en", plant="pmsm_v1", missing=[{"field": "controller_type", "unit": None, "why": "choose one"}])
    w = writer.write(A(), f, "Simulate the PMSM for 0.2 s.", [])
    assert w.by == "template" and "start automatically" not in w.text and any(x.startswith("action_claim") for x in w.failed_guards)
