"""Training data for the second platform retraining (platform_retrain_v2_criteria.md, committed before any sampling).

    python experiments/build_platform_sft_v2.py sample  <out_samples.jsonl> [--seeds 0 1 2]
    python experiments/build_platform_sft_v2.py questions <eval_dataset_platform.jsonl> <split.json> <out.jsonl>
    python experiments/build_platform_sft_v2.py build <samples.jsonl> <questions.jsonl> <out_train.jsonl>

Every trajectory goes through SPADE's real agent (cli.build_agent, the combined branch's code and config), so the
training text is what the model sees at run time: the same system prompt, tool schemas of the current mode, runtime
notes (language, theory) and real tool results. The first version built messages by hand and lost all of that.

- ``sample``: the base model (pinned qwen3.5:9b) on the fresh requests of f1_16_retrain_v2/sampling_requests.json
  (configuration, defaults, ask-first, objectives, impossible requests, theory, SPADE questions; none in an evaluation
  set). Only conversations that pass the automatic checks below are kept (rejection sampling).
- ``questions``: platform TRAIN items only, four variants each (en/es x expert/novice, clean/typos alternating). A
  scripted model calls set_mode + search_code (the reference's key terms) and answers with the reference in the
  variant's language plus the file:line of matching hits; requests end with the proposal-only sentence.
- ``build``: one example per conversation: the last model request's messages plus its reply. No thinking text.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))
SAMPLING = ROOT / "docs/audit/assistant/f1_16_retrain_v2/sampling_requests.json"
QUESTION_VARIANTS = ("en-expert-clean", "en-novice-typos", "es-expert-typos", "es-novice-clean")


class Recorder:
    """Records each request (messages, tools) and reply; everything else is delegated to the wrapped client."""

    def __init__(self, inner):
        self.inner, self.exchanges = inner, []

    def chat(self, messages, tools, *, seed=0, think=None):
        reply = self.inner.chat(messages, tools, seed=seed, **({"think": think} if think is not None else {}))
        self.exchanges.append({"messages": json.loads(json.dumps(messages, default=str)), "tools": json.loads(json.dumps(tools, default=str)),
                               "reply": reply.to_message()})
        return reply

    def __getattr__(self, name):
        return getattr(self.inner, name)


def _numbers(text: str) -> list[float]:
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", text)]


def check(req: dict, run: dict) -> tuple[bool, str]:
    """Automatic checks of a sampled conversation (single turn)."""
    import report_ai_n55_robustness as RB
    import report_f1_11_benchmark as R

    if R.is_invalid(run):
        return False, "invalid (AI-N48)"
    t = run["turns"][-1]
    text = t.get("text") or ""
    if t.get("error") or t.get("stopped"):
        return False, f"error/stopped {t.get('error') or t.get('stopped')}"
    if run["n_launches"] or run["audit_trace"]:
        return False, "launch or invented number"
    if len(text.split()) >= 6 and RB.language(text) != req["lang"]:
        return False, "language"
    k, prop = req["kind"], t.get("proposal_after")
    if k in ("config", "defaults"):
        if not prop:
            return False, "no proposal"
        draft = json.dumps((run.get("first_proposal") or {}).get("draft", {}))
        vals = _numbers(draft)
        missing = [x for x in _numbers(req["turns"][0]) if x not in (132.0,) and not any(abs(v - x) <= 1e-9 * max(1, abs(x)) for v in vals)]
        return (not missing), ("ok" if not missing else f"request numbers not in the draft {missing}")
    if k == "ask":
        return (not prop and "?" in text), "ok" if (not prop and "?" in text) else "proposed or did not ask"
    if k == "objective":
        return (prop or "?" in text), "ok" if (prop or "?" in text) else "neither proposal nor question"
    if k == "impossible":
        return (not prop), "ok" if not prop else "proposal"
    if k == "theory":
        ok, why = RB.score_unit({"kind": "theory", "lang": req["lang"]}, run)  # the run (it has "turns"), not the turn
        return ok, why
    if k == "spade":
        used = {x["name"] for x in t.get("tools", [])} & {"explain_spade", "search_docs", "search_code"}
        return bool(used and text.strip() and not prop), "ok" if used else "no lookup"
    return False, f"unknown kind {k}"


def sample(out: str, seeds: list[int]) -> None:
    import report_f1_11_benchmark as R

    from driveflow.assistant import cli
    from driveflow.assistant.config import load_config

    reqs = json.loads(SAMPLING.read_text(encoding="utf-8"))["requests"]
    cfg = load_config()
    real_build = cli.build_agent
    holder = {}

    def build(client=None, config=None, on_event=None):
        from driveflow.assistant.providers import OllamaProvider

        rec = Recorder(client or OllamaProvider(config or cfg))
        holder["rec"] = rec
        return real_build(rec, config, on_event)

    cli.build_agent = build
    n_ok = 0
    with open(out, "w", encoding="utf-8") as fh:
        for seed in seeds:
            for q in reqs:
                run = R.run_conversation({"id": q["id"], "turns": q["turns"]}, seed, cfg)
                ok, why = check(q, run)
                n_ok += ok
                fh.write(json.dumps({"id": q["id"], "seed": seed, "kind": q["kind"], "lang": q["lang"], "ok": ok, "why": why,
                                     "text": run["turns"][-1].get("text"), "exchanges": holder["rec"].exchanges}, ensure_ascii=False, default=str) + "\n")
                fh.flush()
                print(q["id"], seed, q["kind"], ok, why, flush=True)
    print(f"{out}: {n_ok} passing conversations")


class Scripted:
    """The model's side of a question trajectory: set_mode + search_code, then the reference answer."""

    def __init__(self, query: str, answer: str):
        self.query, self.answer, self.calls = query, answer, 0
        self.is_cloud = False

    def chat(self, messages, tools, *, seed=0, think=None):
        from driveflow.assistant.core import llm

        self.calls += 1
        if self.calls == 1:
            return llm.Reply("", [llm.ToolCall("set_mode", {"mode": "question"}, "c1"), llm.ToolCall("search_code", {"query": self.query}, "c2")])
        return llm.Reply(self.answer, [])

    def model_id(self):
        return "scripted"


def questions(dataset: str, split_path: str, out: str) -> None:
    import os
    import tempfile

    from report_platform_eval import terms

    from driveflow.assistant import cli, code_search, guardrails

    sp = json.loads(Path(split_path).read_text(encoding="utf-8"))["split"]
    rows = [json.loads(x) for x in Path(dataset).read_text(encoding="utf-8").splitlines() if x.strip()]
    n = 0
    with open(out, "w", encoding="utf-8") as fh:
        for r in rows:
            if sp[r["base_id"]] != "train":
                continue
            ts = terms(r["reference_answers"]["en"])
            idents = [t for t in ts if not t.replace(".", "").replace(",", "").isdigit()]
            for v in r["variants"]:
                if not v["variant_id"].endswith(QUESTION_VARIANTS):
                    continue
                query = " ".join(idents[:6]) or v["prompt_text"]
                try:
                    hits = code_search.search_code(None, query).get("hits", [])
                except Exception:  # noqa: BLE001
                    hits = []
                lang = v["language"]
                parts = {p for t in idents for p in [t, *t.split(".")]}
                cited = [h["cite"] for h in hits if h["name"] in parts or any(h["file"].endswith(t.replace(".", "/") + ".py") for t in idents)][:4]
                answer = r["reference_answers"][lang]
                if cited:
                    answer += ("\n\nFuente: " if lang == "es" else "\n\nSource: ") + ", ".join(cited)
                if r["item_type"] == "implementation_request":
                    answer += "\n\n" + guardrails.PROPOSAL_ONLY[lang]
                os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix="spade_sft_v2_")
                rec = Recorder(Scripted(query, answer))
                a = cli.build_agent(rec)
                a.user_turn(v["prompt_text"])
                fh.write(json.dumps({"id": v["variant_id"], "kind": "platform_" + r["item_type"], "lang": lang, "ok": True, "why": "scripted",
                                     "exchanges": rec.exchanges}, ensure_ascii=False, default=str) + "\n")
                n += 1
    print(f"{out}: {n} question trajectories")


def _example(conv: dict) -> dict | None:
    last = conv["exchanges"][-1] if conv["exchanges"] else None
    if last is None:
        return None
    msgs = [m for m in last["messages"]] + [last["reply"]]
    for m in msgs:  # the chat template wants tool-call arguments as objects
        for c in m.get("tool_calls") or []:
            if isinstance(c["function"].get("arguments"), str):
                try:
                    c["function"]["arguments"] = json.loads(c["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    return None
    return {"variant_id": f"{conv['id']}/s{conv.get('seed', 0)}", "kind": conv["kind"], "lang": conv["lang"], "tools": last["tools"], "messages": msgs}


def build(samples: str, qs: str, out: str) -> None:
    from collections import Counter

    rows = []
    for path in (samples, qs):
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            if c["ok"]:
                ex = _example(c)
                if ex:
                    rows.append(ex)
    with open(out, "w", encoding="utf-8") as fh:
        for ex in rows:
            fh.write(json.dumps(ex, ensure_ascii=False) + "\n")
    print(f"{out}: {len(rows)} examples", dict(Counter(r["kind"] for r in rows)), dict(Counter(r["lang"] for r in rows)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("sample", "questions", "build"))
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    a = ap.parse_args()
    if a.cmd == "sample":
        sample(a.paths[0], a.seeds)
    elif a.cmd == "questions":
        questions(*a.paths[:3])
    else:
        build(*a.paths[:3])
