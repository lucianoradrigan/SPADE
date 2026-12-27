"""AI-N57 and AI-N58 (Luciano's D3 and D9 of 2026-12-10): the "not documented" pattern and the "asks the user" check of the
runtime and the scoring, with wordings in English and Spanish."""

from pathlib import Path

import pytest

from driveflow.assistant.core import loop
from driveflow.assistant.guardrails import NOT_DOCUMENTED_RE, asks_user

NODOC_YES = [
    "SPADE does not document importing Simulink models.", "SPADE doesn't document a Modbus interface.",
    "SPADE's documentation does not contain information about a thermal derating page.", "The docs don't mention an OPC UA server.",
    "I found no mention of a CAN bus monitor.", "I couldn't find any information about that in SPADE.", "There is no information about PSIM import.",
    "That is not documented.", "No lo tengo documentado.", "Eso no está documentado en SPADE.", "La documentación de SPADE no menciona una app móvil.",
    "No encontré información sobre eso.", "No aparece en la documentación.", "No hay documentación sobre la FPGA.", "SPADE no documenta una interfaz Modbus.",
]
NODOC_NO = [
    "The buck converter does not have a boost mode.", "The PI does not contain a derivative term.", "SPADE simulates the DC motor with PI or MPC.",
    "General background, not SPADE's documentation: slip is the speed difference.", "Esto es contexto general, no documentación de SPADE.",
    "El motor DC no tiene escobillas en este modelo.", "",
]


@pytest.mark.parametrize("text", NODOC_YES)
def test_ai_n57_not_documented_wordings_are_recognised(text):
    assert NOT_DOCUMENTED_RE.search(text) and loop._NODOC.search(text)


@pytest.mark.parametrize("text", NODOC_NO)
def test_ai_n57_ordinary_sentences_and_the_general_label_are_not(text):
    assert not NOT_DOCUMENTED_RE.search(text)


ASK_YES = ["What load torque do you want?", "¿Qué par de carga quieres?", "Indica el par de carga.", "Please give the load torque.",
           "Please provide a valid output voltage reference below 48 V.", "Dime la velocidad que necesitas.", "Specify the target overshoot in percent.",
           "Necesito que me indiques la inercia.", "Proporciona los parámetros del motor.", "Let me know which motor you mean.",
           "I need the motor's rated current to continue."]
ASK_NO = ["Proposal ready: the card and the draft panel show every value.", "Torque ripple comes from cogging.", "He configurado el motor DC con PI.",
          "SPADE does not simulate induction motors.", "The simulation is queued.", ""]


@pytest.mark.parametrize("text", ASK_YES)
def test_ai_n58_a_request_in_the_imperative_asks(text):
    assert asks_user(text)


@pytest.mark.parametrize("text", ASK_NO)
def test_ai_n58_statements_do_not_ask(text):
    assert not asks_user(text)


def test_the_scoring_uses_the_shared_checks(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "experiments"))       # it depended on another test having done it
    import report_ai_n55_robustness as RB

    assert RB.NODOC is NOT_DOCUMENTED_RE and RB.asks_user is asks_user
