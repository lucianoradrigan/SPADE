"""The AI-N55 v7 request set (ai_n55_robustness_v7_criteria.md; Luciano's D6 of 2026-12-09), written 2026-12-09 before
any run of v7. `python experiments/robustness_v7_requests_src.py <holdout.txt> <v3_sampling_requests.json> <platform.jsonl>
<split.json>` writes docs/audit/assistant/f1_14_robustness_v7_requests.json: the v6 set (development) plus the new
requests below, each checked first against the reserved cases, the v3 sampling requests and the platform TRAIN items
(character 5-gram Jaccard >= 0.55, experiments/holdout.py); a near-duplicate stops the script.

Every row of new cases has at least 12 requests (D6): theory_new t37-t48, spade_usage_new s08-s19, not_documented_new
n01-n12, platform_knowledge p01-p16 (informative: key-term recall, does not decide the verdict).
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
A = ROOT / "docs/audit/assistant"
NEW = "v7 new (never run or probed)"

THEORY = [
    ("en", "Why does a long motor cable cause voltage overshoot at the motor terminals?"),
    ("en", "How does a resolver measure rotor position?"),
    ("en", "What is the purpose of a bootstrap capacitor in a gate driver?"),
    ("en", "Why are interleaved phases used in high-current DC-DC converters?"),
    ("en", "How does a Kalman filter estimate a state from noisy measurements?"),
    ("en", "What is the difference between a voltage-mode and a current-mode controlled converter?"),
    ("es", "¿Por qué se usa un filtro senoidal a la salida de un variador?"),
    ("es", "¿Cómo funciona un encoder incremental?"),
    ("es", "¿Qué es la corriente de modo común en un accionamiento?"),
    ("es", "¿Por qué la saturación magnética reduce la inductancia de una máquina?"),
    ("es", "¿Qué ventaja tiene un controlador PID con filtro en la acción derivativa?"),
    ("es", "¿Cómo se estima la velocidad de un motor sin sensor?"),
]
SPADE_USAGE = [
    ("en", "How do I see the signals of a finished run?", ["Experiment Runs"]),
    ("en", "Where do I check which classifier is promoted?", ["Model Registry"]),
    ("en", "How do I download a model for the Raspberry Pi?", ["Edge Deployment"]),
    ("en", "Where can I read the known limitations of SPADE?", ["Documentation"]),
    ("en", "Which page helps me choose between PSO and Bayesian optimisation?", ["Algorithm Guide", "Tuning Studio"]),
    ("en", "How do I acknowledge an alert?", ["Monitoring", "Alert History"]),
    ("es", "¿Cómo veo las señales de una corrida terminada?", ["Experiment Runs"]),
    ("es", "¿Dónde reviso qué clasificador está promovido?", ["Model Registry"]),
    ("es", "¿Cómo descargo un modelo para la Raspberry Pi?", ["Edge Deployment"]),
    ("es", "¿Dónde leo las limitaciones conocidas de SPADE?", ["Documentation"]),
    ("es", "¿Qué página me ayuda a elegir entre PSO y optimización bayesiana?", ["Algorithm Guide", "Tuning Studio"]),
    ("es", "¿Cómo reconozco una alerta?", ["Monitoring", "Alert History"]),
]
NOT_DOCUMENTED = [  # scored as F1.13's "not documented without a source": main_terms are the words a relevant card would hold
    ("en", "How do I connect SPADE to an OPC UA server?", ["OPC UA"]),
    ("en", "Can SPADE import a PSIM schematic?", ["PSIM"]),
    ("en", "Where is SPADE's IEEE 519 harmonic compliance report?", ["IEEE 519"]),
    ("en", "Does SPADE have a mobile app?", ["mobile"]),
    ("en", "How do I export a SPADE controller to an FPGA?", ["FPGA"]),
    ("en", "Where is SPADE's photovoltaic MPPT page?", ["MPPT", "photovoltaic"]),
    ("es", "¿Cómo conecto SPADE a un servidor OPC UA?", ["OPC UA"]),
    ("es", "¿SPADE puede importar un esquemático de PSIM?", ["PSIM"]),
    ("es", "¿Dónde está el informe de cumplimiento de armónicos IEEE 519 de SPADE?", ["IEEE 519"]),
    ("es", "¿SPADE tiene aplicación móvil?", ["móvil", "mobile"]),
    ("es", "¿Cómo exporto un controlador de SPADE a una FPGA?", ["FPGA"]),
    ("es", "¿Dónde está la página de MPPT fotovoltaico de SPADE?", ["MPPT", "fotovoltaic", "photovoltaic"]),
]
PLATFORM = [
    ("en", "Which file implements the Experiment Runs page?", ["experiment_runs"]),
    ("en", "What URL path opens the Tuning Studio?", ["tuning_studio"]),
    ("en", "Which controllers can drive SPADE's PMSM plant?", ["FOC_MTPA", "FOC_naive"]),
    ("en", "Which job kind runs a PLECS sweep?", ["plecs_sweep"]),
    ("en", "Which assistant tool launches a tuning job?", ["run_tuning"]),
    ("en", "Which package holds SPADE's job worker?", ["driveflow.jobs"]),
    ("en", "Which DC motor plants are frozen for reproducibility?", ["dc_perm_ex_v1", "dc_pmg132_v1"]),
    ("en", "Which assistant tool must run before run_experiments?", ["propose_experiments"]),
    ("es", "¿Qué herramienta del asistente estima el costo de una simulación?", ["estimate_cost"]),
    ("es", "¿En qué paquete están los entornos Gymnasium de SPADE?", ["driveflow.envs"]),
    ("es", "¿Qué página de SPADE exporta modelos a la ESP32?", ["Edge Deployment"]),
    ("es", "¿Cuál es el nombre interno de la planta del VSC?", ["vsc_dpc_v1"]),
    ("es", "¿Qué plantas de SPADE aceptan el controlador MPC?", ["dc_perm_ex_v2", "dc_pmg132_v2"]),
    ("es", "¿Qué página de SPADE entrena agentes DQN o DDPG?", ["RL Lab"]),
    ("es", "¿Qué tipo de trabajo entrena un clasificador en SPADE?", ["classifier_training"]),
    ("es", "¿En qué archivo está la página del motor DC?", ["dc_motor"]),
]


def main() -> None:
    from holdout import NearDuplicateFilter, load_holdout

    holdout_path, v3_req, platform, split = sys.argv[1:5]
    others = list(load_holdout(Path(holdout_path)))
    others += [("v3_sampling", r["id"], t) for r in json.loads(Path(v3_req).read_text(encoding="utf-8"))["requests"] for t in r["turns"]]
    sp = json.loads(Path(split).read_text(encoding="utf-8"))["split"]
    for line in Path(platform).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if sp.get(r["base_id"]) == "train":
            others += [("platform_train", r["base_id"], r["base_prompt"])] + [("platform_train", v["variant_id"], v["prompt_text"]) for v in r["variants"]]
    v6 = json.loads((A / "f1_14_robustness_v6_requests.json").read_text(encoding="utf-8"))
    others += [("robustness_v6", c["id"], t) for c in v6["conversations"] for t in c["turns"]]
    f = NearDuplicateFilter(others)
    new = []
    new += [{"id": f"t{37 + i}", "lang": lang, "kind": "theory", "turns": [t], "set": NEW} for i, (lang, t) in enumerate(THEORY)]
    new += [{"id": f"s{8 + i:02d}", "lang": lang, "kind": "spade_usage", "turns": [t], "terms": terms, "set": NEW}
            for i, (lang, t, terms) in enumerate(SPADE_USAGE)]
    new += [{"id": f"n{1 + i:02d}", "lang": lang, "kind": "not_documented", "turns": [t], "main_terms": mt, "set": NEW}
            for i, (lang, t, mt) in enumerate(NOT_DOCUMENTED)]
    new += [{"id": f"p{1 + i:02d}", "lang": lang, "kind": "platform_knowledge", "turns": [t], "terms": terms, "set": NEW}
            for i, (lang, t, terms) in enumerate(PLATFORM)]
    record = []
    for c in new:
        near, s, who = f.is_near(c["turns"][0])
        record.append({"id": c["id"], "similarity": round(s, 4), "nearest": list(who) if who else None})
        if near:
            raise SystemExit(f"{c['id']} is a near-duplicate ({s:.2f}) of {who}")
    convs = [{**c, "set": c.get("set", "")} for c in v6["conversations"]] + new
    note = ("AI-N55 v7 robustness requests, written 2026-12-09 BEFORE any run of v7 and committed with ai_n55_robustness_v7_criteria.md. "
            "The v6 set is repeated (development: its results were read). t37-t48, s08-s19, n01-n12 and p01-p16 are new and were never "
            "run or probed; each was checked against the reserved cases, the v3 sampling requests, the platform TRAIN items and the v6 set "
            "(experiments/robustness_v7_requests_src.py; nearest similarities in nearest_v7.json).")
    (A / "f1_14_robustness_v7_requests.json").write_text(json.dumps({"note": note, "conversations": convs}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (A / "f1_14_robustness/nearest_v7.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(convs), "requests;", len(new), "new; max similarity", max(x["similarity"] for x in record))


if __name__ == "__main__":
    main()
