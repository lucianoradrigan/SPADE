"""Questions about SPADE (task F1.7, capability C8): answers come ONLY from the repository.

- ``explain_spade(topic)``: the entry of configs/assistant_catalog.yaml that matches the topic (a page,
  plant, controller, job kind or algorithm family), with the algorithm-guide entries it references.
  Nothing matching -> "not documented" (the assistant must say so instead of answering from memory).
- ``search_docs(query)``: plain-text search over docs/ and the README; returns snippets with their
  file and section, for "why" questions (findings, decisions).
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

from driveflow.assistant.glossary import ID_RE
from driveflow.assistant.core.loop import Tool, ToolFailure
from driveflow.assistant.core.policy import SessionState

REPO = Path(__file__).resolve().parents[3]
CATALOG_PATH = REPO / "configs" / "assistant_catalog.yaml"
GUIDE_PATH = REPO / "configs" / "algorithm_guide.yaml"
DOC_ROOTS = ("docs", "README.md")
MAX_HITS = 5
#: The assistant's own benchmark reports quote the model's wrong answers verbatim; searching them would
#: feed those errors back (F1.1 round 3).
#: AI-N30 (2026-11-08): the harness-fix evidence quotes F1.11's requests too.
#: docs/archive/: superseded documents (decision C4, 2026-11-09) must not be cited as SPADE's current state.
#: docs/planning/ (AI-N55, 2026-12-07): plans, not SPADE's current state; one of them quotes the assistant's system prompt.
#: AI-N64 (2026-12-15): every measurement (assistant benchmarks, release gates, simulation audits) writes under docs/audit/,
#: and A1's F1.13 found the model's own earlier answers quoted in a review file written there by the previous run. The
#: whole docs/audit/ tree is therefore outside the index: no measurement writes into a path search_docs reads
#: (tests/assistant/test_ai_n64_index_pollution.py fails if one does).
MEASUREMENT_DIR = "docs/audit/"
EXCLUDED_DOCS = re.compile(r"docs/audit/|docs/archive/|docs/planning/")
#: Plan 2026-12-19 (F0.3): search_docs reads only the documentation written for users (an allowlist). Internal documents
#: (plans, macro_fase_*, patch notes, design notes in Spanish, maintainer checklists, benchmark reports, audits) are left
#: out: Luciano's test showed "macro_fase_B2…" as a source. Newer release notes replace older ones.
USER_DOCS = ("README.md", "docs/INSTALL.md", "docs/INSTALL_MACOS.md", "docs/INSTALL_UBUNTU.md", "docs/INSTALL_WINDOWS.md",
             "docs/BETA_TESTING.md", "docs/HARDWARE.md", "docs/GUIDE_AI_TRAINING_AND_TRANSFER.md", "docs/VALIDATION_SUMMARY.md",
             "docs/DEMO_VALIDATION_SCENARIOS.md", "docs/assistant/SPADE_MAP.md", "docs/assistant/MCP.md", "docs/assistant/PROVIDERS.md",
             "docs/guides/BUILD_FMUS_LOCALLY.md", "docs/guides/PLECS_RESEARCHER_KIT.md")
#: the findings reports: read only for a finding named by its ID (AI-N41: the glossary never drops a finding ID)
FINDING_DOCS = ("docs/AI_TECHNICAL_AUDIT.md", "docs/SIMULATION_STABILITY_REPORT.md")
#: AI-N55: what the model is told when the catalog has no entry (general theory may be explained, labelled as such)
NOT_IN_CATALOG_NOTE = ("not documented in SPADE's catalog. If the question is about SPADE itself (a feature, page, plant or result), say you do not have it "
                       "documented; search_docs may find a mention. If it is general engineering theory (e.g. how FOC or MPC works), you may explain "
                       "it briefly as general background, say that it is general background and not SPADE's documentation, and give no numbers about SPADE.")


@lru_cache(maxsize=1)
def load_catalog() -> dict:
    return yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_guide() -> dict:
    return {t["id"]: t for t in yaml.safe_load(GUIDE_PATH.read_text(encoding="utf-8"))["tasks"]}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def _names(key: str, e: dict) -> set:
    names = {key, e.get("title", ""), e.get("plant_config_id", ""), e.get("controller_type", ""), e.get("job_kind", "")}
    if e.get("page"):
        names.add(Path(e["page"]).stem)
    return {_norm(n) for n in names if n}


def explain_spade(state: SessionState, topic: str) -> dict:
    cat, guide = load_catalog(), load_guide()
    t = _norm(topic)
    if not t:
        raise ToolFailure("give a topic, e.g. 'Tuning Studio', 'MPC' or 'controller_tuning'")
    matches = [k for k, e in cat["entries"].items() if t in _names(k, e)]
    if not matches:
        matches = [k for k, e in cat["entries"].items() if any(t in n or n in t for n in _names(k, e) if len(n) > 2)]
    guide_hits = [g for g in guide if _norm(g) == t or t in _norm(guide[g]["label"])]
    blocked = [x for x in cat.get("not_simulable", []) if _norm(x["topic"]).split()[0] in t]
    if len(matches) > 1 and "spade" in matches:  # AI-N55: the overview only when nothing more specific matches
        matches.remove("spade")
    if not matches and not guide_hits:  # AI-N55 v7: the topic may name an entry of SPADE's map in Spanish or English
        from driveflow.assistant import spade_map

        named = spade_map.lookup(topic)
        matches = [k for k in named if k in cat["entries"]]
        if not matches and named:
            data = json.loads(spade_map.MAP_JSON.read_text(encoding="utf-8"))
            ents = [e for e in data["entries"] if e["id"] in named][:3]
            return {"documented": True, "entries": ents, "source": "docs/assistant/SPADE_MAP.json (generated from the code)",
                    "note": "answer only from these entries and cite the page, file or finding ID"}
    if not matches and not guide_hits:
        out = {"documented": False, "note": NOT_IN_CATALOG_NOTE}
        if blocked:
            out["not_simulable"] = blocked
        return out
    entries = []
    for k in matches[:3]:
        e = dict(cat["entries"][k])
        e["id"] = k
        if k == "spade":
            e["simulations"] = simulable_pairs()
        e["algorithm_guide_entries"] = [{kk: guide[g][kk] for kk in ("id", "label", "family", "why", "assumptions", "limitations", "page")} for g in e.get("algorithm_guide", []) if g in guide]
        entries.append(e)
    for g in guide_hits:
        if not any(g in e.get("algorithm_guide", []) for e in entries):
            entries.append({"id": g, "kind": "algorithm", **{kk: guide[g][kk] for kk in ("label", "family", "why", "assumptions", "limitations", "page")}})
    return {"documented": True, "entries": entries, "source": "configs/assistant_catalog.yaml, configs/algorithm_guide.yaml",
            "note": "answer only from these entries and cite the page, file or finding ID"}


def simulable_pairs() -> list:
    """AI-N55: the plants the assistant can drive and their controllers, from the catalog and Scenario (never by hand)."""
    from driveflow.datagen.scenario import Scenario

    out = []
    for e in load_catalog()["entries"].values():
        if e.get("kind") == "plant" and e.get("assistant_can_drive"):
            ctrls = sorted(c for c, p in Scenario._VALID_PAIRS if p == e["plant_config_id"])
            out.append(f"{e['plant_config_id']} ({e['title']}): {', '.join(ctrls)}")
    return out


def _latest_release_notes() -> list:
    def key(f: Path) -> tuple:
        return tuple(int(x) if x.isdigit() else -1 for x in re.findall(r"\d+|[a-z]+", f.stem.split("_v", 1)[1]))

    notes = [f for f in (REPO / "docs").glob("RELEASE_NOTES_v*.md") if re.fullmatch(r"RELEASE_NOTES_v\d+\.\d+\.\d+", f.stem)]
    return [str(max(notes, key=key).relative_to(REPO))] if notes else []


def indexed_files() -> list:
    """The files search_docs reads (F0.3: user documentation only)."""
    return [f for f in (*USER_DOCS, *_latest_release_notes()) if (REPO / f).is_file() and not EXCLUDED_DOCS.match(f)]


def _paragraphs_of(files) -> list:
    out = []
    for rel in files:
        f = REPO / rel
        section = ""
        for para in re.split(r"\n\s*\n", f.read_text(errors="replace", encoding="utf-8")):
            head = next((ln for ln in para.splitlines() if ln.startswith("#")), None)
            if head:
                section = head.lstrip("# ").strip()
            out.append((str(f.relative_to(REPO)), section, para.strip()))
    return out


@lru_cache(maxsize=1)
def _doc_paragraphs() -> list:
    return _paragraphs_of(indexed_files())


@lru_cache(maxsize=1)
def _finding_paragraphs() -> list:
    return _paragraphs_of([f for f in FINDING_DOCS if (REPO / f).is_file()])


#: AI-N30 fix (2026-11-08, designed by reading the F1.11 conversations -- declared): words that do not make a
#: query specific. Before this, any paragraph with ANY query word longer than two letters ("the", "que",
#: "spade", "motor") was a hit, so search_docs almost never came back empty and the "not documented after two
#: empty searches" rule could not be met (F1.11: 0 %).
GENERIC_WORDS = frozenset("""
the and for with what which does how why can could use used using this that these are was were has have from into about
its their there here when where who whom whose all any some more most such not but only also than then them they you your our
el la los las lo un una unos unas de del al que qué como cómo para por con sin sobre segun según dice dicen sirve es son esta este estos
hay tiene tienen cual cuál cuales donde dónde cuando cuándo porque qué entre desde hasta muy mas más ser fue hace hacer puede pueden
spade finding hallazgo option opcion opción model modelo page pagina página plant planta plants plantas controller controllers controlador
controladores type types tipo tipos allowed compatible available disponible support supports soporta documented documentado documentation
documentacion documentación
""".split())
#: share of a query's distinctive words a paragraph must contain (all of them when there are two or fewer)
COVERAGE = 0.75


def distinctive_terms(query: str) -> list:
    out = []
    for w in _norm(query).split():
        if len(w) > 2 and w not in GENERIC_WORDS and w not in out:
            out.append(w)
    return out


def _covers(text: str, terms: list) -> bool:
    if not terms:
        return False
    low = _norm(text)
    found = sum(1 for w in terms if re.search(rf"\b{re.escape(w)}\b", low))
    need = len(terms) if len(terms) <= 2 else math.ceil(COVERAGE * len(terms))
    return found >= need


def _ranked(terms: list, limit: int | None = MAX_HITS) -> list:
    scored = []
    for path, section, para in _doc_paragraphs():
        if not _covers(para, terms):
            continue
        low = _norm(para)
        score = sum(low.count(w) for w in terms)
        scored.append((score, path, section, para))
    scored.sort(key=lambda x: -x[0])
    return [{"file": p, "section": s, "snippet": para[:600], "score": sc} for sc, p, s, para in scored[:limit]]


@lru_cache(maxsize=64)
def doc_title(path: str) -> str:
    """The human title of a document: its first heading (plan 2026-12-19, F0.3: sources are shown by title, not path)."""
    f = REPO / path
    try:
        for ln in f.read_text(encoding="utf-8").splitlines():
            if ln.startswith("# "):
                return ln[2:].strip()
    except OSError:
        pass
    return Path(path).stem.replace("_", " ")


#: AI-N55 v7 (Luciano 2026-12-09): at most this many hits of the bilingual expansion join the query's own hits
EXPANSION_HITS = 2


def search_docs(state: SessionState, query: str) -> dict:
    from driveflow.assistant import spade_map

    terms = distinctive_terms(query)
    ids = set(ID_RE.findall(query or ""))
    # AI-N55 v7: a query that names a map entry in Spanish or English also searches its English names
    # (configs/assistant_synonyms.yaml; deterministic, no LLM). F1.14 v6 s06: "historial de experimentos" -> Experiment Runs.
    extra = spade_map.expansions(query)
    if not terms and not ids and not extra:
        raise ToolFailure("give two or more specific words to search for")
    hits = _ranked(terms) if terms else []
    # F1.1 round 3: generated glossary of aliases (glossary.py). A finding or catalog entry whose
    # distinctive words are in the query is returned, and its own paragraph comes first.
    from driveflow.assistant import glossary

    matches = glossary.lookup(query)
    first = []
    for g in matches:
        named = g["id"] in ids  # a finding / entry named by its ID is always returned (if it exists)
        if g["file"].startswith("docs/"):
            pool = _doc_paragraphs() if g["file"] in indexed_files() else (_finding_paragraphs() if named and g["file"] in FINDING_DOCS else [])
            in_file = [(pth, sec, txt) for pth, sec, txt in pool if pth == g["file"] and re.search(rf"\b{re.escape(g['id'])}\b", txt)]
            own = rf"(^|\n)(\| |#+ (?:[\d.]+ )?){re.escape(g['id'])}\b"  # the finding's own table row or heading
            para = next((x for x in in_file if re.search(own, x[2])), in_file[0] if in_file else None)
            if para and (named or _covers(para[2], terms)):
                m = re.search(own, para[2])
                start = m.start() + (1 if m and para[2][m.start()] == "\n" else 0) if m else 0
                h = {"file": para[0], "section": para[1], "snippet": para[2][start:start + 600]}
                if h not in first:
                    first.append(h)
    hits = (first + [h for h in hits if h not in first])[:MAX_HITS]
    translated = None
    if not hits and not extra:
        # Round 2026-12-15, T3.2 (D4): when the query's own words find nothing, its words mapped through the pipeline's
        # glossary (search_glossary.py; Spanish -> the documentation's English, paraphrases -> its own words) are searched.
        # The relevance threshold is _ranked's own: a paragraph must hold COVERAGE of the translated query's terms. Only
        # when a Spanish word was translated, and not when SPADE's map already expands the query.
        from driveflow.assistant import search_glossary

        for tq in search_glossary.translated(query):
            if distinctive_terms(tq):
                hits = _ranked(distinctive_terms(tq))
                if hits:
                    translated = tq
                    break
    if extra:
        more = []
        for q in extra:  # the map's own entry first: it is generated from the code
            ranked = sorted(_ranked(distinctive_terms(q), None), key=lambda h: h["file"] != spade_map.MAP_MD_REL)
            more += [h for h in ranked if h not in hits and h not in more]
        more = [h for h in more if expansion_related(query, h)][:EXPANSION_HITS]
        hits = hits[:MAX_HITS - len(more)] + more
    # Round 2026-12-15, T6 (D5): the theory base. An entry Luciano reviewed is a hit (a source, first); an unreviewed one is
    # never a source: it is returned apart, labelled as general background that is not SPADE's documentation.
    from driveflow.assistant import answer, theory_kb

    general = None
    entry = theory_kb.lookup(query)
    if entry is not None:
        lang = answer.language(query)
        if theory_kb.is_reviewed(entry):
            h = theory_kb.as_hit(entry, lang)
            hits = [h] + [x for x in hits if x.get("file") != h["file"]][:MAX_HITS - 1]
        else:
            general = theory_kb.as_context(entry, lang)
    out = {"query": query, "hits": hits, "note": "cite file and section (a docs/ path) or the finding ID; if nothing relevant is here, run one more, different query before saying SPADE does not document it"}
    if general:
        out["general_context"] = general
    if matches:
        out["glossary"] = [g for g in matches if g["id"] in ids or any(h["file"] == g["file"] for h in first)]
    out["distinctive_terms"] = terms
    if extra:
        out["expanded_with"] = extra
    if translated:
        out["translated_with"] = translated
    return out


#: AI-N55 v8 (F1.13 n01 of the v7: "¿Qué vida útil de escobillas estima SPADE para el motor DC?" got the map's Pages and
#: Plants paragraphs because it names "motor DC"): an expansion hit is kept only when it covers at least this share of the
#: query's own words besides the entry's name (Spanish words bridged to English, usage.words). A query that is only the
#: name ("historial de experimentos") keeps its hits.
EXPANSION_MIN_COVER = 0.5


def expansion_related(query: str, hit: dict) -> bool:
    from driveflow.assistant import spade_map, usage

    named = set()
    for alias in spade_map.matched_aliases(query):
        named |= usage.words(alias)
    rest = usage.words(query) - named - {"spade"}
    if not rest:
        return True
    have = usage.words(" ".join(str(hit.get(k, "")) for k in ("file", "section", "snippet")))
    return len(rest & have) / len(rest) >= EXPANSION_MIN_COVER


def _schema(props: dict, required: list) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


CATALOG_TOOLS = [
    Tool("explain_spade", "What a SPADE page, plant, controller, job or algorithm family does, its assumptions and limits, from SPADE's own catalog.",
         _schema({"topic": {"type": "string", "description": "e.g. 'Tuning Studio', 'MPC', 'dc_pmg132_v1', 'controller_tuning'"}}, ["topic"]), explain_spade),
    Tool("search_docs", "Search SPADE's documentation (docs/, README) for a question such as why something is limited; returns snippets with file and section.",
         _schema({"query": {"type": "string"}}, ["query"]), search_docs),
]
