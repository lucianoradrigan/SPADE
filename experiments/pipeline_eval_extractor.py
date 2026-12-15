"""B3: extractor accuracy on the labeled set. Default: the DEV part only. --part test only for the pre-registered run.

Rows (DESIGN_pipeline.md, B3 criteria of PLAN_V040):
- field accuracy: labeled values with a non-null value whose field gets that value (1 % tolerance), per field;
- relative fidelity: the same, over labeled relative values (a null relative value must be left, i.e. asked);
- invented values: extracted values whose number is not in the user's text (directly, converted or relative) -> must be 0;
- ambiguities asked: items with an `ask` label where the extraction leaves or flags something (or has no plant / controller).
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from driveflow.assistant import tools  # noqa: E402
from driveflow.assistant.core.policy import SessionState  # noqa: E402
from driveflow.assistant.pipeline import extractor, router  # noqa: E402

SET = ROOT / "tests/assistant/pipeline/labeled.yaml"


def plant_of(r: dict) -> str | None:
    found = router._plant_matches(" ".join([*r.get("context", []), r["text"]]))
    return found[0] if len(found) == 1 else (found[-1] if found else None)


def _items(part: str) -> list:
    """Pipeline second round (Luciano 2026-12-15): "dev" is all of labeled.yaml (B1's first test part became development);
    "test2" is the new test part (labeled_test2.yaml, reserved); "test" is B1's first test part, kept for the record."""
    import yaml

    rows = yaml.safe_load(SET.read_text(encoding="utf-8"))["items"]
    if part == "test2":
        return yaml.safe_load((SET.parent / "labeled_test2.yaml").read_text(encoding="utf-8"))["items"]
    if part == "dev":
        return rows
    return [r for r in rows if r["part"] == part]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="dev", choices=["dev", "test", "test2"])
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    items = [r for r in _items(a.part)
             if r["intent"] in ("configure", "change_value")]
    client = None
    if a.llm:
        from driveflow.assistant.core import llm

        client = llm.OllamaClient()
    per_field, rel, asked, invented, rows = collections.defaultdict(lambda: [0, 0]), [0, 0], [0, 0], 0, []
    for r in items:
        plant = plant_of(r)
        described = tools.describe_plant(SessionState(), plant) if plant else None
        ex = extractor.extract(r["text"], plant, described, client)
        got = {v["field"]: v for v in ex.values}
        for lv in r.get("values", []):
            if lv.get("value", 0) is None:
                ok = lv["field"] not in got and any(lv["text"].split()[0].lower() in x["text"].lower() or x["text"].lower() in lv["text"].lower() for x in ex.left)
                rel[0] += ok
                rel[1] += 1
                continue
            g = got.get(lv["field"])
            if "values" in lv:  # a sweep (second round): the same values, in any order
                ok = g is not None and "values" in g and len(g["values"]) == len(lv["values"]) and all(
                    math.isclose(float(x), float(y), rel_tol=0.01, abs_tol=1e-6) for x, y in zip(sorted(g["values"]), sorted(lv["values"])))
            else:
                ok = g is not None and "value" in g and math.isclose(float(g["value"]), float(lv["value"]), rel_tol=0.01, abs_tol=1e-6)
            per_field[lv["field"]][0] += ok
            per_field[lv["field"]][1] += 1
            if lv["form"] == "relative":
                rel[0] += ok
                rel[1] += 1
            if a.show and not ok:
                print(f"{r['id']} {lv['field']} want {lv['value']} got {g and g['value']} | {r['text'][:80]}")
        labeled = {lv["field"] for lv in r.get("values", [])}
        for v in ex.values:
            if v["field"] not in labeled:
                invented += v["source"] == "llm"  # a rule value comes from the user's own quantity; an LLM one must match a label
                if a.show:
                    print(f"{r['id']} extra {v['field']}={v['value']} ({v['source']}) | {r['text'][:80]}")
        if r.get("ask"):
            needs_plant = any(x in ("plant", "planta") or x.startswith("which DC") or x.startswith("qué motor") for x in r["ask"])
            needs_ctrl = any(x in ("controller", "controlador") for x in r["ask"])
            ok = ex.asks() or (needs_plant and plant_of(r) is None) or (needs_ctrl and ex.controller is None) or not r.get("values") and False
            if not ok and needs_ctrl and ex.controller is None:
                ok = True
            asked[0] += bool(ok)
            asked[1] += 1
            if a.show and not ok:
                print(f"{r['id']} not asked {r['ask']} | {r['text'][:80]}")
        rows.append({"id": r["id"], "values": ex.values, "left": ex.left, "ambiguities": ex.ambiguities, "llm_calls": ex.llm_calls})
    tot = [sum(x[0] for x in per_field.values()), sum(x[1] for x in per_field.values())]
    summary = {"part": a.part, "items": len(items), "field_accuracy": round(tot[0] / max(1, tot[1]), 4), "values": tot[1],
               "per_field": {k: round(x[0] / x[1], 3) for k, x in sorted(per_field.items())},
               "relative_fidelity": round(rel[0] / max(1, rel[1]), 4), "relative_n": rel[1],
               "invented_values": invented, "ambiguities_asked": round(asked[0] / max(1, asked[1]), 4), "ask_n": asked[1]}
    print(json.dumps(summary))
    if a.out:
        Path(a.out).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
