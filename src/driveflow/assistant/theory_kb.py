"""The theory base as a source of the agent's documentation search (round 2026-12-15, T6, D5).

``docs/assistant/theory/*.yaml`` holds one entry per frequent concept. It was written for the pipeline engine (PLAN_V040 B6), and the same files are used here. Each entry has:
- ``id``, ``title``, ``kind``, ``synonyms``;
- ``en``, ``es``: the text in each language;
- ``sources``;
- ``reviewed``.

**Luciano's rule (D5):**
- An entry he marked ``reviewed: true`` may be a source of ``search_docs``: a hit with file and section, as any document.
- An entry not reviewed is never a source. If the question names it, its text is returned apart, labelled as general background that is not SPADE's documentation.

No entry is marked reviewed by Claude Code.

Retrieval is deterministic: the entry whose title or synonym appears in the query, longest first (as in the pipeline).
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BASE = REPO / "docs/assistant/theory"
UNREVIEWED_LABEL = "General background (not reviewed; not SPADE's documentation)"


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return " " + re.sub(r"[^0-9a-z]+", " ", t).strip() + " "


def entries(base: Path | None = None) -> list:
    import yaml

    base = base or BASE
    out = []
    for p in sorted(base.glob("*.yaml")):
        e = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        try:
            e["path"] = str(p.relative_to(REPO))
        except ValueError:
            e["path"] = str(p)
        out.append(e)
    return out


def lookup(text: str, base: Path | None = None) -> dict | None:
    """The entry the text names (the longest title or synonym found), or None."""
    t = _norm(text)
    best, size = None, 0
    for e in entries(base):
        for name in [e.get("title", ""), *e.get("synonyms", [])]:
            n = _norm(name)
            if len(n) > 2 and n in t and len(n) > size:
                best, size = e, len(n)
    return best


def is_reviewed(entry: dict) -> bool:
    return entry.get("reviewed") is True


def as_hit(entry: dict, lang: str = "en") -> dict:
    """A reviewed entry as a search_docs hit (file and section, like any document)."""
    return {"file": entry["path"], "section": entry.get("title", entry.get("id", "")), "snippet": str(entry.get(lang) or entry.get("en", ""))[:600],
            "reviewed": True}


def as_context(entry: dict, lang: str = "en") -> dict:
    """An unreviewed entry, apart from the hits and labelled: general background, never a source."""
    return {"label": UNREVIEWED_LABEL, "title": entry.get("title", ""), "text": str(entry.get(lang) or entry.get("en", "")), "reviewed": False}
