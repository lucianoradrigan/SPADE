"""PLAN_V040 B4: the usage path's deterministic query rewriting (glossary.py)."""
from driveflow.assistant.pipeline import glossary


def test_spanish_words_are_mapped_to_the_documentation_words():
    qs = glossary.queries("¿Cómo repito una corrida con la misma semilla?")
    assert qs[0].startswith("¿Cómo")
    assert any("reproduce" in q and "seed" in q for q in qs)


def test_paraphrases_get_a_focused_query():
    assert "spade gui" in glossary.queries("How do I start the SPADE graphical interface?")


def test_unknown_words_stay_and_queries_are_unique():
    qs = glossary.queries("Modbus PLC")
    assert len(qs) == len(set(qs))
    assert "Modbus PLC" in qs
