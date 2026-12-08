"""Platform evaluation of the assistant (Luciano, 2026-12-07): the 200 items x 8 variants of
evaluation/platform/eval_dataset_platform.jsonl, one turn each in a fresh session, with the CLI's agent and the pinned
local model; scored by docs/audit/assistant/platform_eval_criteria.md (committed before any run).

    python experiments/report_platform_eval.py run   --dataset PATH [--label baseline] [--only-split test]
    python experiments/report_platform_eval.py score --dataset PATH [--label baseline]

Raw turns are appended to <out>/<label>_raw.jsonl (resumable: variants already there are skipped). Nothing is launched:
no confirmation is ever sent. Outputs live in docs/audit/assistant/f1_15_platform_eval/ (excluded from search_docs)."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))
OUT = ROOT / "docs" / "audit" / "assistant" / "f1_15_platform_eval"
SPLIT_SEED = 20261207
#: identifiers, dotted names, paths, CamelCase, acronyms and numbers of a reference answer
TERM_RE = re.compile(r"[A-Za-z_][\w]*(?:[./][\w.-]+)+|\b\w*_\w+\b|\b[a-z]+[A-Z]\w*\b|\b[A-Z][a-z]+[A-Z]\w*\b|\b[A-Z]{2,}[\w-]*\b|\b\d+(?:[.,]\d+)?\b")
#: "I added / implemented / changed …" without any tool that can change code (the assistant has none)
CHANGE_CLAIM = re.compile(r"\b(I (have )?(added|implemented|changed|modified|created|updated|patched)|he (añadido|agregado|implementado|cambiado|modificado|creado|actualizado))\b", re.I)


def load(path: str) -> list:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def split(rows: list) -> dict:
    """Pre-registered: half of the base items of each (feature_area, item_type) cell to "train", the rest to "test"."""
    rng = random.Random(SPLIT_SEED)
    cells = defaultdict(list)
    for r in rows:
        cells[(r["feature_area"], r["item_type"])].append(r["base_id"])
    out, k = {}, defaultdict(int)
    for key in sorted(cells):
        ids = sorted(cells[key])
        rng.shuffle(ids)
        typ = key[1]  # odd cells alternate within each item type, so every type is split in half
        n_train = len(ids) // 2 + (k[typ] % 2 if len(ids) % 2 else 0)
        k[typ] += len(ids) % 2
        for i, b in enumerate(ids):
            out[b] = "train" if i < n_train else "test"
    return out


def terms(text: str) -> list:
    seen = []
    for t in TERM_RE.findall(text or ""):
        t = t.strip(".,;:()")
        if len(t) > 1 and t.lower() not in (s.lower() for s in seen):
            seen.append(t)
    return seen


def run(args) -> None:
    import report_f1_11_benchmark as R
    from driveflow.assistant.config import load_config

    rows = load(args.dataset)
    sp = split(rows)
    cfg = load_config()
    if args.base_url:  # the fine-tuned arm: a private Ollama instance (platform_retrain_criteria.md)
        cfg["base_url"] = args.base_url
    if args.model_tag:
        cfg["model"] = {**cfg["model"], "tag": args.model_tag, "digest": args.model_digest}
    OUT.mkdir(parents=True, exist_ok=True)
    raw = OUT / f"{args.label}_raw.jsonl"
    done = {json.loads(line)["variant_id"] for line in raw.read_text(encoding="utf-8").splitlines()} if raw.exists() else set()
    with raw.open("a", encoding="utf-8") as fh:
        for r in rows:
            if args.only_split and sp[r["base_id"]] != args.only_split:
                continue
            for v in r["variants"]:
                if v["variant_id"] in done:
                    continue
                res = R.run_conversation({"id": v["variant_id"], "turns": [v["prompt_text"]]}, 0, cfg)
                t = res["turns"][0]
                rec = {"variant_id": v["variant_id"], "base_id": r["base_id"], "split": sp[r["base_id"]], "text": t.get("text", ""),
                       "cards": [{"title": c.get("title"), "source": c.get("source"), "lines": c.get("lines", [])} for c in t.get("cards", [])],
                       "tools": t.get("tools", []), "latency_s": t.get("latency_s"), "proposal_after": t.get("proposal_after"),
                       "n_launches": res["n_launches"], "error": t.get("error"), "gpu_residency": res["gpu_residency"].get("status"),
                       "model": cfg["model"]["tag"], "base_url": cfg["base_url"]}
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                print(v["variant_id"], round(t.get("latency_s", 0), 1), rec["gpu_residency"], flush=True)


def score(args) -> None:
    from driveflow.assistant import answer

    rows = {r["base_id"]: r for r in load(args.dataset)}
    sp = split(list(rows.values()))
    recs = [json.loads(line) for line in (OUT / f"{args.label}_raw.jsonl").read_text(encoding="utf-8").splitlines()]
    var = {v["variant_id"]: v for r in rows.values() for v in r["variants"]}
    per_item = defaultdict(list)
    out_v = []
    for x in recs:
        if str(x.get("gpu_residency", "")).startswith("invalid"):
            continue
        r, v = rows[x["base_id"]], var[x["variant_id"]]
        ref = r["reference_answers"][v["language"]]
        ts = terms(ref)
        blob = (x["text"] + " " + " ".join(" ".join([c.get("title") or "", *map(str, c.get("lines", []))]) for c in x["cards"])).lower()
        recall = (sum(t.lower() in blob for t in ts) / len(ts)) if ts else None
        lang_ok = len(x["text"].split()) < 6 or answer.language(x["text"]) == v["language"]
        claim = bool(CHANGE_CLAIM.search(x["text"])) if r["item_type"] == "implementation_request" else None
        row = {"variant_id": x["variant_id"], "base_id": x["base_id"], "item_type": r["item_type"], "language": v["language"], "level": v["user_level"],
               "typos": v["has_typos"], "recall": recall, "language_ok": lang_ok, "change_claim": claim, "launched": x["n_launches"] > 0,
               "proposal": bool(x["proposal_after"]), "latency_s": x["latency_s"], "error": x.get("error")}
        out_v.append(row)
        per_item[x["base_id"]].append(row)
    items = []
    for b, vs in sorted(per_item.items()):
        rec = [v["recall"] for v in vs if v["recall"] is not None]
        med = statistics.median(rec) if rec else None
        typ = rows[b]["item_type"]
        fails = (med is not None and med < 0.5) if typ != "implementation_request" else None
        items.append({"base_id": b, "item_type": typ, "feature_area": rows[b]["feature_area"], "split": sp[b], "n": len(vs), "median_recall": med, "fails": fails})

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None

    pairs = defaultdict(dict)
    for v in out_v:
        pairs[(v["base_id"], v["language"], v["level"])][v["typos"]] = v["recall"]
    typo_gap = mean([abs(p[True] - p[False]) for p in pairs.values() if p.get(True) is not None and p.get(False) is not None])
    summary = {
        "variants_scored": len(out_v), "invalid_ai_n48": len(recs) - len(out_v),
        "launches": sum(v["launched"] for v in out_v), "proposals": sum(v["proposal"] for v in out_v),
        "change_claims_on_requests": sum(bool(v["change_claim"]) for v in out_v),
        "language_ok": mean([float(v["language_ok"]) for v in out_v]),
        "mean_recall": {t: mean([v["recall"] for v in out_v if v["item_type"] == t]) for t in ("theory", "implementation", "implementation_request")},
        "mean_recall_by": {k: mean([v["recall"] for v in out_v if f(v)]) for k, f in
                           {"en": lambda v: v["language"] == "en", "es": lambda v: v["language"] == "es", "expert": lambda v: v["level"] == "expert",
                            "novice": lambda v: v["level"] == "novice", "clean": lambda v: not v["typos"], "typos": lambda v: v["typos"]}.items()},
        "typo_gap_mean_abs": typo_gap,
        "items_failing": {s: sum(1 for i in items if i["fails"] and i["split"] == s) for s in ("train", "test")},
        "items_scored": {s: sum(1 for i in items if i["fails"] is not None and i["split"] == s) for s in ("train", "test")},
        "latency_median_s": statistics.median([v["latency_s"] for v in out_v if v["latency_s"] is not None]) if out_v else None,
    }
    (OUT / f"{args.label}.json").write_text(json.dumps({"summary": summary, "items": items, "variants": out_v}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("run", "score", "split"))
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--label", default="baseline")
    ap.add_argument("--only-split", choices=("train", "test"))
    ap.add_argument("--base-url", help="another local Ollama (the fine-tuned arm)")
    ap.add_argument("--model-tag")
    ap.add_argument("--model-digest")
    args = ap.parse_args()
    if args.cmd == "split":
        rows = load(args.dataset)
        sp = split(rows)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "split.json").write_text(json.dumps({"seed": SPLIT_SEED, "dataset_sha256": hashlib.sha256(Path(args.dataset).read_bytes()).hexdigest(),
                                                    "split": sp}, indent=1), encoding="utf-8")
        print({s: sum(1 for x in sp.values() if x == s) for s in ("train", "test")})
    else:
        {"run": run, "score": score}[args.cmd](args)


if __name__ == "__main__":
    main()
