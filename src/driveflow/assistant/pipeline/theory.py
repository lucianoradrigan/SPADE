"""Stage 5 of the pipeline engine: the theory base (PLAN_V040 B6; ``docs/assistant/DESIGN_pipeline.md`` §1.6).

``docs/assistant/theory/*.yaml``: one entry per frequent concept, with these fields:
- ``id``, ``title``;
- ``kind``: general_term | spade_concept;
- ``en``, ``es``: 4–6 sentences each;
- ``synonyms``: en and es names;
- ``sources``: repository paths, required for a spade_concept;
- ``reviewed``: false until Luciano reviews the entry (D6).

Retrieval is deterministic: the entry whose name or synonym appears in the question, longest first. An entry is shown
labelled as general background.
"""

from __future__ import annotations

import functools
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / "docs/assistant/theory"


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return " " + re.sub(r"[^0-9a-z]+", " ", t).strip() + " "


@functools.lru_cache(maxsize=1)
def entries() -> tuple:
    import yaml

    out = []
    for p in sorted(BASE.glob("*.yaml")):
        e = yaml.safe_load(p.read_text(encoding="utf-8"))
        e["path"] = str(p.relative_to(ROOT))
        out.append(e)
    return tuple(out)


def lookup(text: str) -> dict | None:
    """The entry the question names (longest name or synonym found), or None."""
    t = _norm(text)
    best, size = None, 0
    for e in entries():
        for name in [e.get("title", ""), *e.get("synonyms", [])]:
            n = _norm(name)
            if len(n) > 2 and n in t and len(n) > size:
                best, size = e, len(n)
    return best
