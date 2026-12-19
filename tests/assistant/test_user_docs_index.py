"""Plan 2026-12-19, F0.3: the index the assistant searches holds only user documentation. Luciano's test showed
"macro_fase_B2…" as a source; plans, patch notes, audits, maintainer checklists and Spanish development notes are out."""

import re

from driveflow.assistant import catalog

INTERNAL = re.compile(r"macro_fase|patch\d|planning/|audit|archive/|proposed_agent|BACKLOG|INSTRUCTIONS|design|addendum|RELEVAMIENTO|"
                      r"BENCHMARKS|RELEASING|BETA_CHECKLIST|BETA_INVITATION|STAGE\d_CLOSURE|SIMULATION_STABILITY", re.I)
SPANISH = re.compile(r"\b(que|para|los|las|del|una|con|por|como|está|también)\b", re.I)


def test_no_internal_document_is_indexed():
    bad = [f for f in catalog.indexed_files() if INTERNAL.search(f)]
    assert not bad, bad


def test_indexed_documents_are_in_english():
    for f in catalog.indexed_files():
        text = (catalog.REPO / f).read_text(encoding="utf-8")
        words = len(text.split())
        assert len(SPANISH.findall(text)) < 0.02 * words, f


def test_only_the_latest_release_notes_are_indexed():
    notes = [f for f in catalog.indexed_files() if "RELEASE_NOTES" in f]
    assert len(notes) == 1


def test_internal_words_find_nothing_and_findings_by_id_still_do():
    assert catalog.search_docs(None, "macro fase B2 DPC deployment")["hits"] == []
    assert any(h["file"] == "docs/AI_TECHNICAL_AUDIT.md" for h in catalog.search_docs(None, "AI-N40 trained envelope")["hits"])
