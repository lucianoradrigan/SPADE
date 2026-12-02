"""C5 (round 2026-12-01): the requirements spade doctor warns about are the ones docs/HARDWARE.md publishes (measured)."""

import re
from pathlib import Path

from driveflow import doctor

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "HARDWARE.md").read_text(encoding="utf-8")


def _row(name: str) -> str:
    return next(line for line in DOC.splitlines() if line.startswith(f"| {name} |"))


def test_ram_row_matches_doctor():
    row = _row("RAM")
    assert f"{doctor.REQUIREMENTS['ram_gb_min']:.0f} GB" in row.split("|")[2]
    assert f"{doctor.REQUIREMENTS['ram_gb_recommended']:.0f} GB" in row.split("|")[3]


def test_gpu_row_matches_doctor():
    row = _row("GPU")
    m = re.search(r"at least (\d+) GB of VRAM", row)
    assert m and float(m.group(1)) == doctor.REQUIREMENTS["vram_gb_recommended"]


def test_the_doc_says_what_was_not_measured():
    assert "## Not measured" in DOC and "Apple Silicon" in DOC and "Windows" in DOC
