"""SPADE's map, generated from the code (AI-N55 v7, Luciano's D5 of 2026-12-09).

``python scripts/build_spade_map.py`` writes docs/assistant/SPADE_MAP.md and SPADE_MAP.json. With ``--check`` it fails
when the committed files differ from what the code gives today (tests/assistant/test_spade_map.py and the CI).

**Sources**, read from the code and never written by hand:
- **features:** the catalog entries of kind ``feature`` (hotfix v0.4.1, H6): what has no page of its own (PLECS,
  OpenModelica FMUs, fault diagnosis, the edge exports, the assistant's cloud mode, MCP, ``spade doctor``, ``spade gui``,
  the Gymnasium environments).
- **pages:** ``PAGES`` of viz/app.py, read with ``ast`` because importing the app starts Streamlit. The URL is ``/`` +
  the file name, as ``app.py`` sets ``url_path``.
- **modules:** the packages of src/driveflow and the first sentence of each package docstring (``ast``).
- **plants:** ``datagen.plant_catalog.NATIVE_PLANTS``.
- **controllers:** ``Scenario._VALID_PAIRS``.
- **job kinds:** ``jobs.handlers.HANDLERS`` and its labels.
- **assistant tools:** the tool lists of the agent and their descriptions.

**One-line descriptions:** for pages, plants, controllers and jobs, the first sentence of the entry's ``what`` in
configs/assistant_catalog.yaml (its coverage against the code is tested in test_assistant_catalog.py). Otherwise, the
docstring, the handler label or the tool description.

**Spanish names and aliases:** configs/assistant_synonyms.yaml, a fixed table reviewed by hand and never produced by the
LLM. ``expansions()`` turns a query that names an entry, in either language, into the English names to search for.
It is deterministic and uses no LLM.
"""

from __future__ import annotations

import ast
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "src/driveflow"
SYNONYMS = REPO / "configs/assistant_synonyms.yaml"
MAP_MD = REPO / "docs/assistant/SPADE_MAP.md"
MAP_JSON = REPO / "docs/assistant/SPADE_MAP.json"
MAP_MD_REL = "docs/assistant/SPADE_MAP.md"
KINDS = ("page", "feature", "module", "plant", "controller", "job", "tool")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def _first_sentence(text: str, limit: int = 150) -> str:
    """The first sentence (a stop after a word of four or more letters, so "Sec." or "e.g." do not end it), cut at a word
    boundary with an ellipsis when longer than ``limit``."""
    t = " ".join((text or "").split())
    m = re.match(r"(.+?\w{4,}[.!?])(\s|$)", t)
    t = m.group(1) if m else t
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t


def _pages() -> list:
    tree = ast.parse((SRC / "viz/app.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PAGES" for t in node.targets):
            pages = ast.literal_eval(node.value)
            return [(section, path, title) for section, items in pages.items() for path, title, _icon in items]
    raise RuntimeError("PAGES not found in viz/app.py")


def _modules() -> list:
    out = []
    for d in sorted(p for p in SRC.iterdir() if p.is_dir() and (p / "__init__.py").exists()):
        doc = ast.get_docstring(ast.parse((d / "__init__.py").read_text(encoding="utf-8"))) or ""
        out.append((d.name, _first_sentence(doc) if doc else ""))
    return out


def _catalog() -> dict:
    from driveflow.assistant.catalog import load_catalog

    return load_catalog()["entries"]


@lru_cache(maxsize=1)
def synonyms() -> dict:
    import yaml

    return yaml.safe_load(SYNONYMS.read_text(encoding="utf-8"))["entries"]


def build() -> list:
    """Every entry of the map, in a fixed order: id, kind, name, es (Spanish names), en (aliases), what, and where."""
    from driveflow.assistant import catalog as _cat
    from driveflow.assistant import objective, tools
    from driveflow.assistant.core.loop import SET_MODE
    from driveflow.datagen.plant_catalog import NATIVE_PLANTS
    from driveflow.datagen.scenario import Scenario
    from driveflow.jobs.handlers import HANDLERS

    cat, syn = _catalog(), synonyms()
    by_page = {e["page"]: k for k, e in cat.items() if e.get("kind") == "page"}
    by_plant = {e.get("plant_config_id"): k for k, e in cat.items() if e.get("kind") == "plant"}
    by_ctrl = {e.get("controller_type"): k for k, e in cat.items() if e.get("kind") == "controller"}
    by_job = {e.get("job_kind"): k for k, e in cat.items() if e.get("job_kind")}
    out = []

    def add(eid, kind, name, what, **where):
        s = syn.get(eid) or {}
        out.append({"id": eid, "kind": kind, "name": name, "es": list(s.get("es") or []), "en": list(s.get("en") or []),
                    **({"match": list(s["match"])} if s.get("match") else {}), "what": what, **{k: v for k, v in where.items() if v}})

    for section, path, title in _pages():
        k = by_page.get(path, f"page:{Path(path).stem}")
        url = "/" if Path(path).stem == "overview" else "/" + Path(path).stem
        from driveflow.assistant import usage  # AI-N55 v8: every page carries its usage steps, read from its controls

        add(k, "page", title, _first_sentence((cat.get(k) or {}).get("what", "")), section=section, url=url,
            file=f"src/driveflow/viz/{path}", steps=usage.steps(k, "", "en") if k in usage.pages() else [])
    for k, e in cat.items():  # hotfix v0.4.1 (H6): features without a page of their own, from the catalog (kind feature)
        if e.get("kind") == "feature":
            host = cat.get(e.get("host_page") or "", {})
            add(k, "feature", e["title"], _first_sentence(e.get("what", ""), 90), where_page=host.get("title"))
    for name, doc in _modules():
        add(f"module:{name}", "module", f"driveflow.{name}", doc, file=f"src/driveflow/{name}/")
    for p in NATIVE_PLANTS:
        k = by_plant.get(p, f"plant:{p}")
        ctrls = sorted(c for c, pl in Scenario._VALID_PAIRS if pl == p)
        add(k, "plant", p, _first_sentence((cat.get(k) or {}).get("what", "")), controllers=", ".join(ctrls),
            assistant_can_drive=bool((cat.get(k) or {}).get("assistant_can_drive")))
    for c in sorted({c for c, _p in Scenario._VALID_PAIRS}):
        k = by_ctrl.get(c, f"controller:{c}")
        plants = sorted(p for cc, p in Scenario._VALID_PAIRS if cc == c)
        add(k, "controller", c, _first_sentence((cat.get(k) or {}).get("what", "")), plants=", ".join(plants))
    for j, info in HANDLERS.items():
        k = by_job.get(j, f"job:{j}")
        add(k, "job", j, _first_sentence((cat.get(k) or {}).get("what", "") or getattr(info, "label", "") or ""))
    seen = set()
    for t in [SET_MODE, *tools.CONFIG_TOOLS, *objective.OBJECTIVE_TOOLS, *_cat.CATALOG_TOOLS]:
        if t.name in seen:
            continue
        seen.add(t.name)
        add(f"tool:{t.name}", "tool", t.name, _first_sentence(t.description))
    return out


def render_json(entries: list) -> str:
    counts = {k: sum(e["kind"] == k for e in entries) for k in KINDS}
    return json.dumps({"generated_by": "scripts/build_spade_map.py", "sources": "code; Spanish names from configs/assistant_synonyms.yaml",
                       "counts": counts, "entries": entries}, ensure_ascii=False, indent=1) + "\n"


_TITLES = {"page": "Pages", "feature": "Features without a page of their own", "module": "Modules (src/driveflow)", "plant": "Plants", "controller": "Controllers", "job": "Job kinds",
           "tool": "Assistant tools"}


def render_md(entries: list) -> str:
    lines = ["# SPADE map", "",
             "Generated from the code by `scripts/build_spade_map.py`; do not edit by hand. The Spanish names (es) come from",
             "`configs/assistant_synonyms.yaml`. Everything SPADE produces is simulated.", ""]
    for kind in KINDS:
        rows = [e for e in entries if e["kind"] == kind]
        lines += [f"## {_TITLES[kind]}", ""]
        for e in rows:
            es = "; ".join(e["es"]) or "-"
            where = " · ".join(x for x in (e.get("url") and f"URL {e['url']}", e.get("where_page") and f"page {e['where_page']}", e.get("file"), e.get("controllers") and f"controllers {e['controllers']}",
                                           e.get("plants") and f"plants {e['plants']}") if x)
            # one paragraph per entry, so that search_docs returns the entry itself as a snippet
            steps = (" Steps: " + " ".join(e["steps"])) if e.get("steps") else ""
            lines += [f"- **{e['name']}** (es: {es}){' — ' + where if where else ''}. {e['what']}{steps}".rstrip(), ""]
    return "\n".join(lines).rstrip() + "\n"


@lru_cache(maxsize=1)
def _alias_index() -> list:
    """(normalised alias, entry id, English search names) for every name of every map entry."""
    data = json.loads(MAP_JSON.read_text(encoding="utf-8")) if MAP_JSON.exists() else {"entries": build()}
    out = []
    for e in data["entries"]:
        english = [e["name"], *e["en"]]
        for a in [e["name"], *e["es"], *e["en"]]:
            n = norm(a)
            if len(n.split()) >= 2 or len(n) >= 6:  # "runs", "chat", "docs", "MPC" alone do not trigger an expansion
                out.append((n, e["id"], english))
    return sorted(out, key=lambda x: -len(x[0]))


def lookup(text: str) -> list:
    """Ids of the map entries that the text names, in English or Spanish (longest alias first, whole words)."""
    t = f" {norm(text)} "
    ids = []
    for alias, eid, _en in _alias_index():
        if f" {alias} " in t and eid not in ids:
            ids.append(eid)
    return ids


def expansions(text: str, limit: int = 3) -> list:
    """English queries for the entries a query names: the entry's name and its English aliases (search_docs runs each)."""
    t = f" {norm(text)} "
    out = []
    for alias, _eid, english in _alias_index():
        if f" {alias} " in t:
            for q in english:
                if norm(q) not in (norm(x) for x in out) and norm(q) != norm(text):
                    out.append(q)
        if len(out) >= limit:
            break
    return out[:limit]


def matched_aliases(text: str) -> list:
    """The aliases of map entries that the text names (normalised), longest first."""
    t = f" {norm(text)} "
    return [alias for alias, _eid, _en in _alias_index() if f" {alias} " in t]
