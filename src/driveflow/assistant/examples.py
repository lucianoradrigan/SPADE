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


#: what each page can show of an example (viz/handoff.py): the DC Motor page has the v2 and v1 plant modes only
OPENABLE_PLANTS = {"dc_motor": {"dc_perm_ex_v2", "dc_perm_ex_v1"}, "ai_diagnostics": {"dc_perm_ex_v2"}, "pmsm": {"pmsm_v1"},
                   "dcdc_converters": {"buck_v1"}, "vsc_dpc": {"vsc_dpc_v1"}}


def openable(ex: dict) -> bool:
    """Plan 2026-12-19 (F4): the example's page can be set to it (the PMG 132 is not one of the DC Motor page's plant modes)."""
    if ex["kind"] == "tuning":
        return ex["page"] == "tuning_studio"
    if ex["kind"] == "guide":
        return bool(ex.get("page"))
    rows = ex.get("scenarios") or [ex["params"]]
    return rows[0]["plant_config_id"] in OPENABLE_PLANTS.get(ex["page"], set())


def _kinds(e: dict) -> tuple:
    return tuple(k for k, ok in (("prepare", preparable(e)), ("open_page", openable(e))) if ok)


def card(page: str, lang: str) -> dict | None:
    """The examples card of a page: one line per example and its two actions each."""
    exs = for_page(page)
    if not exs:
        return None
    actions = []
    for e in exs:
        actions += [{"kind": k, "example": e["id"], "page": page, "label": f"{LABELS[k][lang]}: {e['title'][lang]}"} for k in _kinds(e)]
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


# ------------------------------------------------------------------------------------- F2: requests and preparing
import re  # noqa: E402

#: a request for a ready example or for something prepared to click (not a request to simulate given values)
EXAMPLE_Q = re.compile(
    r"\b(ejemplos?|example|examples|caso t[ií]pico|casos t[ií]picos|typical (case|setup)|ready[- ]made|ready to (run|click|use)|"
    r"listo para|lista para|listos para|preconfigurad[oa]s?|preconfigured|starter|demo\b|"
    r"(prep[aá]rame|prepare|gen[eé]rame|arma(me)?|set up|d[eé]jame)\b.{0,40}\b(clic|click|lista|listo|ready|p[aá]gina|page|secci[oó]n|section))",
    re.I)
#: a request for steps (a guide) about a tool that has no simulation of its own
STEPS_Q = re.compile(r"\b(pasos|paso a paso|steps?|step by step|walk me through|gu[ií]a(me)?|guide me|c[oó]mo (exporto|uso|conecto|cargo)|"
                     r"how (do|can) i (export|use|connect|load))\b", re.I)
PREPARE_CMD = re.compile(r"^/example\s+([a-z0-9_]+)\s*$")
EXAMPLE_TEXT = {"es": "Aquí tienes ejemplos listos. «Preparar en el borrador» deja la propuesta para que la confirmes; "
                      "«Abrir en la página» configura la página sin lanzar nada.",
                "en": "Here are ready examples. 'Prepare in the draft' leaves the proposal for you to confirm; "
                      "'Open in the page' sets up the page without launching anything."}
GUIDE_TEXT = {"es": "Estos son los pasos, tomados del mapa de SPADE y de su código.",
              "en": "These are the steps, taken from SPADE's map and its code."}
PREPARED = {"es": "Preparé el ejemplo «{title}» en el borrador. No se lanzó nada.", "en": "I prepared the example '{title}' in the draft. Nothing was launched."}
PREPARE_FAILED = {"es": "No pude preparar ese ejemplo; quedó registrado. Puedes abrirlo en su página.",
                  "en": "I could not prepare that example; it was logged. You can open it in its page."}
NOT_PREPARABLE = {"es": "Ese ejemplo compara corridas o usa una falla: ábrelo en su página (no se lanza nada al abrirla).",
                  "en": "That example compares runs or uses a fault: open it in its page (opening it launches nothing)."}
UNKNOWN_EXAMPLE = {"es": "No conozco ese ejemplo. Estos son los ejemplos listos:", "en": "I do not know that example. These are the ready examples:"}
OVERVIEW_TITLE = {"es": "Ejemplos listos por página", "en": "Ready examples by page"}


_FOR_EXAMPLE = re.compile(r"\b(por ejemplo|for example|for instance|e\.g\.|p\. ?ej\.)", re.I)


def _no_quantity(text: str) -> bool:
    from driveflow.assistant import guardrails

    return not guardrails.user_quantities(text or "")


def is_example_request(text: str) -> bool:
    """A request for ready examples, from the user's words alone; "por ejemplo" / "for example" is not one, and a request
    with a quantity and a unit is a configuration ("simula a 150 rad/s, como ejemplo")."""
    t = _FOR_EXAMPLE.sub(" ", text or "")
    return bool(EXAMPLE_Q.search(t)) and _no_quantity(text)


def is_steps_request(text: str) -> bool:
    return bool(STEPS_Q.search(text or "")) and _no_quantity(text)


def _clear_feature(text: str) -> str | None:
    from driveflow.assistant import feature_match as fm

    m = fm.resolve(text)
    return m.best if m.verdict == "clear" else None


#: plant features of the map -> the page that has their examples
PLANT_PAGES = {"plant_dc_perm_ex_v2": "dc_motor", "plant_dc_pmg132_v2": "dc_motor", "plant_pmsm_v1": "pmsm", "plant_buck_v1": "dcdc_converters",
               "plant_vsc_dpc_v1": "vsc_dpc"}


def _page_pick(text: str) -> str | None:
    """The page the text names (with or without examples), as pages_named ranks it; None when it names none."""
    from driveflow.assistant import usage

    ctrl_pages = controller_pages(text)
    if ctrl_pages is not None:  # AI-N79: a controller named clearly gets the pages that simulate it, never another tool's
        return ctrl_pages[0] if ctrl_pages else None
    clear = _clear_feature(text)
    clear = PLANT_PAGES.get(clear or "", clear)
    if clear in set(pages()):  # AI-N79 (round 2026-12-20): a page or plant named clearly (tolerant match) is that page
        return clear
    got = usage.match_pages(text)
    if got:
        return got[0]
    ranked = sorted(((sc, p) for p, (sc, _cov) in usage.scores(text).items()), reverse=True)
    if ranked and ranked[0][0] >= usage.THRESHOLD:
        top = [p for sc, p in ranked if sc == ranked[0][0]]
        pick = top[0] if len(top) == 1 else (clear if clear in top else None)
        if pick is not None:
            return pick
    return clear or None


def pages_named(text: str) -> list:
    """The page with examples that the text names, or [] when it names none, or names a page that has no examples.

    AI-N75 (2026-12-19): the ranking covers every page, not only those with examples. A page without examples that ties
    or wins (PLECS Plant Studio for "PLCS plan estudio … un ejemplo") is never replaced by another page that has some
    (Tuning Studio, through the shared word "estudio"); a tie is settled by the tolerant feature match."""
    pick = _page_pick(text)
    return [pick] if pick in set(pages()) else []


def named_page_without_examples(text: str) -> bool:
    """AI-N79 (round 2026-12-20): the text names a page that has no examples (e.g. the Overview page); the usual path
    answers about that page instead of the overview of all examples."""
    pick = _page_pick(text)
    from driveflow.assistant import feature_match as fm

    return bool(pick) and pick not in set(pages()) and (fm.features().get(pick) or {}).get("kind") == "page"


def controller_pages(text: str) -> list | None:
    """AI-N79 (round 2026-12-20): when the text clearly names a controller (feature ``controller_<X>`` of the map) and no
    page by name, the pages whose scenario examples simulate that controller, in page order; [] when none does. None when
    the text names no controller clearly, or also names a page (that page decides, as before)."""
    from driveflow.assistant import usage

    from driveflow.assistant import feature_match as fm

    f = _clear_feature(text)
    if not f or not f.startswith("controller_"):
        return None
    words = usage.words(text, bridge=False)
    for feat in [*pages(), *PLANT_PAGES]:  # a page or a plant named by one of its aliases in full: that page decides
        for a in (fm.features().get(feat) or {}).get("aliases", []):
            aw = usage.words(" ".join(a) if isinstance(a, (list, tuple)) else str(a), bridge=False)
            if aw and aw <= words:
                return None
    ctrl = f[len("controller_"):]
    return [p for p in pages() if any(e["kind"] == "scenario" and any(sc.controller_type == ctrl for sc in scenarios(e))
                                      for e in for_page(p))]


def named_without_examples(text: str) -> bool:
    """The text clearly names a feature or page that has neither examples nor a guide (AI-N75)."""
    f = _clear_feature(text)
    return bool(f) and PLANT_PAGES.get(f, f) not in set(pages()) and not guide_for(f)


def guide_named(text: str) -> str | None:
    from driveflow.assistant import feature_match as fm

    from driveflow.assistant import usage

    m = fm.resolve(text)
    cands = ([m.best] if m.verdict == "clear" and m.best else []) + [f for f, _s in m.options]
    for f in cands:
        if guide_for(f):
            return f
    # a feature folded into its host page (feature_match._fold_hosts): the guide whose alias the text holds in full
    words = usage.words(text, bridge=False)
    for f in cands:
        for g in (e for e in library() if e["kind"] == "guide" and fm.features().get(e["feature"], {}).get("host") == f):
            if any((aw := usage.words(" ".join(a), bridge=False)) and aw <= words for a in fm.features()[g["feature"]]["aliases"]):
                return g["feature"]
    return None


def answer_for(text: str, lang: str) -> tuple | None:
    """(text, cards) of a request for ready examples or for steps; None when the text is not one or names nothing SPADE
    has an example or a guide for (the usual path answers it)."""
    if is_steps_request(text):
        g = guide_named(text)
        if g:
            return GUIDE_TEXT[lang], [guide_card(g, lang)]
    if is_example_request(text):
        g = guide_named(text)
        named = pages_named(text)
        if named:
            return EXAMPLE_TEXT[lang], [card(named[0], lang)]
        if g:
            return GUIDE_TEXT[lang], [guide_card(g, lang)]
        if named_without_examples(text) or named_page_without_examples(text):  # AI-N75 / AI-N79: the usual path answers
            return None
        return EXAMPLE_TEXT[lang], [overview_card(lang)]
    return None


def overview_card(lang: str) -> dict:
    """No page named: the first example of each page, with its two actions."""
    firsts = [for_page(p)[0] for p in pages()]
    actions = []
    for e in firsts:
        actions += [{"kind": k, "example": e["id"], "page": e["page"], "label": f"{LABELS[k][lang]}: {e['title'][lang]}"} for k in _kinds(e)]
    return {"tool": "examples", "page": None, "title": OVERVIEW_TITLE[lang], "source": SOURCE,
            "lines": [f"{_page_name(e['page'])}: {e['title'][lang]}" for e in firsts], "actions": actions, "examples": [e["id"] for e in firsts]}


def preparable(ex: dict) -> bool:
    """Prepared in the draft: one Scenario without a fault, or a tuning. A comparison or a fault is opened in its page."""
    # a fault is configured from the chat only in phase 4 (draft.field_meta): such an example is opened in its page
    return ex["kind"] == "tuning" or (ex["kind"] in ("scenario", "diagnosis") and not ex.get("scenarios") and not ex["params"].get("fault_type"))


def ledger_result(ex: dict) -> dict:
    """The example's values as a SPADE tool result (the Ledger's source for every number of the prepared draft)."""
    if ex["kind"] == "tuning":
        return {"example": ex["id"], "source": f"example {ex['id']} ({SOURCE})", "plant": ex["plant"], "controller": ex["controller"],
                "objective": ex["objective"]}
    return {"example": ex["id"], "source": f"example {ex['id']} ({SOURCE})", "params": dict(ex["params"])}


def draft_ops(ex: dict) -> list:
    """update_draft operations of a one-Scenario example: plant, controller, then each value with origin 'suggested'
    (its source is the example, recorded in the Ledger by ledger_result)."""
    from driveflow.assistant.draft import field_meta

    p = dict(ex["params"])
    ops = [{"op": "set_plant", "plant": p.pop("plant_config_id")}, {"op": "set_controller", "controller_type": p.pop("controller_type")}]
    for k, v in p.items():
        unit = field_meta(ops[0]["plant"], k)["unit"]
        ops.append({"op": "set", "field": k, "value": v, **({"unit": unit} if unit else {}), "origin": "suggested"} if isinstance(v, (int, float))
                   else {"op": "set", "field": k, "value": v, "origin": "suggested"})
    return ops
