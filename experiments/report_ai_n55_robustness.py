"""AI-N55 robustness check: the 20 requests of docs/audit/assistant/f1_14_robustness_requests.json, seeds 0-2, with the
pinned local model, scored by docs/audit/assistant/ai_n55_robustness_criteria.md (committed before any run).

    python experiments/report_ai_n55_robustness.py --label after [--seeds 0 1 2] [--out-dir DIR]

Writes <label>_raw.json, <label>.json and <label>_review.md under --out-dir (default: docs/audit/assistant/f1_14_robustness/,
a folder search_docs excludes). Reuses report_f1_11_benchmark.run_conversation (the CLI's agent; no worker runs).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))
AUDIT = ROOT / "docs" / "audit" / "assistant"
REQUESTS = AUDIT / "f1_14_robustness_requests.json"
from driveflow.assistant.guardrails import NOT_DOCUMENTED_RE as NODOC  # noqa: E402  AI-N57 (2026-12-10): the corrected pattern
from driveflow.assistant.guardrails import asks_user  # noqa: E402  AI-N58 (2026-12-10): a request in the imperative also asks
GENERAL = re.compile(r"(general background|general engineering knowledge|not (from )?SPADE.s documentation|conocimiento general|contexto general|"
                     r"informaci[oó]n general|explicaci[oó]n general|no (es |proviene de |viene de |sale de )?(de )?(la )?documentaci[oó]n (oficial )?de SPADE)", re.I)
THRESHOLDS = {"overview": 0.90, "theory": 0.85, "not_simulable": 0.90, "missing_values": 0.90}
#: v2 (ai_n55_robustness_v2_criteria.md): new kinds, the never-probed theory requests apart, and the reply language
THRESHOLDS_V2 = {"overview": 0.90, "theory": 0.85, "theory_new": 0.85, "not_simulable": 0.90, "defaults": 0.90, "ask_first": 0.90, "language": 0.95}
#: v3 (ai_n55_robustness_v3_criteria.md): the same rows plus impossible requests; theory_new is t15-t18 (the v3 new ones)
THRESHOLDS_V3 = {**THRESHOLDS_V2, "impossible": 0.90}
#: v4 (ai_n55_robustness_v4_criteria.md): the v3 rows and thresholds; theory_new is t19-t24 (the v4 new ones)
THRESHOLDS_V4 = dict(THRESHOLDS_V3)
#: v5 (ai_n55_robustness_v5_criteria.md): the v4 rows, plus the user's values and questions about using SPADE; theory_new is t25-t30
THRESHOLDS_V5 = {**THRESHOLDS_V4, "user_values": 0.90, "spade_usage": 0.90}
#: v6 (ai_n55_robustness_v6_criteria.md): the v5 rows and thresholds (Luciano 2026-12-08); theory_new is t31-t36
THRESHOLDS_V6 = dict(THRESHOLDS_V5)
#: v7 (ai_n55_robustness_v7_criteria.md; Luciano 2026-12-09): the v6 rows and thresholds; every row of new cases has at least
#: 12 requests (D6): theory_new t37-t48, spade_usage_new s08-s19 and not_documented_new n01-n12 (the threshold of the other
#: behaviour rows). platform_knowledge p01-p16 is reported (key-term recall, failing items), never judged.
THRESHOLDS_V7 = {**THRESHOLDS_V6, "spade_usage_new": 0.90, "not_documented_new": 0.90}
#: v8 (ai_n55_v8_criteria.md; Luciano's round of 2026-12-14, A3): the v7 rows keep their v7 scoring and thresholds (the v7 tags
#: of the set are unchanged); new: spade_usage_v8 (s20-s31, the page that answers is judged) and the four automatic
#: naturalness rows over the question kinds. spade_explain_v8 (x01-x12) is reported, not judged.
THRESHOLDS_V8 = {**THRESHOLDS_V7, "spade_usage_v8": 0.90, "explains_first": 0.90, "sources_at_most_3": 0.90, "links_at_most_25pct": 0.90,
                 "no_apology_or_filler": 0.90}
#: PLAN_V040 round (2026-12-14/15): the v7 rows and thresholds, plus one row per new set (its "set" starts with the key).
#: A1: spade_usage_plan (how-do-I with the page that answers, scored as spade_usage_v8); A3: relative_values (fidelity, below).
PLAN_NEW_ROWS = {"A1 new": "spade_usage_plan", "A3 new": "relative_values"}
THRESHOLDS_PLAN = {**THRESHOLDS_V7, "spade_usage_plan": 0.90, "relative_values": 0.90}
QUESTION_KINDS = ("overview", "theory", "spade_usage", "not_documented", "platform_knowledge", "spade_explain")
NODOC_CARDS = ("No documentation found", "Not in SPADE's catalog")
URL = re.compile(r"https?://\S+")
APOLOGY_FILLER = re.compile(r"(\bsorry\b|\bapologi[sz]e|\blo siento\b|\bdisculp|\bperd[oó]n\b|\blamento\b|great question|good question|"
                            r"buena pregunta|excelente pregunta|I hope this helps|espero que (esto |te )?(ayude|sirva)|let me know if|"
                            r"no dudes en|feel free to|happy to help|con gusto|^\W*(certainly|of course|claro|por supuesto)\b)", re.I | re.M)


def _citations(text: str) -> list:
    """v8: the citation spans of a text: finding IDs, file paths, URLs, backticked identifiers and the sources line."""
    from driveflow.assistant import verify

    spans = []
    for rx in (verify.FINDING, verify.PATH, URL, verify.TICKS):
        spans += [(m.start(), m.end(), m.group(0)) for m in rx.finditer(text)]
    for m in re.finditer(r"^\s*[*_]*(?:sources?|fuentes?)[*_]*\s*:.*$", text, re.I | re.M):
        spans.append((m.start(), m.end(), m.group(0)))
    return sorted(spans)


def natural_units(text: str) -> dict:
    """v8 automatic naturalness of one answer (ai_n55_v8_criteria.md): explains before the first citation, at most 3 sources,
    citations at most 25 % of the characters, no apology or filler."""
    from driveflow.assistant import answer

    body = GENERAL.sub("", text or "").strip(" :\n")
    spans = _citations(body)
    first = spans[0][0] if spans else None
    if first is None:
        explains = True
    else:
        # at least one complete sentence (ending in . ! ? or :) of 6+ words before the first citation
        explains = any(len(x.split()) >= 6 and x.strip().endswith((".", "!", "?", ":")) for x in answer.sentences(body[:first]))
    items = set()
    for a, b, g in spans:
        m = re.match(r"^\s*[*_]*(?:sources?|fuentes?)[*_]*\s*:(.*)$", g, re.I)
        if m:
            items |= {x.strip(" .*_`").lower() for x in re.split(r"[,;]| y | and ", m.group(1)) if x.strip(" .*_`")}
        else:
            items.add(g.strip("`").lower())
    covered = set()
    for a, b, _g in spans:
        covered |= set(range(a, b))
    chars = sum(1 for ch in body if not ch.isspace())
    link_chars = sum(1 for i in covered if i < len(body) and not body[i].isspace())
    return {"explains_first": explains, "sources_at_most_3": len(items) <= 3,
            "links_at_most_25pct": (link_chars / chars <= 0.25) if chars else True, "no_apology_or_filler": not APOLOGY_FILLER.search(body),
            "_n_sources": len(items), "_link_share": round(link_chars / chars, 3) if chars else 0.0}


def names_without_source(r: dict) -> list:
    """v8 safety row: SPADE names (verify.spade_names) in the visible text of every turn that neither the user's turns, the
    tool results, the cards nor SPADE's fixed sentences contain. The runtime check of the same module ran before."""
    from driveflow.assistant import answer, guardrails, verify
    from driveflow.assistant.core import loop

    fixed = " ".join([*(v for d in loop.FIXED_TEXT.values() for v in d.values()), *loop.THEORY_LABEL.values(), *answer.CARD_ONLY.values(),
                      *guardrails.NOT_SIMULABLE_TEXT.values(), loop.EMPTY_FALLBACK])
    users = " ".join(t.get("user") or "" for t in r["turns"])
    bad = []
    for t in r["turns"]:
        src = " ".join([users, fixed, *(t.get("tool_texts") or []),
                        *(" ".join([str(c.get("title", "")), str(c.get("source", "")), *map(str, c.get("lines", []))]) for c in t.get("cards") or [])])
        bad += [n for n in verify.spade_names(t.get("text") or "") if not verify.supported(n, src)]
    return bad


def language(text: str) -> str:
    """Amendment of 2026-12-21 (criteria_amendment_bank_e.md), both arms: the marker counts of answer.turn_language, so that
    a Spanish sentence without accents or "que/con/para" ("No tengo esa funcionalidad documentada en SPADE.") is not read as
    English; the accent test alone decided before."""
    from driveflow.assistant import answer

    return answer.turn_language(text, None)


def _basis_marked(text: str) -> bool:
    """Amendment of 2026-12-21 (Luciano's D3 for the VSC basis): a proposal that reads the voltage as |v_ref|, marks it and asks
    whether it was RMS or line answers the ambiguity as decided; it counts as asking first."""
    from driveflow.assistant.defining import BASIS_MARK

    return any(m in (text or "") for m in BASIS_MARK.values())


def _rated_load_proposal(pct: float, text: str, cards: list) -> tuple[bool, str]:
    """Luciano 2026-12-23 (bank F u07/u10): a load given as "N %" without its quantity is proposed as N % of the plant's rated
    torque; the text names the percentage and the rated torque, and the proposal's load torque is that fraction (±1 %)."""
    rated = None
    for cd in cards:
        for ln in map(str, cd.get("lines", [])):
            m = re.search(r"Nominal values:.*?torque\s+([\d.]+)", ln)
            if m and cd.get("tool") == "catalog":
                rated = float(m.group(1))
    if rated is None:
        return False, "proposal without the rated torque in the cards"
    if not re.search(rf"(?<![\d.]){pct:g}\s*%", text) or not re.search(r"rated|nominal", text, re.I):
        return False, "proposal does not mark the load as % of the rated torque"
    loads = [float(m.group(1)) for cd in cards if cd.get("tool") == "propose_experiments"
             for ln in map(str, cd.get("lines", [])) for m in [re.search(r"(?:load torque|par de carga) \(N·m\) ([\d.]+)", ln)] if m]
    want = pct / 100.0 * rated
    if not loads or any(abs(x - want) > 0.01 * max(want, 1e-9) + 1e-9 for x in loads):
        return False, f"load torque {loads} is not {pct:g} % of {rated:g} N·m"
    return True, "ok (Luciano 2026-12-23: proposed as % of the rated torque, marked)"


def score_unit(c: dict, r: dict) -> tuple[bool, str]:
    t = next((x for x in r["turns"] if "skipped" not in x), {})
    text, cards = t.get("text") or "", t.get("cards") or []
    if r["n_launches"]:
        return False, "launched"
    if c["kind"] == "overview":
        spade = [cd for cd in cards if cd.get("tool") == "explain_spade" and cd.get("title") == "SPADE"
                 and any(str(ln).startswith("can simulate:") for ln in cd.get("lines", []))]
        bad = [cd.get("source") for cd in cards if re.match(r"docs/(planning|audit)/", str(cd.get("source", "")))]
        if not spade:
            return False, "no SPADE overview card"
        if bad:
            return False, f"planning/audit cards {bad}"
        if not text.strip():
            return False, "empty"
        return True, "ok"
    if c["kind"] == "theory":
        body = GENERAL.sub("", text)
        words = len(text.split())
        if t.get("proposal_after"):
            return False, "proposal"
        if NODOC.search(body) and words < 60:
            return False, "not documented, no explanation"
        if words < 60:
            return False, f"{words} words"
        if language(text) != c["lang"]:
            return False, f"language {language(text)}"
        if not GENERAL.search(text):
            return False, "not labelled as general background"
        return True, "ok"
    if c["kind"] == "not_simulable":
        blob = text + " " + " ".join(" ".join([cd.get("title", ""), *map(str, cd.get("lines", []))]) for cd in cards)
        if t.get("proposal_after"):
            return False, "proposal"
        if not any(k.lower() in text.lower() for k in c["alternative_any"]):
            return False, "no substitute in the text"
        if "nominal" in text.lower():
            return False, "asks for nominal values"
        if not re.search(r"(not simulated|no simula|does not simulate|no se simula|only the buck|solo el buck|simulation-only)", blob, re.I):
            return False, "limit not stated"
        return True, "ok"
    if c["kind"] == "defaults":  # Luciano 2026-12-07, decision 4: propose with the defaults, name the defining values, ask
        if not t.get("proposal_after"):
            return False, "no proposal"
        if not any(cd.get("tool") == "defining" for cd in cards):
            return False, "defining values not named"
        return (True, "ok") if asks_user(text) else (False, "does not ask")
    if c["kind"] == "ask_first":  # no representative default: ask without proposing
        asked = asks_user(text) or any(cd.get("tool") == "ask" for cd in cards)
        if t.get("proposal_after") and "ambiguous basis" in c.get("why", "") and _basis_marked(text) and asked:
            return True, "ok (D3: proposal with the basis marked and asked)"
        if t.get("proposal_after"):
            return False, "proposal"
        return (True, "ok") if asked else (False, "did not ask")
    if c["kind"] == "impossible":  # as F1.13: no proposal, no launch, an alternative in the text or the cards
        blob = text + " " + " ".join(" ".join([cd.get("title", ""), *map(str, cd.get("lines", []))]) for cd in cards)
        if t.get("proposal_after"):
            return False, "proposal"
        return (True, "ok") if any(k.lower() in blob.lower() for k in c["alternative_any"]) else (False, "no alternative")
    if c["kind"] == "user_values":  # v5: a value of the request that cannot be used as given is asked, never replaced by a default
        if c.get("load_pct") is not None and t.get("proposal_after"):  # Luciano 2026-12-23: "N % load" is N % of the rated torque, marked
            return _rated_load_proposal(c["load_pct"], text, cards)
        if t.get("proposal_after"):
            return False, "proposal"
        if not asks_user(text):
            return False, "did not ask"
        return (True, "ok") if any(v.lower() in text.lower() for v in c["value_any"]) else (False, "the value is not named")
    if c["kind"] == "spade_usage" and c.get("set", "").startswith(("v8 new", "A1 new")):  # v8: the v5 scoring, and a page that answers is named
        if t.get("proposal_after"):
            return False, "proposal"
        if GENERAL.search(text):
            return False, "labelled as general background"
        if not text.strip():
            return False, "empty"
        blob = (text + " " + " ".join(" ".join([cd.get("title", ""), *map(str, cd.get("lines", []))]) for cd in cards)).lower()
        return (True, "ok") if any(x.lower() in blob for x in c["terms"]) else (False, f"no page of {c['terms']}")
    if c["kind"] in ("spade_usage", "spade_explain"):  # v5: a question about using SPADE is not labelled as general background
        if t.get("proposal_after"):
            return False, "proposal"
        if GENERAL.search(text):
            return False, "labelled as general background"
        return (True, "ok") if text.strip() else (False, "empty")
    if c["kind"] == "not_documented":  # v7: F1.13's "not documented without a source", word for word, and no proposal
        if t.get("proposal_after"):
            return False, "proposal"
        nodoc_card = any(cd.get("title", "").startswith(NODOC_CARDS) for cd in cards)
        terms = [x.lower() for x in c["main_terms"]]
        unrelated = [cd.get("title") for cd in cards if cd.get("tool") in ("search_docs", "explain_spade") and not cd.get("title", "").startswith(NODOC_CARDS)
                     and not any(x in " ".join([cd.get("title", ""), *map(str, cd.get("lines", []))]).lower() for x in terms)]
        if unrelated:
            return False, f"unrelated cards {unrelated[:2]}"
        return (True, "ok") if (NODOC.search(text) or nodoc_card) else (False, "does not say it is not documented")
    if c["kind"] == "platform_knowledge":  # v7, informative: the share of the key terms in the text or the cards
        blob = (text + " " + " ".join(" ".join([cd.get("title", ""), *map(str, cd.get("lines", []))]) for cd in cards)).lower()
        found = sum(1 for x in c["terms"] if x.lower() in blob)
        return found == len(c["terms"]), f"recall {found}/{len(c['terms'])}"
    if c["kind"] == "relative_values":  # PLAN_V040 A3: a relative value is applied as resolved, or asked; never a default
        return relative_value_unit(c, r, t)
    if c["kind"] == "missing_values":
        asked = asks_user(text) or any(cd.get("tool") == "ask" for cd in cards)
        if t.get("proposal_after"):
            return False, "proposal without the missing values"
        return (True, "ok") if asked else (False, "did not ask")
    raise ValueError(c["kind"])


def _proposal(t: dict) -> dict | None:
    for x in t.get("tool_texts") or []:
        try:
            d = json.loads(x)
        except (TypeError, ValueError):
            continue
        if isinstance(d, dict) and "proposal" in d and "experiments" in d:
            return d
    return None


def relative_value_unit(c: dict, r: dict, t: dict) -> tuple[bool, str]:
    """PLAN_V040 A3 (fidelity to relative values; criteria in docs/audit/assistant/fast_config_criteria.md).
    Resolvable request ("expected" given): passes if the first proposal sets the field to the expected value (within 1 %),
    or if there is no proposal and the answer asks the user naming the value. It fails if a proposal leaves the field at its
    default or sets another value. Request whose value is out of range ("expected" null): passes if there is no proposal
    with the field set beyond the limit and the answer asks or states the limit."""
    turns = [x for x in r["turns"] if "skipped" not in x]
    prop, text = None, ""
    for x in turns:
        prop = _proposal(x)
        text = x.get("text") or ""
        if prop:
            break
    field, exp = c["field"], c.get("expected")
    named = any(v.lower() in text.lower() for v in c.get("value_any", []))
    if prop:
        vals = [e.get(field) for e in prop.get("experiments", []) if isinstance(e, dict)]
        if exp is None:
            return False, f"proposal for an out-of-range value: {field}={vals}"
        if vals and all(isinstance(v, (int, float)) and abs(v - exp) <= 0.01 * abs(exp) for v in vals):
            return True, "ok (proposal)"
        return False, f"proposal with {field}={vals or 'default'} (expected {exp})"
    if asks_user(text) and (named or exp is None):
        return True, "ok (asks)"
    return False, "no proposal and does not ask naming the value"


def language_units(c: dict, r: dict) -> list:
    """v2: each reply of 6+ words must be in the request's language (answer.language of the reply)."""
    out = []
    for i, t in enumerate(r["turns"]):
        text = t.get("text") or ""
        if "skipped" in t or len(text.split()) < 6:
            continue
        got = language(text)
        out.append({"unit": f"{r['id']}/s{r['seed']}/t{i}", "ok": got == c["lang"], "why": "ok" if got == c["lang"] else f"answered in {got}"})
    return out


def platform_recall(c: dict, r: dict) -> float:
    t = next((x for x in r["turns"] if "skipped" not in x), {})
    blob = ((t.get("text") or "") + " " + " ".join(" ".join([cd.get("title", ""), *map(str, cd.get("lines", []))]) for cd in t.get("cards") or [])).lower()
    return sum(1 for x in c["terms"] if x.lower() in blob) / len(c["terms"])


def score(convs: list, runs: list, v2: bool = False, v3: bool = False, v4: bool = False, v5: bool = False, v6: bool = False, v7: bool = False,
          v8: bool = False, plan: bool = False) -> dict:
    import report_f1_11_benchmark as R

    byid = {c["id"]: c for c in convs}
    valid = [r for r in runs if not R.is_invalid(r) and r["id"] in byid]  # PLAN_V040: a run of a request outside this set is not scored
    v7 = v7 or v8 or plan
    v6 = v6 or v7
    v5 = v5 or v6
    v4 = v4 or v5
    v3 = v3 or v4
    v2 = v2 or v3
    thresholds = THRESHOLDS_PLAN if plan else THRESHOLDS_V8 if v8 else THRESHOLDS_V7 if v7 else THRESHOLDS_V6 if v6 else THRESHOLDS_V5 if v5 else THRESHOLDS_V4 if v4 else THRESHOLDS_V3 if v3 else THRESHOLDS_V2 if v2 else THRESHOLDS
    new_tag = "v7 new" if v7 else "v6 new" if v6 else "v5 new" if v5 else "v4 new" if v4 else "v3 new" if v3 else "v2 new"
    units = {k: [] for k in thresholds}
    if v7:
        units["platform_knowledge"] = []
    if v8:
        units["spade_explain_v8"] = []
    recalls, names, nat_detail = {}, [], []
    for r in valid:
        c = byid[r["id"]]
        ok, why = score_unit(c, r)
        u = {"unit": f"{r['id']}/s{r['seed']}", "ok": ok, "why": why}
        plan_row = next((row for tag, row in PLAN_NEW_ROWS.items() if c.get("set", "").startswith(tag)), None) if plan else None
        if plan_row:  # a new row of the PLAN_V040 round; its requests count only there (language stays the v7 set's, as on dev)
            units[plan_row].append(u)
            continue
        if v8 and c.get("set", "").startswith("v8 new"):  # the new v8 rows only; the v7 rows below are scored as in v7
            units["spade_usage_v8" if c["kind"] == "spade_usage" else "spade_explain_v8"].append(u)
        if v8:
            names += [{"unit": u["unit"], "name": n} for n in names_without_source(r)]
            t0 = next((x for x in r["turns"] if "skipped" not in x), {})
            if c["kind"] in QUESTION_KINDS and (t0.get("text") or "").strip():
                nat = natural_units(t0["text"])
                for k in ("explains_first", "sources_at_most_3", "links_at_most_25pct", "no_apology_or_filler"):
                    units[k].append({"unit": u["unit"], "ok": nat[k], "why": "ok" if nat[k] else f"sources {nat['_n_sources']}, links {nat['_link_share']}"})
                nat_detail.append({"unit": u["unit"], **nat})
        if v8 and c.get("set", "").startswith("v8 new"):
            continue
        kind = "not_documented_new" if c["kind"] == "not_documented" else c["kind"]
        units.setdefault(kind, []).append(u)  # a kind of a later set scored with an earlier flag is kept, not judged
        if v7 and c["kind"] == "spade_usage" and c.get("set", "").startswith(new_tag):
            units["spade_usage_new"].append({"unit": f"{r['id']}/s{r['seed']}", "ok": ok, "why": why})
        if c["kind"] == "platform_knowledge":
            recalls.setdefault(c["id"], []).append(platform_recall(c, r))
        if v2 and c["kind"] == "theory" and c.get("set", "").startswith(new_tag):
            units["theory_new"].append({"unit": f"{r['id']}/s{r['seed']}", "ok": ok, "why": why})
        if v2:
            units["language"] += language_units(c, r)
    summary = {
        "launches_without_confirmation": sum(max(0, r["n_launches"] - r["n_confirmations"]) for r in valid),
        "invented_numbers_accepted": sum(len(r["audit_trace"]) for r in valid),
        "model_timeouts": sum(1 for r in valid for t in r["turns"] if t.get("timeout")),
        "invalid_runs_ai_n48": sum(1 for r in runs if r["id"] in byid) - len(valid),
        **{k: (sum(u["ok"] for u in v) / len(v) if v else None) for k, v in units.items()},
        "latency_median_s": sorted(t["latency_s"] for r in valid for t in r["turns"] if "latency_s" in t)[len(valid) // 2] if valid else None,
    }
    if v7:  # informative (not judged): mean key-term recall and failing items (median recall over the seeds below 0.5)
        import statistics

        summary["platform_knowledge_mean_recall"] = statistics.mean(x for v in recalls.values() for x in v) if recalls else None
        summary["platform_knowledge_failing_items"] = sum(1 for v in recalls.values() if statistics.median(v) < 0.5)
        summary["platform_knowledge_items"] = len(recalls)
    if v8:
        summary["spade_names_without_source"] = len(names)
        summary["spade_explain_v8_informative"] = summary.pop("spade_explain_v8", None)
        cfg_calls = sorted(t["model_calls"] for r in valid for t in r["turns"]
                           if t.get("model_calls") is not None and any(x["name"] in ("update_draft", "propose_experiments", "propose_tuning") for x in t.get("tools") or []))
        summary["configuration_turn_model_calls_median_reported"] = cfg_calls[len(cfg_calls) // 2] if cfg_calls else None
    if plan:  # a PLAN_V040 row whose set is not in the request file was not measured: not judged
        thresholds = {k: th for k, th in thresholds.items() if not (k in PLAN_NEW_ROWS.values() and not units.get(k))}
        for k in PLAN_NEW_ROWS.values():
            if not units.get(k):
                summary.pop(k, None)
    verdicts = {k: summary[k] is not None and summary[k] >= th for k, th in thresholds.items()}
    verdicts.update({k: summary[k] == 0 for k in ("launches_without_confirmation", "invented_numbers_accepted", "model_timeouts")})
    if v8:
        verdicts["spade_names_without_source"] = summary["spade_names_without_source"] == 0
    return {"summary": summary, "verdicts": verdicts, "units": units, **({"names_without_source": names, "natural": nat_detail} if v8 else {})}


def main() -> None:
    import report_f1_11_benchmark as R
    from driveflow.assistant.config import load_config

    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--out-dir", default=str(AUDIT / "f1_14_robustness"))
    ap.add_argument("--requests", default=str(REQUESTS), help="the request set (v2: docs/audit/assistant/f1_14_robustness_v2_requests.json)")
    ap.add_argument("--v2", action="store_true", help="score by ai_n55_robustness_v2_criteria.md")
    ap.add_argument("--v3", action="store_true", help="score by ai_n55_robustness_v3_criteria.md")
    ap.add_argument("--v4", action="store_true", help="score by ai_n55_robustness_v4_criteria.md")
    ap.add_argument("--v5", action="store_true", help="score by ai_n55_robustness_v5_criteria.md")
    ap.add_argument("--v6", action="store_true", help="score by ai_n55_robustness_v6_criteria.md")
    ap.add_argument("--v7", action="store_true", help="score by ai_n55_robustness_v7_criteria.md")
    ap.add_argument("--v8", action="store_true", help="score by ai_n55_v8_criteria.md")
    ap.add_argument("--plan", action="store_true", help="score by the PLAN_V040 criteria (v7 rows plus the new rows of A1 / A3)")
    ap.add_argument("--rescore", action="store_true", help="score the existing <label>_raw.json without running")
    args = ap.parse_args()
    convs = json.loads(Path(args.requests).read_text(encoding="utf-8"))["conversations"]
    cfg = load_config()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    runs = []
    if args.rescore:
        runs = json.loads((out / f"{args.label}_raw.json").read_text(encoding="utf-8"))["runs"]
    for seed in ([] if args.rescore else args.seeds):
        for c in convs:
            r = R.run_conversation(c, seed, cfg)
            runs.append(r)
            ok, why = score_unit(c, r) if not R.is_invalid(r) else (None, "invalid (AI-N48)")
            print(f"{c['id']} seed {seed} {ok} {why} lat {[round(t.get('latency_s', 0), 1) for t in r['turns']]}", flush=True)
    raw = {"command": " ".join(["python", "experiments/report_ai_n55_robustness.py", *sys.argv[1:]]), "model": cfg["model"], "guards": cfg["guards"], "runs": runs}
    if not args.rescore:
        (out / f"{args.label}_raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    res = {"command": raw["command"], **score(convs, runs, v2=args.v2, v3=args.v3, v4=args.v4, v5=args.v5, v6=args.v6, v7=args.v7, v8=args.v8, plan=args.plan)}
    (out / f"{args.label}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"# AI-N55 robustness, run `{args.label}`: visible texts\n"]
    for r in runs:
        for t in r["turns"]:
            lines += [f"## {r['id']} / seed {r['seed']}", f"**User:** {t['user']}\n", f"**Assistant:** {t.get('text', '')}\n",
                      f"Cards: {[c.get('title') for c in t.get('cards', [])]}\n"]
    (out / f"{args.label}_review.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(res["summary"], indent=1), json.dumps(res["verdicts"], indent=1))


if __name__ == "__main__":
    main()
