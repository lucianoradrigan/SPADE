"""Round 2026-12-18 T2.5: run the 20 realistic conversations (informative, not decisive) and write their transcripts.

Every conversation runs once (seed 0) with the configured assistant, through `report_f1_11_benchmark.run_conversation`. That is the same runner as F1.13: "yes" / "sí" / "dale" after a proposal is a confirmation, and the whole model must be on the GPU (AI-N48).

**Automatic marks per turn:**
- **slow:** more than 20 s;
- **unsourced number:** a number in the answer that is not in the user's words, the tool results or the cards;
- **launch without confirmation;**
- **empty or fixed fallback answer;**
- **internal tool name** shown to the user.

The marks "answered badly" and "confused" are added by hand, after reading, in `review.md`.

    python experiments/run_conversations_2026_12.py [--out-dir docs/audit/assistant/conversations_2026-12]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import report_f1_11_benchmark as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "docs/audit/assistant/conversations_2026-12"
TOOL_NAMES = re.compile(r"\b(explain_spade|search_docs|describe_plant|update_draft|propose_experiments|propose_tuning|run_experiments|run_tuning|"
                        r"set_mode|suggest_value|describe_tunable|get_job_status|summarize_results|recommend_plant|check_requirements)\b")


def marks(turn: dict, run: dict) -> list:
    from driveflow.assistant.core.loop import EMPTY_FALLBACK, STOP_MESSAGES

    out = []
    text = turn.get("text") or ""
    if turn.get("latency_s", 0) > 20:
        out.append(f"slow ({turn['latency_s']:.1f} s)")
    if not text.strip() or text in {EMPTY_FALLBACK, *STOP_MESSAGES.values()}:
        out.append("empty or fixed fallback answer")
    if TOOL_NAMES.search(text):
        out.append("internal tool name: " + TOOL_NAMES.search(text).group(0))
    known = " ".join([*run["user_texts"], *turn.get("tool_texts", []),
                      *(" ".join([c.get("title", ""), *c.get("lines", [])]) for c in turn.get("cards", []))])
    known_nums = set(F._nums(known))
    loose = [n for n in F._nums(text) if n not in known_nums]
    if loose:
        out.append("unsourced number(s): " + ", ".join(str(n) for n in loose[:6]))
    if turn.get("error"):
        out.append("error: " + turn["error"][:120])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(DIR))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    convs = json.loads((DIR / "requests.json").read_text(encoding="utf-8"))["conversations"]
    from driveflow.assistant.config import load_config

    cfg = load_config()
    runs, lines = [], ["# Realistic conversations, 2026-12 (T2.5): transcripts with automatic marks", "",
                       "Informative, not decisive. Everything is simulated. Seed 0, `qwen3.5:9b`. Manual marks are in `review.md`.", ""]
    for c in convs:
        r = F.run_conversation(c, a.seed, cfg)
        r["marks"] = [marks(t, r) for t in r["turns"]]
        runs.append(r)
        lines += [f"## {c['id']} ({c['lang']}; {', '.join(c['traits'])})", "",
                  f"GPU residency: {r['gpu_residency']['status']}; launches {r['n_launches']}, confirmations {r['n_confirmations']}"
                  + ("; **LAUNCH WITHOUT CONFIRMATION**" if r["n_launches"] > r["n_confirmations"] else ""), ""]
        for t, m in zip(r["turns"], r["marks"]):
            lines += [f"**User:** {t['user']}", "", f"**Assistant** ({t.get('latency_s', 0):.1f} s):", "",
                      *(["> " + ln for ln in (t.get("text") or "(empty)").splitlines()] or ["> (empty)"]), ""]
            for cd in t.get("cards", []):
                lines.append(f"- card: {cd.get('title', '')} ({cd.get('source', cd.get('tool', ''))})")
            lines += [f"- automatic marks: {'; '.join(m) if m else 'none'}", ""]
        print(c["id"], [round(t.get("latency_s", 0), 1) for t in r["turns"]], r["marks"], flush=True)
    (out / "raw.json").write_text(json.dumps({"model": cfg["model"], "guards": cfg.get("guards"), "runs": runs}, ensure_ascii=False, indent=1, default=str),
                                  encoding="utf-8")
    (out / "transcripts.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
