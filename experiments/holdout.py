"""Reserved evaluation cases and the near-duplicate filter for the third platform retraining (Luciano 2026-12-08).

    python experiments/holdout.py build     --dataset <eval_dataset_platform.jsonl>   # writes eval_holdout_ids.txt
    python experiments/holdout.py calibrate --dataset <eval_dataset_platform.jsonl>   # the threshold's evidence (JSON)

eval_holdout_ids.txt (docs/audit/assistant/f1_17_retrain_v3/) has one line per reserved text, tab-separated:
bank, case id, text. Its banks:

- platform_test: the 100 test-half items of evaluation/platform (split.json, seed 20261207): each item's base prompt and
  its 8 variants;
- f1_11, f1_12, f1_13: every user text of every conversation (turns and fallbacks);
- robustness_v1 ... robustness_v6: every turn of f1_14_robustness{,_v2,...,_v6}_requests.json;
- model_selection: model_selection_2026-12-08 has no request bank of its own (it reuses robustness_v5, f1_13 and
  platform_test); a bank added there later is read from model_selection_2026-12-08/requests.json when it exists.

Near-duplicates: a training example is dropped when any of its user texts is near a reserved text. Method:
1. normalise: Unicode NFKD without accents, lower case, every run of non-alphanumerics -> one space;
2. similarity: Jaccard index of the sets of character 5-grams of the two normalised texts (word boundaries kept as
   spaces), and also equal normalised texts;
3. near-duplicate when the similarity is >= THRESHOLD.
THRESHOLD is set by `calibrate` on the platform dataset alone (no training text is read): the clean and typo variants
of one item are near-duplicates; the best match of each variant among the other items is a different case.
Limit: a full rewrite of a case (the platform's expert / novice variants, or a translation) shares few 5-grams and is
not caught. The platform test items are therefore excluded by item as well (only TRAIN items are used), and the
sampling requests of v3 are written new.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import statistics
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/audit/assistant"
OUT = AUDIT / "f1_17_retrain_v3"
HOLDOUT = OUT / "eval_holdout_ids.txt"
#: chosen by `calibrate` (f1_17_retrain_v3/near_duplicate_calibration.json) before any training text was written
THRESHOLD = 0.55
ROBUSTNESS = {"robustness_v1": "f1_14_robustness_requests.json", **{f"robustness_v{i}": f"f1_14_robustness_v{i}_requests.json" for i in range(2, 8)}}


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^0-9a-z]+", " ", t).strip()


def grams(text: str, n: int = 5) -> frozenset:
    t = f" {normalise(text)} "
    return frozenset(t[i:i + n] for i in range(max(1, len(t) - n + 1)))


def similarity(a: str, b: str) -> float:
    if normalise(a) == normalise(b):
        return 1.0
    ga, gb = grams(a), grams(b)
    return len(ga & gb) / len(ga | gb) if ga and gb else 0.0


def _platform(dataset: str) -> list:
    return [json.loads(x) for x in Path(dataset).read_text(encoding="utf-8").splitlines() if x.strip()]


def reserved(dataset: str) -> list:
    """(bank, id, text) of every reserved case."""
    out = []
    split = json.loads((AUDIT / "f1_15_platform_eval/split.json").read_text())["split"]
    for r in _platform(dataset):
        if split.get(r["base_id"]) == "test":
            out.append(("platform_test", r["base_id"], r["base_prompt"]))
            out += [("platform_test", v["variant_id"], v["prompt_text"]) for v in r["variants"]]
    for bench in ("f1_11", "f1_12", "f1_13"):
        for c in json.loads((AUDIT / f"{bench}_requests.json").read_text())["conversations"]:
            out += [(bench, c["id"], t) for t in [*c.get("turns", []), *c.get("fallback", [])] if isinstance(t, str)]
    for bank, name in ROBUSTNESS.items():
        for c in json.loads((AUDIT / name).read_text())["conversations"]:
            out += [(bank, c["id"], t) for t in c.get("turns", []) if isinstance(t, str)]
    r4 = AUDIT / "r4_explain_first_requests.json"  # round 2026-12-10, R4
    if r4.exists():
        out += [("r4_explain_first", q["id"], q["text"]) for q in json.loads(r4.read_text())["requests"]]
    ms = AUDIT / "model_selection_2026-12-08/requests.json"
    if ms.exists():
        for c in json.loads(ms.read_text())["conversations"]:
            out += [("model_selection", c["id"], t) for t in c.get("turns", []) if isinstance(t, str)]
    return out


def load_holdout(path: Path = HOLDOUT) -> list:
    return [tuple(line.split("\t", 2)) for line in path.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]


class NearDuplicateFilter:
    def __init__(self, holdout: list, threshold: float = THRESHOLD):
        self.items = [(b, i, t, grams(t), normalise(t)) for b, i, t in holdout]
        self.threshold = threshold

    def nearest(self, text: str) -> tuple[float, tuple | None]:
        g, n = grams(text), normalise(text)
        best, who = 0.0, None
        for b, i, t, gt, nt in self.items:
            s = 1.0 if n == nt else (len(g & gt) / len(g | gt) if g and gt else 0.0)
            if s > best:
                best, who = s, (b, i, t)
        return best, who

    def is_near(self, text: str) -> tuple[bool, float, tuple | None]:
        s, who = self.nearest(text)
        return s >= self.threshold, s, who


def calibrate(dataset: str) -> dict:
    """Near-duplicates: the clean and the typo variant of the same item, language and register (Q006-en-expert-clean /
    -typos). Different cases: each variant's best match among the OTHER items of its language. The expert and novice
    variants of one item are full rewrites (median similarity about 0.05): no surface measure finds them, so they are
    reported, not used; the platform's test items are excluded by item instead (only TRAIN items are used)."""
    rows = _platform(dataset)
    typo, register, diff = [], [], []
    for r in rows:
        vs = {v["variant_id"].split("-", 1)[1]: v["prompt_text"] for v in r["variants"]}
        for lang in ("en", "es"):
            for lvl in ("expert", "novice"):
                a, b = vs.get(f"{lang}-{lvl}-clean"), vs.get(f"{lang}-{lvl}-typos")
                if a and b:
                    typo.append(similarity(a, b))
            a, b = vs.get(f"{lang}-expert-clean"), vs.get(f"{lang}-novice-clean")
            if a and b:
                register.append(similarity(a, b))
    by_lang = {}
    for r in rows:
        for v in r["variants"]:
            by_lang.setdefault(v["language"], []).append((r["base_id"], v["prompt_text"]))
    for vs in by_lang.values():
        for bid, t in vs:
            diff.append(max(similarity(t, u) for b2, u in vs if b2 != bid))

    def q(xs, p):
        xs = sorted(xs)
        return round(xs[min(len(xs) - 1, int(p * len(xs)))], 4)

    caught = sum(x >= THRESHOLD for x in typo) / len(typo)
    false_pos = sum(x >= THRESHOLD for x in diff) / len(diff)
    return {"typo_pairs": len(typo), "different_case_best_matches": len(diff), "register_pairs": len(register),
            "typo_pair": {"min": q(typo, 0), "p01": q(typo, .01), "p05": q(typo, .05), "median": q(typo, .5)},
            "different_case_best": {"median": q(diff, .5), "p95": q(diff, .95), "p99": q(diff, .99), "max": q(diff, 1)},
            "register_pair_not_used": {"median": q(register, .5), "p95": q(register, .95)},
            "threshold": THRESHOLD, "typo_pairs_caught": round(caught, 4), "different_cases_flagged": round(false_pos, 4),
            "rule": "THRESHOLD is the smallest multiple of 0.05 above the different-case maximum, so that no two different "
                    "platform items are near-duplicates; it must still catch at least 95 % of the typo pairs"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("build", "calibrate"))
    ap.add_argument("--dataset", required=True)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.cmd == "calibrate":
        res = calibrate(a.dataset)
        (OUT / "near_duplicate_calibration.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        print(json.dumps(res, indent=1))
        return
    rows = reserved(a.dataset)
    lines = ["# Reserved evaluation cases for the third retraining (experiments/holdout.py build). bank<TAB>id<TAB>text",
             f"# {len(rows)} texts; banks: " + ", ".join(sorted({b for b, _, _ in rows}))]
    lines += [f"{b}\t{i}\t{' '.join(t.split())}" for b, i, t in rows]
    HOLDOUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    from collections import Counter

    print(Counter(b for b, _, _ in rows))


if __name__ == "__main__":
    sys.exit(main())
