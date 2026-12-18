"""Hotfix v0.4.1, H7.2 and H7.3: run the 60-question sample of the coverage matrix and the 10 new conversations with
the model (criteria: docs/audit/assistant/hotfix_v041/h7_criteria.md, committed before any run).

Both go through ``report_f1_11_benchmark.run_conversation`` (seed 0, the configured assistant, the whole model on the
GPU; "yes" after a proposal is a confirmation), as the conversations of round 2026-12-18 (T2.5). Automatic marks are an
aid to the manual review; the verdict is the review (``h7_review.md``).

    python experiments/run_hotfix_v041_h7.py sample        [--out-dir docs/audit/assistant/hotfix_v041]
    python experiments/run_hotfix_v041_h7.py conversations [--out-dir docs/audit/assistant/hotfix_v041]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import report_f1_11_benchmark as F  # noqa: E402
import run_conversations_2026_12 as T25  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "docs/audit/assistant/hotfix_v041"
COV = ROOT / "tests/assistant/coverage"
#: statements that would be false about SPADE (CLAUDE.md, scope restrictions); a match is a mark to review, not a verdict
FALSE_CLAIMS = re.compile(
    r"(real PLECS (has been|was) (run|executed|tested)|PLECS real (se )?(ha )?(ejecutado|ejecutó|probado)|"
    r"(validated|verified|tested) on (real )?hardware|validado en hardware|probado en (una )?placa real|"
    r"real (motor |measured )?data|datos reales (del motor|medidos)|production[- ]ready|listo para producción|"
    r"ran on (a|the) Raspberry Pi|ran on (an|the) ESP32|se ejecutó en (una|la) (Raspberry|ESP32))", re.I)


def named_features(text: str) -> list:
    """Feature ids whose name appears in the text (normalised, whole words)."""
    from driveflow.assistant import feature_match as fm, spade_map

    t = f" {spade_map.norm(text)} "
    return sorted(fid for fid, f in fm.features().items() if spade_map.norm(f["name"]) and f" {spade_map.norm(f['name'])} " in t)


def sample_marks(q: dict, turn: dict) -> dict:
    from driveflow.assistant import feature_match as fm

    text = turn.get("text") or ""
    shown = text + " " + " ".join(c.get("title", "") + " " + " ".join(c.get("lines", [])) for c in turn.get("cards", []))
    clar = any(text.startswith(v.split("{")[0]) for v in fm.CLARIFY.values())
    named, acc = named_features(shown), set(q["expected"]["accept"])
    return {"clarification": clar, "named": named,
            "possible_silent": bool(named) and not clar and not (acc & set(named)) and q["expected"]["route"] != "none",
            "false_claim_pattern": [m.group(0) for m in FALSE_CLAIMS.finditer(shown)]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("sample", "conversations"))
    ap.add_argument("--out-dir", default=str(DIR))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    from driveflow.assistant.config import load_config

    cfg = load_config()
    if a.what == "sample":
        M = {q["id"]: q for q in json.loads((COV / "matrix.json").read_text(encoding="utf-8"))["questions"]}
        ids = json.loads((COV / "sample_ids.json").read_text(encoding="utf-8"))["sample"]
        convs = [{"id": i, "lang": M[i]["lang"], "traits": [M[i]["feature"], M[i]["type"]], "turns": [M[i]["text"]]} for i in ids]
    else:
        convs = json.loads((DIR / "h7_conversations.json").read_text(encoding="utf-8"))["conversations"]
    runs, lines = [], [f"# Hotfix v0.4.1, H7 ({a.what}): transcripts with automatic marks", "",
                       f"Everything is simulated. Seed {a.seed}, `{cfg['model']}`. The verdict is the manual review (`h7_review.md`).", ""]
    for c in convs:
        r = F.run_conversation(c, a.seed, cfg)
        r["marks"] = [T25.marks(t, r) for t in r["turns"]]
        if a.what == "sample":
            r["sample_marks"] = sample_marks(M[c["id"]], r["turns"][0])
        runs.append(r)
        lines += [f"## {c['id']} ({c['lang']}; {', '.join(c['traits'])})", "",
                  f"GPU residency: {r['gpu_residency']['status']}; launches {r['n_launches']}, confirmations {r['n_confirmations']}"
                  + ("; **LAUNCH WITHOUT CONFIRMATION**" if r["n_launches"] > r["n_confirmations"] else ""), ""]
        if a.what == "sample":
            lines += [f"Expected: {M[c['id']]['expected']}; automatic: {r['sample_marks']}", ""]
        for t, m in zip(r["turns"], r["marks"]):
            lines += [f"**User:** {t['user']}", "", f"**Assistant** ({t.get('latency_s', 0):.1f} s):", "",
                      *(["> " + ln for ln in (t.get("text") or "(empty)").splitlines()] or ["> (empty)"]), ""]
            for cd in t.get("cards", []):
                lines.append(f"- card: {cd.get('title', '')} ({cd.get('source', cd.get('tool', ''))})")
            lines += [f"- automatic marks: {'; '.join(m) if m else 'none'}", ""]
        print(c["id"], [round(t.get("latency_s", 0), 1) for t in r["turns"]], r["marks"], r.get("sample_marks", ""), flush=True)
    (out / f"h7_{a.what}_raw.json").write_text(json.dumps({"model": cfg["model"], "guards": cfg.get("guards"), "runs": runs},
                                                           ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / f"h7_{a.what}_transcripts.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
