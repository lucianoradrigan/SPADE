"""The deterministic routing of a question, as the assistant does it before any model call (hotfix v0.4.1, H5/H6).

Written 2026-12-18 with the matrix, BEFORE any measurement. It needs H1 (feature_match) and H2 (capability), so it runs
on integration/v0.4.1; without them ``route`` raises ImportError and the matrix test is skipped.

Order (as core/loop.user_turn with H1–H4):
1. capability.kind (H2): "faults" -> the fault-diagnosis features; "controllers" / "plants" -> the controllers / plants;
   "general" -> a general list (route "general");
2. tools.not_simulable_in -> "not_available";
3. feature_match.resolve (H1): doubtful -> "clarify" with its options;
   then (AI-N79, F2) a request for ready examples or steps -> the page of its examples card, or the guide's feature;
   then feature_match clear -> that feature;
4. usage.match_pages, for a usage question -> those pages;
5. spade_map.lookup (names written exactly, the search expansions) -> the entries named;
6. otherwise "none" (nothing identified; the model looks it up or says it is not documented).
"""

from __future__ import annotations

FAULTS = ["feature:fault_diagnosis", "ai_diagnostics"]


def route(text: str) -> dict:
    from driveflow.assistant import capability, feature_match as fm, spade_map, tools, usage

    k = capability.kind(text)
    if k == "faults":
        return {"route": "feature", "ids": FAULTS, "by": "capability"}
    if k in ("controllers", "plants"):
        kind = k[:-1] if k == "controllers" else "plant"
        return {"route": "feature", "ids": [f for f, v in fm.features().items() if v["kind"] == kind], "by": "capability"}
    if k == "general":
        return {"route": "general", "ids": [], "by": "capability"}
    if tools.not_simulable_in(text):
        return {"route": "not_available", "ids": [], "by": "not_simulable"}
    m = fm.resolve(text)
    if m.verdict == "doubtful":
        return {"route": "clarify", "ids": [f for f, _s in m.options], "by": "feature_match"}
    ex = _examples_route(text)
    if ex is not None:
        return ex
    if m.verdict == "clear":
        return {"route": "feature", "ids": [m.best], "by": "feature_match"}
    if m.verdict == "doubtful":
        return {"route": "clarify", "ids": [f for f, _s in m.options], "by": "feature_match"}
    if usage.is_usage_question(text):
        pages = usage.match_pages(text)
        if pages:
            return {"route": "feature", "ids": pages, "by": "usage"}
    named = spade_map.lookup(text)
    if named:
        return {"route": "feature", "ids": named, "by": "map_lookup"}
    return {"route": "none", "ids": [], "by": "none"}


def _examples_route(text: str) -> dict | None:
    """AI-N79 (round 2026-12-20): the examples route of plan 2026-12-19 F2 (core/loop.user_turn, guard ``examples``), which
    answers before the feature route: the page whose examples card is shown, or the guide's feature and its host page; the
    overview card (no page named) is route "general". None when the text is not an example or steps request, or on a
    branch without the examples library."""
    try:
        from driveflow.assistant import examples as X
    except ImportError:
        return None
    from driveflow.assistant import feature_match as fm

    a = X.answer_for(text, "en")
    if not a:
        return None
    ids = []
    for c in a[1]:
        if c.get("page"):
            ids.append(c["page"])
        elif c.get("feature"):
            ids += [c["feature"], c["feature"].removeprefix("feature:")]
            host = (fm.features().get(c["feature"]) or {}).get("host")
            ids += [host] if host else []
    return {"route": "feature", "ids": ids, "by": "examples"} if ids else {"route": "general", "ids": [], "by": "examples"}


def judge(q: dict, r: dict) -> dict:
    """README.md, "Criteria": ok (correct routing or a clarification that offers the right feature) and silent
    (an answer routed to a feature the question is not about, without asking)."""
    exp, acc = q["expected"], set(q["expected"]["accept"])
    if exp["route"] == "none":
        ok = r["route"] in ("none", "not_available")
        silent = r["route"] == "feature"
    else:
        ok = (r["route"] == "feature" and bool(acc & set(r["ids"]))) or (r["route"] == "clarify" and bool(acc & set(r["ids"])))
        silent = r["route"] == "feature" and not (acc & set(r["ids"]))
    return {"ok": ok, "silent": silent}
