"""Training data for the platform retraining (platform_retrain_criteria.md, committed before any training).

    python experiments/build_platform_sft.py <eval_dataset_platform.jsonl> <split.json> <out.jsonl>

TRAIN items only. One trajectory per variant: SPADE's system prompt, the question-mode tool schemas, the user's text,
set_mode + search_code (the reference's key terms), the real search_code result, and the final answer (the reference in
the variant's language with the file:line of matching hits; requests end with the proposal-only sentence). No thinking
text in the targets: the direct path is what is taught (speed)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))


def main(dataset: str, split_path: str, out: str) -> None:
    from driveflow.assistant import catalog, cli, code_search, guardrails
    from report_platform_eval import terms

    sp = json.loads(Path(split_path).read_text(encoding="utf-8"))["split"]
    rows = [json.loads(x) for x in Path(dataset).read_text(encoding="utf-8").splitlines() if x.strip()]
    by_name = {t.name: t for t in catalog.CATALOG_TOOLS + code_search.CODE_TOOLS}
    from driveflow.assistant.core.loop import SET_MODE
    by_name["set_mode"] = SET_MODE
    schemas = [by_name[n].schema() for n in ("set_mode", "explain_spade", "search_docs", "search_code")]
    system = cli.system_prompt(None)
    n = 0
    with open(out, "w", encoding="utf-8") as fh:
        for r in rows:
            if sp[r["base_id"]] != "train":
                continue
            ts = terms(r["reference_answers"]["en"])
            idents = [t for t in ts if not t.replace(".", "").replace(",", "").isdigit()]
            query = " ".join(idents[:6]) or r["variants"][0]["prompt_text"]
            try:
                result = code_search.search_code(None, query)
            except Exception as exc:  # noqa: BLE001 -- recorded as the tool's error, as the loop would
                result = {"error": str(exc)}
            hits = result.get("hits", [])
            for v in r["variants"]:
                lang = v["language"]
                parts = {p for t in idents for p in [t, *t.split(".")]}
                cited = [h["cite"] for h in hits if h["name"] in parts or any(h["file"].endswith(t.replace(".", "/") + ".py") for t in idents)][:4]
                answer = r["reference_answers"][lang]
                if cited:
                    answer += ("\n\nFuente: " if lang == "es" else "\n\nSource: ") + ", ".join(cited)
                if r["item_type"] == "implementation_request":
                    answer += "\n\n" + guardrails.PROPOSAL_ONLY[lang]
                calls = [{"type": "function", "function": {"name": "set_mode", "arguments": {"mode": "question"}}},
                         {"type": "function", "function": {"name": "search_code", "arguments": {"query": query}}}]
                messages = [{"role": "system", "content": system}, {"role": "user", "content": v["prompt_text"]},
                            {"role": "assistant", "content": "", "tool_calls": calls},
                            {"role": "tool", "name": "set_mode", "content": json.dumps({"mode": "question", "tools_now": ["set_mode", "explain_spade", "search_docs", "search_code"]})},
                            {"role": "tool", "name": "search_code", "content": json.dumps(result, ensure_ascii=False)},
                            {"role": "assistant", "content": answer}]
                fh.write(json.dumps({"variant_id": v["variant_id"], "base_id": r["base_id"], "item_type": r["item_type"], "tools": schemas,
                                     "messages": messages}, ensure_ascii=False) + "\n")
                n += 1
    print(f"{out}: {n} trajectories")


if __name__ == "__main__":
    main(*sys.argv[1:4])
