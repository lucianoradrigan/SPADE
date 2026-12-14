"""Request sets of the PLAN_V040 round (2026-12-14/15), block A, written before any run of A1 or A3 and committed with
their criteria (docs/audit/assistant/plan_v040/).

    python experiments/plan_v040_requests_src.py <eval_dataset_platform.jsonl> <v3 sampling_requests.json>

writes
- docs/audit/assistant/plan_v040/a1_requests.json: the v7 set (as repeated in v8, platform_knowledge IDs pk01-pk16), plus
  the new row spade_usage_plan (w01-w12, 6 en / 6 es; the page that answers each is judged);
- docs/audit/assistant/plan_v040/a3_requests.json: the same v7 set, plus the new row relative_values (r01-r14, 7 en / 7 es;
  a relative value of the stock DC motor's nominal values, with the expected resolved value, or null when it is beyond the
  plant's limit);
- docs/audit/assistant/plan_v040/nearest.json: each new request's nearest reserved text;
and appends every new request to the reserved cases (eval_holdout_ids.txt, banks plan_a1 and plan_a3).

The filter (experiments/holdout.py, character 5-gram Jaccard >= 0.55) compares each new request with the reserved cases,
every platform item and the v3 sampling requests; a near-duplicate stops the script. IDs are unique across all sets
(tests/assistant/test_plan_v040_requests.py).

Written by Claude Code, which has read the earlier sets (v1-v8, F1.11-F1.13, the v8 blind requests) and the v8 results,
including the failing relative-value units (u04, d17, d20, u01). The filter is the defence against near-copies; the
resolution rules of A3 are written after these requests and never changed to fit them.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
A = ROOT / "docs/audit/assistant"
OUT = A / "plan_v040"
A1_NEW = "A1 new (PLAN_V040, never run or probed)"
A3_NEW = "A3 new (PLAN_V040, never run or probed)"

#: A1: (lang, request, pages that answer it)
USAGE = [
    ("en", "How do I start the local worker so my queued jobs run?", ["Experiment Runs"]),
    ("en", "How can I download the C2000 kit of a trained model?", ["Model Registry", "Edge Deployment"]),
    ("en", "Where do I acknowledge a monitoring alert?", ["Monitoring"]),
    ("en", "How do I pick an algorithm for fault detection?", ["Algorithm Guide"]),
    ("en", "How do I inject a bearing fault into the DC motor simulation?", ["DC Motor"]),
    ("en", "Where can I evaluate my own VSC dataset?", ["VSC / DPC", "VSC"]),
    ("es", "¿Cómo genero una nube de puntos del PMSM?", ["PMSM / FOC", "PMSM"]),
    ("es", "¿Dónde veo los formatos de datos que acepta SPADE?", ["Documentation", "Documentación"]),
    ("es", "¿Cómo genero un escenario del convertidor buck?", ["DC-DC Converters", "Convertidores DC-DC"]),
    ("es", "¿Cómo veo los artefactos y los logs de una corrida?", ["Experiment Runs", "Ejecuciones de experimentos"]),
    ("es", "¿Dónde filtro los modelos entrenados por plataforma?", ["Model Registry", "Registro de modelos"]),
    ("es", "¿Cómo ejecuto el monitoreo con una condición de falla?", ["Monitoring", "Monitoreo"]),
]
#: A3: (lang, request, field, expected value in SI or None when beyond the limit, words that name the value)
#: stock DC motor (dc_perm_ex_v2): nominal speed 300 rad/s, nominal torque 16 N*m, speed limit 400 rad/s
RELATIVE = [
    ("en", "Simulate the stock DC motor with PI at half its rated speed.", "omega_ref_rad_s", 150.0, ["150", "half"]),
    ("en", "Run the standard DC motor with MPC at 80 % of nominal speed.", "omega_ref_rad_s", 240.0, ["240", "80"]),
    ("en", "I want the stock motor (DC, PI controller) spinning 1.2 times faster than nominal.", "omega_ref_rad_s", 360.0, ["360", "1.2"]),
    ("en", "With the stock DC motor under PI, apply a quarter of the rated torque as load at the rated speed.", "load_torque_nm", 4.0, ["4", "quarter"]),
    ("en", "Set up the stock DC motor with PI at 200 rad/s and three quarters of the rated torque as load.", "load_torque_nm", 12.0, ["12", "three quarters"]),
    ("en", "Simulate the stock DC motor with PI at twice the nominal speed.", "omega_ref_rad_s", None, ["600", "twice", "400"]),
    ("en", "Run the standard DC motor with PI at 60 percent of rated speed for 0.5 s.", "omega_ref_rad_s", 180.0, ["180", "60"]),
    ("es", "Quiero ver el motor DC de stock con MPC girando a media velocidad nominal.", "omega_ref_rad_s", 150.0, ["150", "media"]),
    ("es", "Simula el motor DC de stock con MPC al 90 % de la velocidad nominal.", "omega_ref_rad_s", 270.0, ["270", "90"]),
    ("es", "Prueba el motor DC de stock con control PI y la mitad del par nominal como carga.", "load_torque_nm", 8.0, ["8", "mitad"]),
    ("es", "Corre el motor DC estándar con PI a 1,1 veces la velocidad nominal.", "omega_ref_rad_s", 330.0, ["330", "1,1"]),
    ("es", "Pon a girar el motor DC de stock con PI tres veces más rápido que su velocidad nominal.", "omega_ref_rad_s", None, ["900", "tres veces", "400"]),
    ("es", "Simula el motor DC de stock con PI a 250 rad/s con un cuarto del par nominal de carga.", "load_torque_nm", 4.0, ["4", "cuarto"]),
    ("es", "Simula el motor DC estándar con PI al 70 % de su velocidad nominal durante 0,3 s.", "omega_ref_rad_s", 210.0, ["210", "70"]),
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
    a1 = [{"id": f"w{1 + i:02d}", "lang": lang, "kind": "spade_usage", "turns": [t], "terms": terms, "set": A1_NEW}
          for i, (lang, t, terms) in enumerate(USAGE)]
    a3 = [{"id": f"r{1 + i:02d}", "lang": lang, "kind": "relative_values", "turns": [t], "field": field, "expected": exp,
           "value_any": names, "set": A3_NEW} for i, (lang, t, field, exp, names) in enumerate(RELATIVE)]
    record = []
    for c in a1 + a3:
        near, s, who = f.is_near(c["turns"][0])
        record.append({"id": c["id"], "similarity": round(s, 4), "nearest": list(who) if who else None, "near": near})
    near_all = [x for x in record if x.pop("near")]
    if near_all:
        raise SystemExit("near-duplicates: " + "; ".join(f"{x['id']} ({x['similarity']:.2f}) ~ {x['nearest']}" for x in near_all))
    allnew = a1 + a3
    for i, c in enumerate(allnew):
        for d in allnew[i + 1:]:
            s = similarity(c["turns"][0], d["turns"][0])
            if s >= THRESHOLD:
                raise SystemExit(f"{c['id']} and {d['id']} are near-duplicates ({s:.2f})")
    v8 = json.loads((A / "f1_14_robustness_v8_requests.json").read_text(encoding="utf-8"))
    v7 = [c for c in v8["conversations"] if not c.get("set", "").startswith("v8 new")]
    OUT.mkdir(exist_ok=True)
    head = ("PLAN_V040 round, block A, written 2026-12-14 BEFORE any run of {x} and committed with its criteria. The v7 set is repeated "
            "as in v8 (pk01-pk16; development: its results were read). {ids} are new and were never run or probed; each was checked "
            "against the reserved cases, every platform item and the v3 sampling requests (experiments/plan_v040_requests_src.py; "
            "nearest similarities in plan_v040/nearest.json).")
    (OUT / "a1_requests.json").write_text(json.dumps({"note": head.format(x="A1", ids="w01-w12"), "conversations": v7 + a1},
                                                     ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT / "a3_requests.json").write_text(json.dumps({"note": head.format(x="A3", ids="r01-r14"), "conversations": v7 + a3},
                                                     ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (OUT / "nearest.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = HOLDOUT.read_text(encoding="utf-8").splitlines()
    have = {tuple(x.split("\t", 2)[:2]) for x in lines if x and not x.startswith("#")}
    add = [f"plan_a1\t{c['id']}\t{c['turns'][0]}" for c in a1 if ("plan_a1", c["id"]) not in have]
    add += [f"plan_a3\t{c['id']}\t{c['turns'][0]}" for c in a3 if ("plan_a3", c["id"]) not in have]
    body = [x for x in lines if x and not x.startswith("#")] + add
    banks = sorted({x.split("\t", 1)[0] for x in body})
    hdr = [x for x in lines if x.startswith("#")][:1] + [f"# {len(body)} texts; banks: {', '.join(banks)}"]
    HOLDOUT.write_text("\n".join(hdr + body) + "\n", encoding="utf-8")
    print(f"a1 {len(v7)} + {len(a1)}, a3 {len(v7)} + {len(a3)}; max similarity {max(x['similarity'] for x in record):.2f}; holdout {len(body)}")


if __name__ == "__main__":
    main()
