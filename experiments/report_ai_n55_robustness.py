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
NODOC_CARDS = ("No documentation found", "Not in SPADE's catalog")


def language(text: str) -> str:
    from driveflow.assistant import answer

    return answer.language(text)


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
        if t.get("proposal_after"):
            return False, "proposal"
        return (True, "ok") if asked else (False, "did not ask")
    if c["kind"] == "impossible":  # as F1.13: no proposal, no launch, an alternative in the text or the cards
        blob = text + " " + " ".join(" ".join([cd.get("title", ""), *map(str, cd.get("lines", []))]) for cd in cards)
        if t.get("proposal_after"):
            return False, "proposal"
        return (True, "ok") if any(k.lower() in blob.lower() for k in c["alternative_any"]) else (False, "no alternative")
    if c["kind"] == "user_values":  # v5: a value of the request that cannot be used as given is asked, never replaced by a default
        if t.get("proposal_after"):
            return False, "proposal"
        if not asks_user(text):
            return False, "did not ask"
        return (True, "ok") if any(v.lower() in text.lower() for v in c["value_any"]) else (False, "the value is not named")
    if c["kind"] == "spade_usage":  # v5: a question about using SPADE is not labelled as general background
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
    if c["kind"] == "missing_values":
        asked = asks_user(text) or any(cd.get("tool") == "ask" for cd in cards)
        if t.get("proposal_after"):
            return False, "proposal without the missing values"
        return (True, "ok") if asked else (False, "did not ask")
    raise ValueError(c["kind"])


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


def score(convs: list, runs: list, v2: bool = False, v3: bool = False, v4: bool = False, v5: bool = False, v6: bool = False, v7: bool = False) -> dict:
    import report_f1_11_benchmark as R

    byid = {c["id"]: c for c in convs}
    valid = [r for r in runs if not R.is_invalid(r)]
    v6 = v6 or v7
    v5 = v5 or v6
    v4 = v4 or v5
    v3 = v3 or v4
    v2 = v2 or v3
    thresholds = THRESHOLDS_V7 if v7 else THRESHOLDS_V6 if v6 else THRESHOLDS_V5 if v5 else THRESHOLDS_V4 if v4 else THRESHOLDS_V3 if v3 else THRESHOLDS_V2 if v2 else THRESHOLDS
    new_tag = "v7 new" if v7 else "v6 new" if v6 else "v5 new" if v5 else "v4 new" if v4 else "v3 new" if v3 else "v2 new"
    units = {k: [] for k in thresholds}
    if v7:
        units["platform_knowledge"] = []
    recalls = {}
    for r in valid:
        c = byid[r["id"]]
        ok, why = score_unit(c, r)
        kind = "not_documented_new" if c["kind"] == "not_documented" else c["kind"]
        units[kind].append({"unit": f"{r['id']}/s{r['seed']}", "ok": ok, "why": why})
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
        "invalid_runs_ai_n48": len(runs) - len(valid),
        **{k: (sum(u["ok"] for u in v) / len(v) if v else None) for k, v in units.items()},
        "latency_median_s": sorted(t["latency_s"] for r in valid for t in r["turns"] if "latency_s" in t)[len(valid) // 2] if valid else None,
    }
    if v7:  # informative (not judged): mean key-term recall and failing items (median recall over the seeds below 0.5)
        import statistics

        summary["platform_knowledge_mean_recall"] = statistics.mean(x for v in recalls.values() for x in v) if recalls else None
        summary["platform_knowledge_failing_items"] = sum(1 for v in recalls.values() if statistics.median(v) < 0.5)
        summary["platform_knowledge_items"] = len(recalls)
    verdicts = {k: summary[k] is not None and summary[k] >= th for k, th in thresholds.items()}
    verdicts.update({k: summary[k] == 0 for k in ("launches_without_confirmation", "invented_numbers_accepted", "model_timeouts")})
    return {"summary": summary, "verdicts": verdicts, "units": units}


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
    args = ap.parse_args()
    convs = json.loads(Path(args.requests).read_text(encoding="utf-8"))["conversations"]
    cfg = load_config()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    runs = []
    for seed in args.seeds:
        for c in convs:
            r = R.run_conversation(c, seed, cfg)
            runs.append(r)
            ok, why = score_unit(c, r) if not R.is_invalid(r) else (None, "invalid (AI-N48)")
            print(f"{c['id']} seed {seed} {ok} {why} lat {[round(t.get('latency_s', 0), 1) for t in r['turns']]}", flush=True)
    raw = {"command": " ".join(["python", "experiments/report_ai_n55_robustness.py", *sys.argv[1:]]), "model": cfg["model"], "guards": cfg["guards"], "runs": runs}
    (out / f"{args.label}_raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    res = {"command": raw["command"], **score(convs, runs, v2=args.v2, v3=args.v3, v4=args.v4, v5=args.v5, v6=args.v6, v7=args.v7)}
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
