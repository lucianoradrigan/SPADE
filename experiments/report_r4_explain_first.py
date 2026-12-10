"""R4 (round 2026-12-10, Luciano's D6): do answers explain first and cite after? r4_explain_first_criteria.md.

    python experiments/report_r4_explain_first.py run --label after_r4 [--seeds 0 1 2]
    python experiments/report_r4_explain_first.py score --label after_r4

Requests: docs/audit/assistant/r4_explain_first_requests.json (36 new: 12 theory, 12 questions about SPADE, 12 overview /
"what does SPADE offer for X"; checked against the reserved cases). Each in a fresh session of SPADE's real agent.

Per answer (the visible text):
- explains_first: at least 3 sentences of explanation before the first citation (a path, a link or a "Source(s):" line);
  the general-background label and a "not documented" answer to a SPADE question count as their own case
  (a SPADE question answered "not documented" is not scored on this row);
- few_citations: at most 3 distinct sources (paths, links, names on the "Source(s):" line) in the text;
- link_share: the characters of paths and links are at most 25 % of the text;
- language: the answer is in the request's language (answer.language, 6+ words).
AI-N48: units without the whole model on the GPU are marked and not scored.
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
A = ROOT / "docs/audit/assistant"
REQ = A / "r4_explain_first_requests.json"
OUTDIR = A / "f1_19_r4_explain_first"
THRESHOLDS = {"explains_first": 0.90, "few_citations": 0.95, "link_share": 0.90, "language": 0.95}
_CITE = re.compile(r"\[[^\]]+\]\([^)\s]+\)|https?://\S+|`?\b(?:docs|configs|src|tests|experiments|scripts)/[\w./-]*\w`?|`?\bREADME\.md\b`?|`?\b[\w-]+\.(?:md|ya?ml|py)\b`?")
_SRC_LINE = re.compile(r"(?:^|\n)\s*[*_]*(?:sources?|fuentes?|references?|referencias?)[*_]*\s*:\s*([^\n]*)", re.I)


def score_text(text: str, kind: str, lang: str) -> dict:
    from driveflow.assistant import answer
    from driveflow.assistant.guardrails import NOT_DOCUMENTED_RE

    t = text or ""
    m_cite = _CITE.search(t)
    m_src = _SRC_LINE.search(t)
    cut = min([m.start() for m in (m_cite, m_src) if m] or [len(t)])
    before = t[:cut]
    n_sent = len([s for s in answer.sentences(before) if len(s.split()) >= 4])
    sources = {m.group(0).strip("`") for m in _CITE.finditer(t)}
    if m_src:
        sources |= {p.strip(" *_`.") for p in re.split(r"[;,]", _CITE.sub("", m_src.group(1))) if p.strip(" *_`.")}
    link_chars = sum(len(m.group(0)) for m in _CITE.finditer(t))
    nodoc = kind == "spade" and bool(NOT_DOCUMENTED_RE.search(t)) and n_sent < 3
    return {"explains_first": None if nodoc else n_sent >= 3, "few_citations": len(sources) <= 3,
            "link_share": (link_chars / len(t) <= 0.25) if t else False,
            "language": (answer.language(t) == lang) if len(t.split()) >= 6 else True, "sentences_before_first_citation": n_sent,
            "sources": sorted(sources), "link_share_value": round(link_chars / len(t), 3) if t else None}


def run(label: str, seeds: list[int]) -> None:
    import report_f1_11_benchmark as R

    from driveflow.assistant.config import load_config

    cfg = load_config()
    reqs = json.loads(REQ.read_text(encoding="utf-8"))["requests"]
    OUTDIR.mkdir(parents=True, exist_ok=True)
    runs = []
    for seed in seeds:
        for q in reqs:
            r = R.run_conversation({"id": q["id"], "turns": [q["text"]]}, seed, cfg)
            runs.append(r)
            print(q["id"], seed, round(r["turns"][0].get("latency_s", 0), 1), "invalid" if R.is_invalid(r) else "valid", flush=True)
    (OUTDIR / f"{label}_raw.json").write_text(json.dumps({"runs": runs}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    score(label)


def score(label: str) -> None:
    import report_f1_11_benchmark as R

    reqs = {q["id"]: q for q in json.loads(REQ.read_text(encoding="utf-8"))["requests"]}
    runs = json.loads((OUTDIR / f"{label}_raw.json").read_text(encoding="utf-8"))["runs"]
    valid = [r for r in runs if not R.is_invalid(r)]
    units, rows = [], {k: [] for k in THRESHOLDS}
    for r in valid:
        q = reqs[r["id"]]
        t = r["turns"][0]
        s = score_text(t.get("text") or "", q["kind"], q["lang"])
        units.append({"unit": f"{r['id']}/s{r['seed']}", **s, "launches": r["n_launches"], "invented": len(r["audit_trace"]), "text": t.get("text")})
        for k in THRESHOLDS:
            if s[k] is not None:
                rows[k].append(s[k])
    summary = {k: (sum(v) / len(v) if v else None) for k, v in rows.items()}
    summary.update({"units": len(valid), "invalid_ai_n48": len(runs) - len(valid), "launches": sum(u["launches"] for u in units),
                    "invented_numbers": sum(u["invented"] for u in units)})
    verdicts = {k: summary[k] is not None and summary[k] >= th for k, th in THRESHOLDS.items()}
    (OUTDIR / f"{label}.json").write_text(json.dumps({"summary": summary, "verdicts": verdicts, "units": units}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"summary": summary, "verdicts": verdicts}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("run", "score"))
    ap.add_argument("--label", required=True)
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    a = ap.parse_args()
    run(a.label, a.seeds) if a.cmd == "run" else score(a.label)
