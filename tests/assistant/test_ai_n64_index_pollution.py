"""AI-N64 (2026-12-15): measurement outputs must never be searchable by search_docs.

A1's F1.13 run (PLAN_V040) wrote its review file into docs/; the next run's search returned the model's own earlier
answers quoted there. These tests fail if (1) any indexed file lies under the measurement folder, (2) a measurement
script's output path points into an indexed location, or (3) a file in docs/ outside docs/audit/ looks like a
measurement output.
"""
from __future__ import annotations

import re
from pathlib import Path

from driveflow.assistant import catalog

REPO = Path(__file__).resolve().parents[2]
#: names that only measurement runs produce (review files, raw dumps, gate reports, per-seed results)
GENERATED_NAME = re.compile(r"(_review\.md|REVIEW\.md|_raw\.json|_gates\.(md|json)|_results?(_v\d+)?\.md|_vs_base\.json)$")


def _indexed_files() -> set[str]:
    return {path for path, _section, _para in catalog._doc_paragraphs()}


def test_no_indexed_file_is_under_the_measurement_folder():
    bad = sorted(f for f in _indexed_files() if f.startswith(catalog.MEASUREMENT_DIR))
    assert not bad, f"measurement files are indexed: {bad[:5]}"


def test_no_generated_file_outside_the_measurement_folder_is_indexed():
    bad = sorted(f for f in _indexed_files() if GENERATED_NAME.search(f))
    assert not bad, f"generated-looking files are indexed: {bad[:5]}"


def test_measurement_scripts_write_only_under_the_measurement_folder():
    """Every literal output folder under docs/ in experiments/ and scripts/ is inside docs/audit/ (not indexed)."""
    literal = re.compile(r'"(docs/[A-Za-z0-9_./-]+)"|(?:ROOT|REPO)\s*/\s*"docs"\s*/\s*"([A-Za-z0-9_.-]+)"')
    bad = []
    for f in list((REPO / "experiments").glob("*.py")) + list((REPO / "scripts").glob("*.py")):
        for m in literal.finditer(f.read_text(encoding="utf-8", errors="replace")):
            path = m.group(1) or f"docs/{m.group(2)}"
            write_like = path.endswith("/") or "." not in Path(path).name or GENERATED_NAME.search(path)
            if write_like and not catalog.EXCLUDED_DOCS.match(path.rstrip("/") + "/x.md"):
                bad.append(f"{f.name}: {path}")
    assert not bad, f"measurement output paths inside the index: {bad[:8]}"


def test_a_file_written_into_the_measurement_folder_is_not_searchable(tmp_path, monkeypatch):
    target = REPO / catalog.MEASUREMENT_DIR / "ai_n64_probe_review.md"
    target.write_text("# probe\n\nzzqprobeword appears only in this generated file\n", encoding="utf-8")
    try:
        assert all("ai_n64_probe" not in f for f in _indexed_files())
    finally:
        target.unlink()
