"""B8 (PLAN_V040): the writer's rows, scored from the raw files of the pipeline's runs (pipeline_vs_agent_criteria.md).

For every turn with pipeline events:
- names without source / internal names: writer.guards on the shown text, with the turn's cards and facts as sources;
- numbers outside the facts: the same guard;
- language: answer.language of the shown text against the conversation's language (texts of 3+ words);
- template use: writer calls that fell back to the template, over writer calls.

Fixed texts (proposal, launch, not simulable...) come from SPADE and are counted, but cannot fail the name or number row
by construction; they are reported separately.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def turns(raw: dict):
    for r in raw.get("runs", raw.get("results", [])) if isinstance(raw, dict) else raw:
        for t in r.get("turns", []):
            if t.get("pipeline"):
                yield r, t


def main() -> int:
    from driveflow.assistant import answer
    from driveflow.assistant.pipeline import writer

    ap = argparse.ArgumentParser()
    ap.add_argument("raw", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    n = {"turns": 0, "llm_writes": 0, "template_after_llm": 0, "names": 0, "numbers": 0, "internal": 0, "lang_checked": 0, "lang_ok": 0,
         "by": {}}
    bad = []
    for path in a.raw:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        for r, t in turns(raw):
            n["turns"] += 1
            w = t["pipeline"].get("pipeline_write", {})
            facts = t["pipeline"].get("pipeline_facts", {}).get("facts", {})
            by = w.get("by", "?")
            n["by"][by] = n["by"].get(by, 0) + 1
            if by == "llm" or (by == "template" and w.get("failed_guards")):
                n["llm_writes"] += 1
                n["template_after_llm"] += by == "template"
            text = t.get("text") or ""
            lang = answer.language(" ".join(x for x in r.get("user_texts", []) if not x.startswith("[SPADE")))
            if len(re.findall(r"[^\W\d_]{2,}", text)) >= 3:
                n["lang_checked"] += 1
                n["lang_ok"] += answer.language(text) == lang
            # second round (AI-N66, reported): a shown text that claims an action the turn did not do
            class A:
                tools_used = [x["name"] for x in t.get("tools", []) if x.get("ok")]
                recorded = (facts or {}).get("recorded") if isinstance(facts, dict) else None
            claims = writer.unsupported_actions(text, A)
            if claims:
                n["actions"] = n.get("actions", 0) + 1
                bad.append({"id": r.get("id"), "seed": r.get("seed"), "failed": "action_claim:" + ",".join(claims), "text": text[:200]})
            if by in ("llm",):
                class F:  # the facts' numbers as the writer saw them
                    numbers = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", json.dumps(facts))]
                sources = json.dumps(t.get("cards", []), ensure_ascii=False) + json.dumps(facts, ensure_ascii=False)
                failed = writer.guards(text.split(":", 1)[-1] if text.startswith(tuple(writer.LABEL.values())) else text, F, t.get("user", ""), sources, lang)
                for f in failed:
                    key = "internal" if f == "internal_name" else "names" if f.startswith("name") else "numbers" if f.startswith("number") else None
                    if key:
                        n[key] += 1
                        bad.append({"id": r.get("id"), "seed": r.get("seed"), "failed": f, "text": text[:200]})
    out = {"turns": n["turns"], "by": n["by"], "names_without_source": n["names"] + n["internal"], "internal_names": n["internal"],
           "numbers_outside_facts": n["numbers"], "language": round(n["lang_ok"] / max(1, n["lang_checked"]), 4),
           "template_use": round(n["template_after_llm"] / max(1, n["llm_writes"]), 4), "llm_writes": n["llm_writes"],
           "action_claims_shown": n.get("actions", 0), "bad": bad[:30]}
    print(json.dumps({k: v for k, v in out.items() if k != "bad"}))
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
