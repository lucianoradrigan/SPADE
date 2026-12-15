"""Round 2026-12-15, T6 (D5): reviewed theory entries are sources of search_docs; unreviewed ones are never sources and
come apart, labelled as general background. Example entries are written in a temporary folder; the real base stays
reviewed: false (no entry is marked reviewed by Claude Code)."""

from pathlib import Path

import yaml

from driveflow.assistant import catalog, theory_kb
from driveflow.assistant.core.policy import SessionState


def _entry(folder: Path, eid: str, title: str, synonyms: list, reviewed: bool) -> None:
    (folder / f"{eid}.yaml").write_text(yaml.safe_dump({
        "id": eid, "title": title, "kind": "general_term", "synonyms": synonyms,
        "en": f"{title} explained in English for the test.", "es": f"{title} explicado en español para la prueba.",
        "sources": [], "reviewed": reviewed, "author": "test"}, allow_unicode=True), encoding="utf-8")


def _base(tmp_path, monkeypatch):
    _entry(tmp_path, "widget_gain", "Widget gain", ["ganancia del widget"], True)
    _entry(tmp_path, "gizmo_ratio", "Gizmo ratio", ["relación del gizmo"], False)
    monkeypatch.setattr(theory_kb, "BASE", tmp_path)


def test_a_reviewed_entry_is_the_first_hit(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    r = catalog.search_docs(SessionState(), "what is the widget gain of a drive")
    assert r["hits"][0]["section"] == "Widget gain" and r["hits"][0]["reviewed"] is True
    assert "general_context" not in r


def test_an_unreviewed_entry_is_never_a_source_and_comes_labelled(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    r = catalog.search_docs(SessionState(), "¿qué es la relación del gizmo en un accionamiento?")
    assert not any("gizmo" in h.get("file", "") for h in r["hits"])
    g = r["general_context"]
    assert g["reviewed"] is False and g["label"] == theory_kb.UNREVIEWED_LABEL and "español" in g["text"]


def test_the_real_base_has_no_reviewed_entry_yet():
    es = theory_kb.entries()
    assert len(es) == 42 and not any(theory_kb.is_reviewed(e) for e in es)
    r = catalog.search_docs(SessionState(), "how does field weakening work in a PMSM")
    assert not any(h.get("reviewed") for h in r["hits"])
