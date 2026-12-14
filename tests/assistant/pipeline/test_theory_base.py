"""B6 (PLAN_V040): the theory base's contract (D6: never reviewed by the code; SPADE claims cite the repository)."""

import re
from pathlib import Path

from driveflow.assistant.pipeline import theory

ROOT = Path(__file__).resolve().parents[3]


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def test_entries_are_complete_unreviewed_and_cite_sources():
    es = theory.entries()
    assert len(es) >= 40
    for e in es:
        assert e["reviewed"] is False, e["id"]
        assert e["kind"] in ("general_term", "spade_concept")
        for lang in ("en", "es"):
            assert 4 <= len(sentences(e[lang])) <= 6, (e["id"], lang)
        if e["kind"] == "spade_concept":
            assert e["sources"] and all((ROOT / s).exists() for s in e["sources"]), e["id"]


def test_lookup_is_deterministic_and_prefers_the_longest_name():
    assert theory.lookup("What does integrator windup do to a step response?")["id"] == "integrator_windup"
    assert theory.lookup("¿Qué es la transformada de Clarke?")["id"] == "clarke_transform"
    assert theory.lookup("Tell me a joke") is None
