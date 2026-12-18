"""Build the coverage matrix of the hotfix v0.4.1 (H5), BEFORE any measurement.

    PYTHONPATH=src:. python tests/assistant/coverage/build_matrix.py <eval_dataset_platform.jsonl> <v3 sampling_requests.json>

Writes, next to this file:
- matrix.json: every question (id, feature, type, lang, text, expected);
- sample_ids.json: the stratified sample of 60 (seed SEED), chosen here, before any result;
- nearest.json: each question's nearest reserved text (experiments/holdout.py, 5-gram Jaccard);
and appends the sample to docs/audit/assistant/f1_17_retrain_v3/eval_holdout_ids.txt (bank coverage_v041).

A question that is a near-duplicate (>= holdout.THRESHOLD) of a reserved text, a platform item or a v3 sampling request
is dropped from the matrix (listed in matrix.json, "excluded_near_reserved"). Questions of the matrix that are near-duplicates of a sample question are listed in
sample_ids.json ("near_sample") and are not used to iterate either (H6).
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / "experiments"), str(ROOT / "src")]

from features import F, MISSING  # noqa: E402

SEED = 20261218
N_SAMPLE = 60
TYPES = ("what", "how", "example", "where", "needs", "can", "compare", "typo", "vague")
#: two phrasings per type and language; the one used is picked with random.Random(SEED + i)
T = {
    "what": {"es": ["¿Qué es {name}?", "Oye, ¿para qué sirve {name}?"], "en": ["What is {name}?", "What's {name} for?"]},
    "how": {"es": ["¿Cómo se usa {name}?", "No sé cómo usar {name}, ¿me explicas?"], "en": ["How do I use {name}?", "I don't know how to use {name}, can you walk me through it?"]},
    "example": {"es": ["Dame un ejemplo de uso de {name}.", "¿Me muestras un ejemplo concreto con {name}?"], "en": ["Give me an example of using {name}.", "Can you show me a concrete example with {name}?"]},
    "where": {"es": ["¿Dónde encuentro {name} en SPADE?", "¿En qué parte de la interfaz está {name}?"], "en": ["Where do I find {name} in SPADE?", "Where in the interface is {name}?"]},
    "needs": {"es": ["¿Qué necesito para usar {name}?", "¿Qué requisitos tiene {name}?"], "en": ["What do I need to use {name}?", "What are the requirements for {name}?"]},
    "can": {"es": ["¿Puedo {can}?", "¿Es posible {can} en SPADE?"], "en": ["Can I {can}?", "Is it possible to {can} in SPADE?"]},
    "compare": {"es": ["¿Qué diferencia hay entre {name} y {other}?", "¿Cuándo uso {name} y cuándo {other}?"], "en": ["What's the difference between {name} and {other}?", "When should I use {name} instead of {other}?"]},
    "typo": {"es": ["como uso {typo}", "no se como usar {typo} me ayudas"], "en": ["how do i use {typo}", "dont know how to use {typo} help"]},
    "vague": {"es": ["Busco {vague}, ¿existe en SPADE?", "¿Dónde está {vague}?"], "en": ["I'm looking for {vague}, does SPADE have it?", "Where is {vague}?"]},
}


def questions() -> list:
    out = []
    i = 0
    for fid, f in F.items():
        for t in TYPES:
            for li, lang in enumerate(("es", "en")):
                tpl = random.Random(SEED + i).choice(T[t][lang])
                i += 1
                other = F[f["vs"]]
                text = tpl.format(name=f["name"][li], typo=f["typo"][li], vague=f["vague"][li], can=f["can"][li], other=other["name"][li])
                text = text[0].upper() + text[1:] if t != "typo" else text
                accept = list(dict.fromkeys(f["accept"] + (other["accept"] if t == "compare" else [])))
                out.append({"id": f"cm-{len(out) + 1:04d}", "feature": fid, "type": t, "lang": lang, "text": text,
                            "expected": {"route": "feature", "accept": accept, "clarify_ok": t in ("vague", "typo", "compare")}})
    for lang, text in MISSING:
        out.append({"id": f"cm-{len(out) + 1:04d}", "feature": "none", "type": "missing", "lang": lang, "text": text,
                    "expected": {"route": "none", "accept": [], "clarify_ok": False}})
    return out


def check_map() -> None:
    data = json.loads((ROOT / "docs/assistant/SPADE_MAP.json").read_text(encoding="utf-8"))
    missing = [e["id"] for e in data["entries"] if e["kind"] in ("page", "plant", "controller", "job") and e["id"] not in F]
    if missing:
        raise SystemExit(f"map entries without a feature in the matrix: {missing}")


def sample(qs: list) -> list:
    """One question per feature (61 strata: 60 features + 'none'), then the rest at random, all with SEED; 60 in all."""
    rnd = random.Random(SEED)
    by = {}
    for q in qs:
        by.setdefault(q["feature"], []).append(q)
    feats = sorted(by)
    picked = [rnd.choice(by[k])["id"] for k in feats]
    rnd.shuffle(picked)
    return sorted(picked[:N_SAMPLE]) if len(picked) >= N_SAMPLE else sorted(
        picked + rnd.sample([q["id"] for q in qs if q["id"] not in picked], N_SAMPLE - len(picked)))


def main() -> None:
    from holdout import HOLDOUT, THRESHOLD, NearDuplicateFilter, load_holdout, similarity

    check_map()
    qs = questions()
    platform, v3_req = sys.argv[1:3]
    others = list(load_holdout(HOLDOUT))
    others = [o for o in others if o[0] != "coverage_v041"]
    for line in Path(platform).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            others += [("platform", r["base_id"], r["base_prompt"])] + [("platform", v["variant_id"], v["prompt_text"]) for v in r["variants"]]
    others += [("v3_sampling", r["id"], t) for r in json.loads(Path(v3_req).read_text(encoding="utf-8"))["requests"] for t in r["turns"]]
    flt = NearDuplicateFilter(others)
    record = []
    for q in qs:
        is_near, s, who = flt.is_near(q["text"])
        record.append({"id": q["id"], "similarity": round(s, 4), "nearest": list(who) if who else None, "near": bool(is_near)})
    excluded = [q for q, r in zip(qs, record) if r.get("near")]
    qs = [q for q, r in zip(qs, record) if not r.get("near")]
    ids = sample(qs)
    by_id = {q["id"]: q for q in qs}
    near_sample = sorted({q["id"] for q in qs if q["id"] not in ids
                          for s in ids if similarity(q["text"], by_id[s]["text"]) >= THRESHOLD})
    head = ("Coverage matrix of the hotfix v0.4.1 (H5), written 2026-12-18 BEFORE any measurement, with its criteria "
            "(README.md). Generated by tests/assistant/coverage/build_matrix.py from features.py.")
    (HERE / "matrix.json").write_text(json.dumps({"note": head, "seed": SEED, "n": len(qs),
                                                  "excluded_near_reserved": [{"id": q["id"], "text": q["text"]} for q in excluded], "questions": qs}, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8")
    (HERE / "sample_ids.json").write_text(json.dumps({"note": "Stratified sample (one per feature, then at random), seed " + str(SEED)
                                                      + "; reserved: not used to iterate (H6). near_sample: matrix questions near a sample question, not used to iterate either.",
                                                      "sample": ids, "near_sample": near_sample}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (HERE / "nearest.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = HOLDOUT.read_text(encoding="utf-8").splitlines()
    have = {tuple(x.split("\t", 2)[:2]) for x in lines if x and not x.startswith("#")}
    add = [f"coverage_v041\t{i}\t{by_id[i]['text']}" for i in ids if ("coverage_v041", i) not in have]
    body = [x for x in lines if x and not x.startswith("#")] + add
    banks = sorted({x.split("\t", 1)[0] for x in body})
    com = [x for x in lines if x.startswith("#")]
    hdr = com[:1] + [f"# {len(body)} texts; banks: {', '.join(banks)}"] + [x for x in com[1:] if not re.match(r"# \d+ texts;", x)]
    hdr.append("# Hotfix v0.4.1 H5 (added 2026-12-18): the 60-question sample of the coverage matrix (bank coverage_v041, "
               "tests/assistant/coverage/sample_ids.json)") if not any("bank coverage_v041" in x for x in hdr) else None
    HOLDOUT.write_text("\n".join(hdr + body) + "\n", encoding="utf-8")
    print(f"{len(qs)} questions, {len(F)} features; sample {len(ids)}; near_sample {len(near_sample)}; "
          f"excluded near reserved {len(excluded)}; max similarity kept {max(r['similarity'] for r in record if not r['near']):.2f}; holdout {len(body)}")


if __name__ == "__main__":
    main()
