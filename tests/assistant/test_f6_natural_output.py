"""Plan 2026-12-19, F6 (docs/assistant/STYLE.md, guard natural_output): up to three context sentences before SPADE's
proposal template, each without numbers or questions; theory asked in 4 to 6 plain sentences. Safety is unchanged."""

from pathlib import Path

import pytest

from driveflow.assistant import cli
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, NOTES
from tests.assistant.test_f2_propose_with_nominals import BUCK_ONLY, agent, call, launches, reply, turn

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path))


def proposal(context, guards=DEFAULT_GUARDS):
    a = agent(reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=BUCK_ONLY)),
              reply("", call("propose_experiments")), reply(context), guards=guards)
    return a, turn(a, "corre el buck con el PI de siempre")


CTX = ("El buck baja la tensión de entrada con un interruptor y un filtro LC. El PI corrige el ciclo de trabajo según el error. "
       "Mira el transitorio al arrancar. Un cuarto comentario sobra.")


def test_guard_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["natural_output"] and not GUARDS_OFF["natural_output"]


def test_up_to_three_context_sentences_are_kept_before_the_template():
    a, res = proposal(CTX)
    assert res.text.startswith("El buck baja la tensión de entrada con un interruptor y un filtro LC. El PI corrige el ciclo de trabajo "
                               "según el error. Mira el transitorio al arrancar.")
    assert "cuarto comentario" not in res.text
    assert res.text.rstrip().endswith("?") and res.text.count("?") == 1 and not launches(a)


def test_context_stops_at_the_first_unsafe_sentence():
    _a, res = proposal("El buck reduce la tensión. Queda en 24 V con 6 ohm. Mira el arranque.")
    assert res.text.startswith("El buck reduce la tensión.") and "Mira el arranque" not in res.text.split("\n")[0]


def test_guard_off_keeps_one_sentence_as_before():
    off = {**DEFAULT_GUARDS, "natural_output": False}
    _a, res = proposal(CTX, guards=off)
    assert res.text.startswith("El buck baja la tensión de entrada con un interruptor y un filtro LC.")
    assert "El PI corrige" not in res.text


def test_theory_note_asks_for_four_to_six_plain_sentences():
    n = NOTES["theory_natural"]
    assert "4 to 6" in n and "no numbers about SPADE" in n and "general background" in n and "bullet" in n


def test_prompt_style_section_and_examples_are_not_evaluation_cases():
    from experiments.holdout import THRESHOLD, load_holdout, similarity

    p = cli.system_prompt()
    assert "Style (docs/assistant/STYLE.md)" in p and "Never run anything before their yes" in p
    ex = p.split("Example of tone (not a real case):", 1)[1].split("Rules", 1)[0]
    texts = [t[-1] for t in load_holdout()]
    for sent in [x for x in ex.replace("\n", " ").split(". ") if x.strip()]:
        assert max(similarity(sent, t) for t in texts) < THRESHOLD, sent
    assert (ROOT / "docs" / "assistant" / "STYLE.md").is_file()
