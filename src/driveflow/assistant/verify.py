"""Deterministic check of SPADE names in an answer (AI-N55 v8, change 2, Luciano's D4 of 2026-12-14; the lesson of R4).

Every proper name of SPADE in the model's answer must appear in what SPADE gave the model in this conversation: tool
results, usage cards, or the user's own messages. A sentence that names one that does not appear is removed; the loop
retries once when nothing is left (guard ``verify_names``, removed with v8 change 2; the module is now only the scorer's instrument). No LLM is used.

**What counts as a SPADE name** (``spade_names``):
- a finding ID: ``S-21``, ``AI-N12``;
- a file path or file name: ``docs/VALIDATION_SUMMARY.md``, ``configs/assistant.yaml``, ``runner.py``;
- a term in backticks: ``\\`run_experiments\\```;
- a code identifier: ``snake_case`` with an underscore (``dc_perm_ex_v2``, ``alert_history``), a dotted name
  (``driveflow.jobs``, ``ServerAgent.alert_history``) or a call (``propose_experiments()``);
- a page of SPADE by its title when it has two or more words (``Experiment Runs``, ``Tuning Studio``), or a one-word
  title next to "page" / "página" (``the Monitoring page``);
- a package of SPADE (``driveflow.<package>``).

General engineering words (PI, MPC, FOC, "monitoring") are not SPADE names: theory can use them freely.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache

FINDING = re.compile(r"\b(?:AI-N\d+|AI-\d+|S-\d+)\b")
PATH = re.compile(r"(?<![\w/])(?:[\w.-]+/)+[\w.-]+\.(?:py|md|ya?ml|json|csv|txt|toml|sh)\b|\b[\w-]+\.(?:py|md|ya?ml|json|toml)\b")
TICKS = re.compile(r"`([^`\n]{2,80})`")
SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
DOTTED = re.compile(r"\b[A-Za-z_][\w]*\.[a-z_][\w]*(?:\.[\w]+)*\b")
CALL = re.compile(r"\b([A-Za-z_]\w{2,})\(\)")
SOURCES_LINE = re.compile(r"^\s*[*_]*(?:sources?|fuentes?)[*_]*\s*:[*_]*", re.I)
_PAGE_WORD = r"(?:page|pages|tab|p[aá]gina|p[aá]ginas|pesta[nñ]a)"


@lru_cache(maxsize=1)
def _titles() -> tuple:
    from driveflow.assistant.catalog import load_catalog

    t = [str(e.get("title", "")) for e in load_catalog()["entries"].values() if e.get("kind") == "page"]
    return tuple(sorted({x for x in t if x}, key=len, reverse=True))


def _is_decimal(name: str) -> bool:
    return bool(re.fullmatch(r"[\d.]+", name))


def spade_names(text: str) -> list:
    """The SPADE names in a text, in order of appearance, without repeats."""
    t = text or ""
    found: list = []

    def add(x: str) -> None:
        x = x.strip().strip(".,;:")
        if x and not _is_decimal(x) and x not in found:
            found.append(x)

    for rx in (FINDING, PATH):
        for m in rx.finditer(t):
            add(m.group(0))
    for m in TICKS.finditer(t):
        add(m.group(1))
    for m in SNAKE.finditer(t):
        add(m.group(0))
    for m in DOTTED.finditer(t):
        g = m.group(0)
        if re.search(r"[a-z]\.[a-z_]", g) and not re.fullmatch(r"(e\.g|i\.e|etc|vs)\.?\w*", g, re.I) and ("_" in g or g.startswith("driveflow.") or re.match(r"[A-Z][a-z]+[A-Z]", g)):
            add(g)
    for m in CALL.finditer(t):
        add(m.group(1))
    for title in _titles():
        if " " in title.strip() and re.search(rf"(?<!\w){re.escape(title)}(?!\w)", t):
            add(title)
        elif re.search(rf"(?<!\w){re.escape(title)}\s+{_PAGE_WORD}\b|\b{_PAGE_WORD}\s+(?:de\s+)?{re.escape(title)}(?!\w)", t, re.I):
            add(title)
    return found


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower())


def supported(name: str, sources: str) -> bool:
    s = _norm(sources)
    n = _norm(name)
    if n in s:
        return True
    # a path is supported by its file name, and a file name by a path that ends with it
    base = n.rsplit("/", 1)[-1]
    return "/" in n and base in s


def sources_text(messages: list, cards: list | None = None) -> str:
    """What SPADE gave the model in the conversation: tool results, SPADE's runtime notes (the usage card), the user's
    own messages and the cards of the turn."""
    parts = []
    for m in messages:
        role, content = m.get("role"), m.get("content")
        if role in ("tool", "user") or (role == "system" and "runtime note" in str(content)):
            parts.append(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str))
    for c in cards or []:
        parts.append(json.dumps(c, ensure_ascii=False, default=str))
    return "\n".join(parts)


def check(text: str, sources: str) -> tuple[str, list]:
    """(the text without the sentences that name an unsupported SPADE name, those names). Paragraph breaks are kept."""
    from driveflow.assistant import answer

    bad_all: list = []
    out_units = []
    for unit, sep in answer.units(text or ""):
        m = SOURCES_LINE.match(unit)
        if m:  # the sources line keeps its supported items only
            items = [x.strip() for x in re.split(r"[,;]| y | and ", unit[m.end():]) if x.strip()]
            good = [x for x in items if all(supported(n, sources) for n in spade_names(x))]
            bad_all += [n for x in items if x not in good for n in spade_names(x) if not supported(n, sources) and n not in bad_all]
            if good:
                out_units.append([m.group(0) + " " + ", ".join(good), sep])
            continue
        sents = answer.sentences(unit) if unit.strip() else [unit]
        kept = []
        for s in sents:
            bad = [n for n in spade_names(s) if not supported(n, sources)]
            if bad:
                bad_all += [b for b in bad if b not in bad_all]
            else:
                kept.append(s)
        if kept or not unit.strip():
            out_units.append([" ".join(kept) if unit.strip() else unit, sep])
        elif "\n" in sep and out_units:  # a removed sentence that ended a paragraph passes its break on
            out_units[-1][1] = sep
    cleaned = re.sub(r"\n{3,}", "\n\n", "".join(u + sp for u, sp in out_units)).strip()
    return (cleaned, bad_all) if bad_all else (text, [])
