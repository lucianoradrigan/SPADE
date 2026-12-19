"""Round 2026-12-15, T3.2 (D4): the pipeline's glossary in the agent's search_docs. Queries written for these tests (none
from the reserved request sets)."""

from driveflow.assistant import catalog, search_glossary
from driveflow.assistant.core.policy import SessionState


def test_spanish_words_are_mapped_and_paraphrases_focused():
    qs = search_glossary.translated("¿Dónde configuro el modelo en la nube?")
    assert any("cloud" in q for q in qs) and "cloud models" in qs
    assert search_glossary.translated("results") == []


def test_a_spanish_query_without_own_hits_finds_the_documentation_through_the_glossary():
    r = catalog.search_docs(SessionState(), "¿Dónde configuro el modelo en la nube?")
    assert r["hits"] and r.get("translated_with") == "cloud models"


def test_a_query_with_its_own_hits_is_not_translated():
    r = catalog.search_docs(SessionState(), "cloud model providers")  # plan 2026-12-19 F0.3: user docs only
    assert r["hits"] and "translated_with" not in r


def test_no_unrelated_hits_when_the_translation_covers_nothing():
    for q in ("¿Puedo cambiar el color de fondo del asistente?", "¿Cómo exporto mis informes a un archivo de Word?"):
        r = catalog.search_docs(SessionState(), q)
        assert r["hits"] == [] and "translated_with" not in r, q
