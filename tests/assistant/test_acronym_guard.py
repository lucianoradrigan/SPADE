"""AI-N69 (hotfix v0.4.1, H3): SPADE's expansions of DPC and MPC in the final text (assistant/acronyms.py). The texts
were written for these tests (H3 of the hotfix instructions); none comes from an evaluation set."""

import pytest

from driveflow.assistant import acronyms, catalog, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def reply(content=""):
    return {"request": {"messages": [], "tools": [], "seed": 0},
            "reply": {"message": {"role": "assistant", "content": content}, "prompt_eval_count": 3, "eval_count": 2}}


def test_guard_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["acronym_expansions"] and not GUARDS_OFF["acronym_expansions"]


@pytest.mark.parametrize("text,lang,bad", [
    ("El VSC usa DPC (Direct Power Control) para regular la red.", "es", "Direct Power Control"),
    ("SPADE uses Discontinuous Position Control (DPC) on the VSC.", "en", "Discontinuous Position Control"),
    ("El controlador es Control Predictivo de Momento (DPC), entrenado offline.", "es", "Control Predictivo de Momento"),
    ("SPADE's DPC is Direct Power Control.", "en", "Direct Power Control"),
    ("The DC motor uses MPC (Motor Position Control).", "en", "Motor Position Control"),
])
def test_wrong_expansions_are_replaced(text, lang, bad):
    out, fixed = acronyms.fix(text, lang)
    assert bad not in out and fixed and acronyms.EXPANSION["DPC" if "DPC" in text or "Direct" in text else "MPC"][lang].lower() in out.lower()


@pytest.mark.parametrize("text,lang", [
    ("El controlador es control predictivo diferenciable (DPC).", "es"),
    ("Model Predictive Control (MPC) solves a QP.", "en"),
    ("Usa MPC (control predictivo por modelo).", "es"),
    ("Direct power control is not what SPADE implements; SPADE's DPC is differentiable predictive control.", "en"),
    ("DPC no es direct power control: en SPADE es control predictivo diferenciable.", "es"),
])
def test_correct_text_and_clarifications_are_kept(text, lang):
    assert acronyms.fix(text, lang) == (text, [])


def test_line_breaks_survive():
    out, _ = acronyms.fix("SPADE's DPC is Direct Power Control.\n\nIt runs on the VSC.", "en")
    assert out.endswith(".\n\nIt runs on the VSC.")


def test_a_question_about_direct_power_control_gets_the_clarification():
    out, fixed = acronyms.fix("Direct power control uses a switching table.", "en", "what is direct power control?")
    assert out.startswith("Direct power control uses a switching table.") and out.endswith(acronyms.CLARIFY["en"])


def test_the_agent_applies_it():
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("En SPADE, el VSC usa DPC (Direct Power Control).")] * 4}, strict=False),
              ALL, guards=DEFAULT_GUARDS)
    res = a.user_turn("¿qué controlador usa el VSC?")
    assert "Direct Power Control" not in res.text and "control predictivo diferenciable" in res.text
