"""AI-N75 (2026-12-19, found by the real retest of F0.2 on the v0.5.0 candidate): "quiero usar el PLCS plan estudio pero no
se como, me das un resumen y un ejemplo" got the PLECS usage card AND "Ejemplos listos: Tuning Studio". PLECS Plant
Studio has no examples; it tied with Tuning Studio in the usage index (shared word "estudio") and was left out of the
ranking, so Tuning Studio won alone. A page named without examples is never replaced by another page's examples."""

import pytest

from driveflow.assistant import examples as X
from tests.assistant.test_f2_propose_with_nominals import agent, reply

PLCS = "quiero usar el PLCS plan estudio pero no se como, me das un resumen y un ejemplo"


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path))


def test_a_page_without_examples_is_not_replaced_by_another():
    assert X.pages_named(PLCS) == []
    assert X.answer_for(PLCS, "es") is None


@pytest.mark.parametrize("text,page", [("dame un ejemplo de Tuning Studio", "tuning_studio"), ("un ejemplo del motor DC", "dc_motor"),
                                       ("give me an example for the buck converter", "dcdc_converters")])
def test_pages_with_examples_still_get_theirs(text, page):
    assert X.pages_named(text) == [page]


def test_the_whole_turn_shows_no_examples_of_another_page():
    a = agent(reply("PLECS Plant Studio trae modelos externos de circuitos a SPADE."))
    res = a.user_turn(PLCS)
    pages = {c.get("page") for c in res.cards if c.get("tool") == "examples"}
    assert "tuning_studio" not in pages and not pages, res.cards
    assert any(c.get("page") == "plecs_plant_studio" for c in res.cards)
