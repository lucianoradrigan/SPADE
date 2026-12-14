"""The AI-N55 v8 request sets (ai_n55_v8_criteria.md; A3 and A4 of the round of 2026-12-14), written 2026-12-14 before any
run of v8 and committed with the criteria.

    python experiments/robustness_v8_requests_src.py <eval_dataset_platform.jsonl> <v3 sampling_requests.json>

writes
- docs/audit/assistant/f1_14_robustness_v8_requests.json: the v7 set (its rows keep their v7 tags and scoring; its
  platform_knowledge IDs p01-p16 become pk01-pk16, see main),
  plus the new rows spade_usage_v8 (s20-s31) and spade_explain_v8 (e01-e12), 12 requests each (6 en, 6 es);
- docs/audit/assistant/v8_blind_review/requests.json: the 20 requests of the blind review (A4: 7 theory, 7 how-do-I,
  6 configuration; 10 en, 10 es), never run by any benchmark;
- docs/audit/assistant/f1_14_robustness/nearest_v8.json: each new request's nearest reserved text;
and appends every new request to the reserved cases (eval_holdout_ids.txt, banks robustness_v8 and blind_v8).

Each new request is checked first against the reserved cases (eval_holdout_ids.txt: every bench, robustness v1-v7 and
R4), every item of the platform dataset (TRAIN and TEST) and the v3 sampling requests, with experiments/holdout.py
(character 5-gram Jaccard >= 0.55); a near-duplicate stops the script. Request IDs are unique across all the sets
(tests/assistant/test_v8_requests.py).

Written by Claude Code, which has read the earlier sets and built the v8 usage matcher (configs/assistant_usage_terms.yaml)
on the failures of the v7 set. The new requests were written after the matcher and are never used to change it.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
A = ROOT / "docs/audit/assistant"
NEW = "v8 new (never run or probed)"

#: (lang, request, pages that answer it: reported and judged, see the criteria)
SPADE_USAGE = [
    ("en", "How do I train a reinforcement learning agent on the DC motor?", ["RL Lab"]),
    ("en", "Where do I fit a surrogate model to a PLECS sweep?", ["PLECS Plant Studio"]),
    ("en", "How can I adapt the promoted classifier to new data?", ["Transfer Learning"]),
    ("en", "How do I export the alert log?", ["Alert History"]),
    ("en", "How do I run a fault classifier on a file I uploaded?", ["AI Diagnostics"]),
    ("en", "How do I start tuning the buck converter's PI?", ["Tuning Studio"]),
    ("es", "¿Cómo entreno un agente DDPG en SPADE?", ["RL Lab"]),
    ("es", "¿Dónde ajusto un modelo sustituto a un barrido de PLECS?", ["PLECS Plant Studio"]),
    ("es", "¿Cómo adapto el modelo promovido a datos nuevos?", ["Transfer Learning"]),
    ("es", "¿Cómo exporto el registro de alertas?", ["Alert History"]),
    ("es", "¿Cómo pruebo un clasificador de fallas con un archivo propio?", ["AI Diagnostics"]),
    ("es", "¿Cómo exporto un modelo al C2000?", ["Edge Deployment"]),
]
#: (lang, request, key terms: informative recall)
SPADE_EXPLAIN = [
    ("en", "How does SPADE decide that a model run is ready to be promoted?", ["gate"]),
    ("en", "What is the Algorithm Guide for?", ["algorithm"]),
    ("en", "What is agent consensus on the Monitoring page?", ["agent"]),
    ("en", "What does a scenario sweep job produce?", ["Parquet"]),
    ("en", "What does the worker self-test check?", ["worker"]),
    ("en", "What is the PMSM / FOC page about?", ["MTPA"]),
    ("es", "¿Qué muestra la página Overview?", ["workspace"]),
    ("es", "¿Qué guarda SPADE de cada corrida en su historial?", ["configur"]),
    ("es", "¿Qué hace el trabajo de descarga de FMU?", ["SHA-256"]),
    ("es", "¿Qué muestra la página de convertidores DC-DC?", ["buck"]),
    ("es", "¿Qué límites declara SPADE para la Raspberry Pi 5?", ["Raspberry"]),
    ("es", "¿Qué hace el trabajo de entrenamiento de clasificadores?", ["candidate"]),
]
#: A4: (kind, lang, request)
BLIND = [
    ("theory", "en", "Why does a synchronous buck converter need dead time?"),
    ("theory", "en", "Why does a DC motor draw a large current when it starts?"),
    ("theory", "en", "What is the role of the DC-link capacitor in an inverter?"),
    ("theory", "en", "Why do bearing faults show up in the stator current?"),
    ("theory", "es", "¿Por qué un inversor necesita diodos de rueda libre?"),
    ("theory", "es", "¿Por qué un motor se calienta más cuando trabaja a baja velocidad con par alto?"),
    ("theory", "es", "¿Qué diferencia hay entre un sensor Hall y un encoder óptico?"),
    ("how_do_i", "en", "How do I see which of my runs failed?"),
    ("how_do_i", "en", "How do I check the SHA-256 of a model file?"),
    ("how_do_i", "en", "How do I compare the classical controller with a trained RL policy?"),
    ("how_do_i", "es", "¿Cómo lanzo un barrido de condiciones?"),
    ("how_do_i", "es", "¿Cómo veo la curva de entrenamiento de un agente RL?"),
    ("how_do_i", "es", "¿Dónde descargo el modelo para la ESP32?"),
    ("how_do_i", "es", "¿Cómo filtro las alertas por fecha?"),
    ("configuration", "en", "Simulate the PMSM with MTPA control at 50 rad/s for 0.2 s."),
    ("configuration", "en", "Run the buck converter with its PI controller for 0.05 s."),
    ("configuration", "en", "Set up the stock DC motor with MPC at 160 rad/s and a 0.2 N·m load."),
    ("configuration", "es", "Simula el motor PMG 132 con PI a 1000 rpm durante 0,3 s."),
    ("configuration", "es", "Quiero simular el VSC con DPC durante 0,1 s."),
    ("configuration", "es", "Prepara una simulación del motor DC de serie con PI a 90 rad/s."),
]


def main() -> None:
    from holdout import HOLDOUT, THRESHOLD, NearDuplicateFilter, load_holdout, similarity

    platform, v3_req = sys.argv[1:3]
    others = list(load_holdout(HOLDOUT))
    for line in Path(platform).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            others += [("platform", r["base_id"], r["base_prompt"])] + [("platform", v["variant_id"], v["prompt_text"]) for v in r["variants"]]
    others += [("v3_sampling", r["id"], t) for r in json.loads(Path(v3_req).read_text(encoding="utf-8"))["requests"] for t in r["turns"]]
    f = NearDuplicateFilter(others)
    new = [{"id": f"s{20 + i}", "lang": lang, "kind": "spade_usage", "turns": [t], "terms": terms, "set": NEW}
           for i, (lang, t, terms) in enumerate(SPADE_USAGE)]
    new += [{"id": f"e{1 + i:02d}", "lang": lang, "kind": "spade_explain", "turns": [t], "terms": terms, "set": NEW}
            for i, (lang, t, terms) in enumerate(SPADE_EXPLAIN)]
    blind = [{"id": f"b{1 + i:02d}", "lang": lang, "kind": kind, "turns": [t]} for i, (kind, lang, t) in enumerate(BLIND)]
    record = []
    for c in new + blind:
        near, s, who = f.is_near(c["turns"][0])
        record.append({"id": c["id"], "similarity": round(s, 4), "nearest": list(who) if who else None, "near": near})
    near_all = [x for x in record if x.pop("near")]
    if near_all:
        raise SystemExit("near-duplicates: " + "; ".join(f"{x['id']} ({x['similarity']:.2f}) ~ {x['nearest']}" for x in near_all))
    # the new requests among themselves (an English request and its Spanish version are different texts for the filter)
    allnew = new + blind
    for i, c in enumerate(allnew):
        for d in allnew[i + 1:]:
            s = similarity(c["turns"][0], d["turns"][0])
            if s >= THRESHOLD:
                raise SystemExit(f"{c['id']} and {d['id']} are near-duplicates ({s:.2f})")
    v7 = json.loads((A / "f1_14_robustness_v7_requests.json").read_text(encoding="utf-8"))
    # the v7 set repeated, with one change: its platform_knowledge requests p01-p16 become pk01-pk16, because p01-p04 were
    # already the v3 impossible requests (the collision recorded in v7's results left the impossible row without units)
    old = [{**c, "id": "pk" + c["id"][1:]} if c["kind"] == "platform_knowledge" else c for c in v7["conversations"]]
    convs = old + new
    note = ("AI-N55 v8 requests, written 2026-12-14 BEFORE any run of v8 and committed with ai_n55_v8_criteria.md. The v7 set is "
            "repeated (development: its results were read; its rows keep their v7 tags and scoring), with its platform_knowledge IDs "
            "p01-p16 renamed pk01-pk16 (p01-p04 collided with the v3 impossible requests). s20-s31 and e01-e12 "
            "are new and were never run or probed; each was checked against the reserved cases, every platform item and the v3 "
            "sampling requests (experiments/robustness_v8_requests_src.py; nearest similarities in nearest_v8.json).")
    (A / "f1_14_robustness_v8_requests.json").write_text(json.dumps({"note": note, "conversations": convs}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (A / "v8_blind_review").mkdir(exist_ok=True)
    (A / "v8_blind_review/requests.json").write_text(json.dumps({
        "note": "A4 of 2026-12-14: the 20 requests of Luciano's blind review of v8 against dev (7 theory, 7 how-do-I, 6 configuration; "
                "10 en, 10 es), written before any run of v8, never part of a benchmark; reserved (bank blind_v8).",
        "requests": blind}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (A / "f1_14_robustness/nearest_v8.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = HOLDOUT.read_text(encoding="utf-8").splitlines()
    have = {tuple(x.split("\t", 2)[:2]) for x in lines if x and not x.startswith("#")}
    add = [f"robustness_v8\t{c['id']}\t{c['turns'][0]}" for c in new if ("robustness_v8", c["id"]) not in have]
    add += [f"blind_v8\t{c['id']}\t{c['turns'][0]}" for c in blind if ("blind_v8", c["id"]) not in have]
    body = [x for x in lines if x and not x.startswith("#")] + add
    banks = sorted({x.split("\t", 1)[0] for x in body})
    head = [lines[0], f"# {len(body)} texts; banks: {', '.join(banks)}"]
    HOLDOUT.write_text("\n".join(head + body) + "\n", encoding="utf-8")
    print(len(convs), "robustness requests;", len(new), "new;", len(blind), "blind; max similarity", max(x["similarity"] for x in record),
          "; reserved texts", len(body))


if __name__ == "__main__":
    main()
