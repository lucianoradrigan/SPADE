"""Plan 2026-12-19, F0.2: requests for help written as a wish or with extra request words are usage questions, and
find their page ("quiero usar el PLECS studio" answered that SPADE is independent from PLECS; Luciano's DC motor case)."""

import pytest

from driveflow.assistant import usage


@pytest.mark.parametrize("text, page", [
    ("quiero usar el PLECS studio", "plecs_plant_studio"),
    ("I want to use PLECS", "plecs_plant_studio"),
    ("no se como usar el tuning studio", "tuning_studio"),
    ("cómo utilizo el DC motor? dame ejemplo de utilizaciones? qué parámetros ponerle?", "dc_motor"),
])
def test_help_requests_are_usage_questions_and_find_their_page(text, page):
    assert usage.is_usage_question(text)
    assert usage.match_pages(text)[0] == page


@pytest.mark.parametrize("text", ["what is field oriented control", "simula el motor dc a 200 rad/s", "qué es MPC"])
def test_theory_and_configuration_are_not_usage_questions(text):
    assert not usage.is_usage_question(text)
