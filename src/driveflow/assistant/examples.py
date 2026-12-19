"""Plan 2026-12-19, F1: the library of ready examples (``configs/examples.yaml``). Deterministic, no LLM.

An example is a complete, validated configuration of a page (a Scenario, a set of Scenarios, a Tuning Studio objective
or a diagnosis Scenario) with a short explanation, or, for a tool without a simulation of its own, a step-by-step guide
from the map and the code. The assistant shows them as cards with two actions: "prepare" (fill the draft and show the
proposal, F2) and "open_page" (open the page configured with it, F4). Nothing is launched from an example."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
LIBRARY = REPO / "configs/examples.yaml"
SOURCE = "configs/examples.yaml (ready examples, reviewed: false)"
LABELS = {"prepare": {"en": "Prepare in the draft", "es": "Preparar en el borrador"},
          "open_page": {"en": "Open in the page", "es": "Abrir en la página"}}
TITLE = {"en": "Ready examples: {page}", "es": "Ejemplos listos: {page}"}
GUIDE_TITLE = {"en": "Step by step: {name}", "es": "Paso a paso: {name}"}


@lru_cache(maxsize=1)
def library() -> list:
    return yaml.safe_load(LIBRARY.read_text(encoding="utf-8"))["examples"]


def get(example_id: str) -> dict | None:
    return next((e for e in library() if e["id"] == example_id), None)


def for_page(page: str) -> list:
    return [e for e in library() if e.get("page") == page and e["kind"] != "guide"]


def guide_for(feature: str) -> dict | None:
    return next((e for e in library() if e["kind"] == "guide" and e.get("feature") == feature), None)


def pages() -> list:
    return sorted({e["page"] for e in library() if e["kind"] != "guide"})


def scenarios(ex: dict) -> list:
    """The Scenarios of a simulated example (one, or several for a comparison), validated by Scenario itself."""
    from driveflow.datagen.scenario import Scenario

    if ex["kind"] not in ("scenario", "diagnosis"):
        return []
    rows = ex.get("scenarios") or [ex["params"]]
    return [Scenario(scenario_id=f"example_{ex['id']}_{i}", **row) for i, row in enumerate(rows)]


def _page_name(page: str) -> str:
    from driveflow.assistant import feature_match as fm

    return (fm.features().get(page) or {}).get("name", page)


def card(page: str, lang: str) -> dict | None:
    """The examples card of a page: one line per example and its two actions each."""
    exs = for_page(page)
    if not exs:
        return None
    actions = []
    for e in exs:
        actions += [{"kind": k, "example": e["id"], "page": page, "label": f"{LABELS[k][lang]}: {e['title'][lang]}"} for k in ("prepare", "open_page")]
    return {"tool": "examples", "page": page, "title": TITLE[lang].format(page=_page_name(page)), "source": SOURCE,
            "lines": [f"{e['title'][lang]}: {e['explain'][lang].split('. ')[0].rstrip('.')}." for e in exs], "actions": actions,
            "examples": [e["id"] for e in exs]}


def guide_card(feature: str, lang: str) -> dict | None:
    g = guide_for(feature)
    if not g:
        return None
    from driveflow.assistant import feature_match as fm

    name = (fm.features().get(feature) or {}).get("name", g["title"][lang])
    actions = [{"kind": "open_page", "example": g["id"], "page": g["page"], "label": LABELS["open_page"][lang]}] if g.get("page") else []
    return {"tool": "guide", "feature": feature, "title": GUIDE_TITLE[lang].format(name=name), "source": SOURCE,
            "lines": [f"{i}. {s}" for i, s in enumerate(g["steps"][lang], 1)], "actions": actions}


def explanation(example_id: str, lang: str) -> dict | None:
    """Title, explanation and what to change, for the floating panel (F5) and the page notice (F4)."""
    e = get(example_id)
    if not e:
        return None
    if e["kind"] == "guide":
        return {"title": e["title"][lang], "text": "", "steps": e["steps"][lang], "explore": []}
    return {"title": e["title"][lang], "text": e["explain"][lang], "steps": [], "explore": e.get("explore", {}).get(lang, [])}
