"""B9 (PLAN_V040): Luciano's blind review of the pipeline engine against the agent (pipeline_vs_agent_criteria.md).
Adapted from experiments/v8_blind_kit.py (A4 of 2026-12-14).

    python experiments/pipeline_blind_kit.py collect --label pipeline   # engine pipeline (SPADE_ASSISTANT_ENGINE)
    python experiments/pipeline_blind_kit.py collect --label agent      # engine agent, same branch and code
    python experiments/pipeline_blind_kit.py build --key-dir <outside the repo>
    python experiments/pipeline_blind_kit.py score --key <key.json>

collect: each of the 24 requests of docs/audit/assistant/pipeline_blind_review/requests.json (8 theory, 8 usage, 8
configuration; 12 en / 12 es) in a fresh session (cli.build_agent with the given engine, configs/assistant.yaml, seed 0,
the local qwen3.5:9b), keeping the visible text, the card titles and lines, and the model calls. Units without the whole
model on the GPU (AI-N48) are re-run once.

build: for each request, A and B are pipeline and agent in a random order (Python's `secrets`, not a fixed seed, so the order cannot
be guessed from this file). REVIEW.md shows the request and both answers, text and cards, with "A mejor / B mejor / igual"
and a comment line. key.json (which side is pipeline) is written to a separate folder outside the repository, given with --key-dir;
it is committed only after the review.

score: reads Luciano's marks from REVIEW.md and the key; "igual" counts as not preferred (criteria: pipeline preferred in >= 70 %
of the pairs).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
KIT = ROOT / "docs/audit/assistant/pipeline_blind_review"


def collect(label: str, key_dir: str) -> None:
    from driveflow.assistant import cli, hardware
    from driveflow.assistant.config import load_config

    cfg = load_config()
    reqs = json.loads((KIT / "requests.json").read_text(encoding="utf-8"))["requests"]
    out = []
    for r in reqs:
        for attempt in range(2):
            os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix=f"spade_blind_{label}_")
            agent = cli.build_agent(None, cfg, engine=label)
            agent.seed = 0
            t0 = time.perf_counter()
            res = agent.user_turn(r["turns"][0])
            wall = time.perf_counter() - t0
            gpu = hardware.residency_verdict(getattr(agent.client, "placement_log", None))
            if gpu["valid"] or res.model_calls == 0 or attempt == 1:
                break
        out.append({"id": r["id"], "kind": r["kind"], "lang": r["lang"], "request": r["turns"][0], "text": res.text,
                    "cards": [{"title": c.get("title"), "lines": [str(x) for x in c.get("lines", [])][:8]} for c in res.cards],
                    "model_calls": res.model_calls, "turn_s": round(wall, 2), "gpu": gpu["status"]})
        print(r["id"], label, round(wall, 1), "s", res.model_calls, "calls", gpu["status"], flush=True)
    Path(key_dir).mkdir(parents=True, exist_ok=True)
    # outside the repo, next to the key: a file named after the engine would reveal the key
    (Path(key_dir) / f"answers_{label}.json").write_text(json.dumps({"label": label, "model": cfg["model"], "answers": out}, ensure_ascii=False, indent=1) + "\n",
                                              encoding="utf-8")


def _side(a: dict) -> list:
    lines = [a["text"].strip() or "(sin texto)", ""]
    for c in a["cards"]:
        lines.append(f"> **Tarjeta: {c['title']}**")
        lines += [f"> {x}" for x in c["lines"]]
        lines.append("")
    return lines


def build(key_dir: str) -> None:
    v8 = {a["id"]: a for a in json.loads((Path(key_dir) / "answers_pipeline.json").read_text(encoding="utf-8"))["answers"]}  # "v8" = the candidate
    dev = {a["id"]: a for a in json.loads((Path(key_dir) / "answers_agent.json").read_text(encoding="utf-8"))["answers"]}
    key, md = {}, ["# Revisión a ciegas: motor `pipeline` contra `agent` (B9, ronda PLAN_V040)", "",
                   "Veinticuatro pedidos nuevos (8 de teoría, 8 de uso de SPADE, 8 de configuración; mitad en inglés y mitad en español); "
                   "para cada uno, dos respuestas del asistente: **A** y **B**. Una es el motor `pipeline` y la otra el motor `agent`; el "
                   "orden es al azar y la clave está aparte. Todo es SIMULADO.", "",
                   "Para cada par, marca **una** opción con una `x` (por ejemplo `[x] A mejor`) y, si quieres, deja un comentario. "
                   "Juzga cuál responde mejor y más natural: claridad, que explique antes de citar, que no invente, largo adecuado. "
                   "Las tarjetas se muestran porque el usuario también las ve.", "",
                   "Criterio registrado: `pipeline` gana si es preferido en al menos 70 % de los pares (\"igual\" no cuenta como preferido). "
                   "Junto a este archivo sigue pendiente la revisión de la v8 (docs/audit/assistant/v8_blind_review/REVIEW.md en feat/assistant-v8).", ""]
    for i, rid in enumerate(sorted(v8)):
        v8_first = secrets.randbelow(2) == 0
        a, b = (v8[rid], dev[rid]) if v8_first else (dev[rid], v8[rid])
        key[rid] = "A" if v8_first else "B"
        md += [f"---", "", f"## {i + 1}. {rid} — {v8[rid]['request']}", "", "### A", "", *_side(a), "### B", "", *_side(b),
               "**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual", "", "**Comentario:** ", ""]
    (KIT / "REVIEW.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    kd = Path(key_dir)
    kd.mkdir(parents=True, exist_ok=True)
    (kd / "key.json").write_text(json.dumps({"pipeline_side": key, "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=1) + "\n",
                                 encoding="utf-8")
    print("REVIEW.md:", len(key), "pairs; key:", kd / "key.json")


def score(key_path: str) -> None:
    key = json.loads(Path(key_path).read_text(encoding="utf-8"))["pipeline_side"]
    text = (KIT / "REVIEW.md").read_text(encoding="utf-8")
    marks = {}
    for sec in re.split(r"^(?=## \d+\. )", text, flags=re.M):
        m = re.match(r"## \d+\. (q\d+) ", sec)
        j = re.search(r"^\*\*Tu juicio:\*\*(.*)$", sec, re.M)
        if not (m and j):
            continue
        line = j.group(1)
        got = [o for o, rx in (("A", r"\[x\]\s*A mejor"), ("B", r"\[x\]\s*B mejor"), ("=", r"\[x\]\s*igual")) if re.search(rx, line, re.I)]
        marks[m.group(1)] = got[0] if len(got) == 1 else None
    done = {k: v for k, v in marks.items() if v}
    pref = sum(1 for k, v in done.items() if v == key[k])
    res = {"pairs": len(key), "marked": len(done), "pipeline_preferred": pref, "agent_preferred": sum(1 for k, v in done.items() if v not in ("=", key[k])),
           "equal": sum(1 for v in done.values() if v == "="), "share_pipeline_preferred": pref / len(key), "passes_70pct": pref / len(key) >= 0.70,
           "unmarked": sorted(set(key) - set(done))}
    (KIT / "result.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("collect", "build", "score"))
    ap.add_argument("--label", choices=("pipeline", "agent"))
    ap.add_argument("--key-dir", default=str(Path.home() / "post_doc/plataform_proposed/proposed_agent/pipeline_blind_key"))
    a = ap.parse_args()
    if a.cmd == "collect":
        collect(a.label, a.key_dir)
    elif a.cmd == "build":
        build(a.key_dir)
    else:
        score(str(Path(a.key_dir) / "key.json"))
