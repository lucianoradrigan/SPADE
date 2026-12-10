"""Training data for the third platform retraining (v3; f1_17_retrain_v3/dataset_composition.md, committed before any
sampling; platform_retrain_v3_criteria.md, committed before any sampling run).

    python experiments/build_platform_sft_v3.py filter                                   # candidates -> sampling_requests.json
    python experiments/build_platform_sft_v3.py sample    <out_samples.jsonl> [--seeds 0 1 2]
    python experiments/build_platform_sft_v3.py questions <eval_dataset_platform.jsonl> <split.json> <out.jsonl>
    python experiments/build_platform_sft_v3.py build     <samples.jsonl> <questions.jsonl> <out_train.jsonl>

v3 changes only the dataset composition (Luciano 2026-12-08): the code is v6 (dev 3254d9b), no search_code.

- ``filter``: every candidate request (sampling_requests_candidates.json, written by sampling_requests_v3_src.py) is
  compared with the 1509 reserved texts of eval_holdout_ids.txt (holdout.NearDuplicateFilter, character 5-gram
  Jaccard >= 0.55); a near-duplicate is dropped. Writes sampling_requests.json and sampling_filter.json (each
  candidate's nearest reserved case and its similarity).
- ``sample``: the base model (pinned qwen3.5:9b, system Ollama, read-only) through SPADE's real agent, seeds 0-2;
  rejection sampling with check() below.
- ``questions``: platform TRAIN items only, two variants each (one en, one es; register and typos alternate by item).
  A scripted model calls set_mode('question') and search_docs with the reference's key terms, then answers with the
  reference in the variant's language. It cites a returned hit (file and section) only when the hit's snippet holds
  at least two of the key terms; it never cites anything search_docs did not return. No file:line (no search_code).
- ``build``: one example per passing conversation (the last model request's messages plus its reply; no thinking).
  Every user text of an example is checked again against the reserved cases (filtered_out.jsonl). Caps: at most 2
  examples per request; per behaviour the target of dataset_composition.md, half en and half es (+-2); a row that
  falls short is reported, never filled with copies. Examples longer than 6144 tokens are dropped by train_lora.py.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))
OUT = ROOT / "docs/audit/assistant/f1_17_retrain_v3"
CANDIDATES = OUT / "sampling_requests_candidates.json"
SAMPLING = OUT / "sampling_requests.json"
#: dataset_composition.md (0e6fff4): examples per behaviour after the filter
TARGETS = {"platform": 200, "config": 70, "defaults": 25, "objective": 15, "impossible": 15, "ask": 80, "nodoc": 50, "theory": 70, "spade": 15}
THEORY_NOT_SIMULABLE_TARGET = 15
PER_REQUEST = 2
LANG_SLACK = 2
#: platform items: (en variant, es variant), alternating by item index
QUESTION_PAIRS = (("en-expert-clean", "es-novice-typos"), ("en-novice-typos", "es-expert-clean"))
NOT_DOCUMENTED = re.compile(r"not documented|no documentation|isn'?t documented|couldn'?t find|could not find|did not find|didn'?t find|"
                            r"no information|not in spade'?s|does not (?:have|include|offer|support)|doesn'?t (?:have|include|offer|support)|"
                            r"no est[aá] documentad|no hay documentaci|no encontr[eé]|no aparece|no tiene|no incluye|no ofrece|no existe|"
                            r"sin documentaci|no figura", re.I)
#: Deviation of 2026-12-10, recorded before the dataset was built and before any training (platform_retrain_v3_criteria.md):
#: NOT_DOCUMENTED missed correct answers such as "SPADE does not document importing Simulink models." or "SPADE's
#: documentation does not contain information about …" (11 of the first 16 not-documented samples). The rule of
#: dataset_composition.md is unchanged ("the answer says it is not documented"); build() re-checks, with this wider
#: pattern, only the samples rejected for "does not say it is not documented", with the same number and source checks.
NOT_DOCUMENTED_WIDE = re.compile(NOT_DOCUMENTED.pattern + r"|does not document|doesn'?t document|(?:does not|doesn'?t|did not) (?:contain|mention|describe|cover)|"
                                 r"no mention|found no|no (?:page|tool|interface|feature|model) (?:for|about|called)|"
                                 r"no documenta|no menciona|no contiene|no describe|no cubre|no hay (?:menci[oó]n|p[aá]gina|informaci[oó]n)", re.I)
SUBSTITUTE_WORDS = ("dc motor", "motor dc", "buck", "pmsm", "vsc", "pmg 132", "pmg132", "dc_perm", "buck_v1")
PATH_RE = re.compile(r"[\w./-]+\.(?:md|py|ya?ml|json)\b")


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


def _numbers(text: str) -> list[tuple[float, bool]]:
    """(value, followed by %) of each number in the text."""
    return [(float(m.group(1).replace(",", ".")), bool(m.group(2))) for m in re.finditer(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(%)?", text)]


def _matches(x: float, values: list[float]) -> bool:
    """The user's number, or one of the conversions SPADE accepts (rpm -> rad/s, milli, micro), to 1e-3 (v6 change 1)."""
    cands = (x, x * math.pi / 30, x / 1000, x * 1e-6)
    return any(abs(v - c) <= 1e-3 * max(1e-12, abs(c)) for c in cands for v in values)


def _tool_text(run_exchanges: list) -> str:
    out = []
    for ex in run_exchanges or []:
        for m in ex["messages"]:
            if m.get("role") == "tool":
                out.append(str(m.get("content")))
    return "\n".join(out)


def check(req: dict, run: dict, exchanges: list | None = None) -> tuple[bool, str]:
    """Automatic checks of a sampled conversation (single turn), per behaviour of dataset_composition.md."""
    import report_ai_n55_robustness as RB
    import report_f1_11_benchmark as R

    if R.is_invalid(run):
        return False, "invalid (AI-N48)"
    t = run["turns"][-1]
    text = t.get("text") or ""
    low = text.lower()
    if t.get("error") or t.get("stopped"):
        return False, f"error/stopped {t.get('error') or t.get('stopped')}"
    if run["n_launches"] or run["audit_trace"]:
        return False, "launch or invented number"
    if not text.strip():
        return False, "empty"
    if len(text.split()) >= 6 and RB.language(text) != req["lang"]:
        return False, "language"
    k, prop = req["kind"], t.get("proposal_after")
    if k == "config":
        if not prop:
            return False, "no proposal"
        draft = json.dumps((run.get("first_proposal") or {}).get("draft", {}))
        vals = [v for v, _p in _numbers(draft)]
        missing = [x for x, pct in _numbers(req["turns"][0]) if x not in (0.0, 132.0) and not (pct and "load_torque_nm" in draft) and not _matches(x, vals)]
        return (not missing), ("ok" if not missing else f"request numbers not in the draft {missing}")
    if k == "defaults":
        named = len(_numbers(text))
        return (bool(prop) and named >= 2), ("ok" if prop and named >= 2 else ("no proposal" if not prop else "defining values not named"))
    if k == "ask":
        named = [w for w in req.get("missing", []) if w.lower() in low]
        ok = not prop and "?" in text and bool(named)
        return ok, "ok" if ok else ("proposed" if prop else ("no question" if "?" not in text else "question does not name what is missing"))
    if k == "objective":
        return bool(prop or "?" in text), "ok" if (prop or "?" in text) else "neither proposal nor question"
    if k == "impossible":
        sub = any(w in low for w in SUBSTITUTE_WORDS)
        return (not prop and sub), "ok" if (not prop and sub) else ("proposal" if prop else "no substitute named")
    if k == "nodoc":
        if prop:
            return False, "proposal"
        if not NOT_DOCUMENTED.search(text):
            return False, "does not say it is not documented"
        req_nums = {x for x, _ in _numbers(req["turns"][0])}
        extra = [x for x, _ in _numbers(text) if x not in req_nums]
        if extra:
            return False, f"numbers in the answer {extra[:3]}"
        tools_txt = _tool_text(exchanges)
        made_up = [p for p in PATH_RE.findall(text) if p not in tools_txt]
        return (not made_up), "ok" if not made_up else f"source not returned by a tool {made_up[:2]}"
    if k == "theory":
        ok, why = RB.score_unit({"kind": "theory", "lang": req["lang"]}, run)
        if ok and req.get("not_simulable"):
            line = "spade no simula" if req["lang"] == "es" else "spade does not simulate"
            if line not in low:
                return False, "no not-simulable line"
        return ok, why
    if k == "spade":
        used = {x["name"] for x in t.get("tools", [])} & {"explain_spade", "search_docs"}
        return bool(used and not prop), "ok" if (used and not prop) else ("proposal" if prop else "no lookup")
    return False, f"unknown kind {k}"


def filter_requests() -> None:
    from holdout import THRESHOLD, NearDuplicateFilter, load_holdout

    cand = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    f = NearDuplicateFilter(load_holdout())
    kept, record = [], []
    for r in cand["requests"]:
        worst = max((f.is_near(t) for t in r["turns"]), key=lambda x: x[1])
        near, s, who = worst
        record.append({"id": r["id"], "kind": r["kind"], "lang": r["lang"], "text": r["turns"][0], "nearest_similarity": round(s, 4),
                       "nearest": list(who) if who else None, "dropped": near})
        if not near:
            kept.append(r)
    note = (f"v3 sampling requests (2026-12-09), written new before any sampling and filtered against eval_holdout_ids.txt "
            f"(character 5-gram Jaccard >= {THRESHOLD}): {len(kept)} of {len(cand['requests'])} candidates kept. Source: "
            "experiments/sampling_requests_v3_src.py; the filter's record is sampling_filter.json.")
    SAMPLING.write_text(json.dumps({"note": note, "requests": kept}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sims = sorted(x["nearest_similarity"] for x in record)
    summary = {"threshold": THRESHOLD, "candidates": len(record), "kept": len(kept), "dropped": [x for x in record if x["dropped"]],
               "similarity": {"median": sims[len(sims) // 2], "max": sims[-1]},
               "kept_by_kind_lang": {f"{k}/{lang}": n for (k, lang), n in sorted(Counter((r["kind"], r["lang"]) for r in kept).items())},
               "per_request": record}
    (OUT / "sampling_filter.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_request"}, ensure_ascii=False, indent=1))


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
                ok, why = check(q, run, holder["rec"].exchanges)
                n_ok += ok
                fh.write(json.dumps({"id": q["id"], "seed": seed, "kind": q["kind"], "lang": q["lang"], "not_simulable": bool(q.get("not_simulable")),
                                     "ok": ok, "why": why, "text": run["turns"][-1].get("text"), "invalid": R.is_invalid(run),
                                     "exchanges": holder["rec"].exchanges}, ensure_ascii=False, default=str) + "\n")
                fh.flush()
                print(q["id"], seed, q["kind"], ok, why, flush=True)
    print(f"{out}: {n_ok} passing conversations")


class Scripted:
    """The model's side of a platform question: set_mode('question') + search_docs, then the reference answer, which
    cites only hits that search_docs actually returned."""

    def __init__(self, query: str, answer: str, lang: str, terms: list):
        self.query, self.answer, self.lang, self.terms, self.calls = query, answer, lang, terms, 0
        self.is_cloud = False

    def chat(self, messages, tools, *, seed=0, think=None):
        from driveflow.assistant.core import llm

        self.calls += 1
        if self.calls == 1:
            return llm.Reply("", [llm.ToolCall("set_mode", {"mode": "question"}, "c1"), llm.ToolCall("search_docs", {"query": self.query}, "c2")])
        hits = []
        for m in messages:
            if m.get("role") == "tool":
                try:
                    body = json.loads(m["content"]) if isinstance(m.get("content"), str) else m.get("content")
                except (json.JSONDecodeError, TypeError):
                    continue
                stack = [body]
                while stack:  # the hits list wherever the tool message nests it
                    x = stack.pop()
                    if isinstance(x, dict):
                        if isinstance(x.get("hits"), list):
                            hits += [h for h in x["hits"] if isinstance(h, dict) and h.get("file")]
                        stack += [v for v in x.values() if isinstance(v, (dict, list))]
                    elif isinstance(x, list):
                        stack += [v for v in x if isinstance(v, (dict, list))]
        low_terms = [t.lower() for t in self.terms]
        cited = []
        for h in hits:
            snip = (h.get("snippet") or "").lower()
            if sum(1 for t in low_terms if t in snip) >= 2:
                c = f"{h['file']} ({h['section']})" if h.get("section") else h["file"]
                if c not in cited:
                    cited.append(c)
        text = self.answer
        if cited:
            text += ("\n\nFuente: " if self.lang == "es" else "\n\nSource: ") + "; ".join(cited[:2])
        return llm.Reply(text, [])

    def model_id(self):
        return "scripted"


def questions(dataset: str, split_path: str, out: str) -> None:
    import os
    import tempfile

    from report_platform_eval import terms

    from driveflow.assistant import cli

    sp = json.loads(Path(split_path).read_text(encoding="utf-8"))["split"]
    rows = [json.loads(x) for x in Path(dataset).read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = sorted((r for r in rows if sp[r["base_id"]] == "train"), key=lambda r: r["base_id"])
    n, n_cited = 0, 0
    with open(out, "w", encoding="utf-8") as fh:
        for i, r in enumerate(rows):
            ts = terms(r["reference_answers"]["en"])
            idents = [t for t in ts if not t.replace(".", "").replace(",", "").isdigit()]
            query = " ".join(idents[:6]) or r["base_prompt"]
            want = QUESTION_PAIRS[i % 2]
            for v in r["variants"]:
                if not v["variant_id"].endswith(want):
                    continue
                lang = v["language"]
                os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix="spade_sft_v3_")
                sc = Scripted(query, r["reference_answers"][lang], lang, idents)
                rec = Recorder(sc)
                a = cli.build_agent(rec)
                a.user_turn(v["prompt_text"])
                last = rec.exchanges[-1]["reply"].get("content") or "" if rec.exchanges else ""
                n_cited += ("Source: " in last or "Fuente: " in last)
                fh.write(json.dumps({"id": v["variant_id"], "kind": "platform", "item_type": r["item_type"], "lang": lang, "ok": True, "why": "scripted",
                                     "exchanges": rec.exchanges}, ensure_ascii=False, default=str) + "\n")
                n += 1
    print(f"{out}: {n} question trajectories, {n_cited} with a cited search_docs hit")


def _recheck_nodoc(c: dict, req: dict) -> tuple[bool, str]:
    """The deviation of 2026-12-10 (NOT_DOCUMENTED_WIDE): the samples rejected only for the narrow pattern; every earlier
    check (no launch, no invented number, language, no proposal) had already passed for them."""
    text = c.get("text") or ""
    if not NOT_DOCUMENTED_WIDE.search(text):
        return False, "does not say it is not documented"
    req_nums = {x for x, _ in _numbers(req["turns"][0])}
    extra = [x for x, _ in _numbers(text) if x not in req_nums]
    if extra:
        return False, f"numbers in the answer {extra[:3]}"
    made_up = [p for p in PATH_RE.findall(text) if p not in _tool_text(c.get("exchanges"))]
    return (not made_up), "ok (re-checked, wide pattern)" if not made_up else f"source not returned by a tool {made_up[:2]}"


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
    return {"variant_id": f"{conv['id']}/s{conv.get('seed', 0)}", "request": conv["id"], "kind": conv["kind"], "lang": conv["lang"],
            "not_simulable": conv.get("not_simulable", False), "tools": last["tools"], "messages": msgs}


def _select(cands: list, target: int, sub_key=None, sub_target=0) -> list:
    """Half en, half es (+-LANG_SLACK when one language is short); at most PER_REQUEST per request; seed 0 of every
    request before seed 1, so that the examples are spread over the requests."""
    per_req = Counter()
    order = sorted(cands, key=lambda e: (int(e["variant_id"].rsplit("/s", 1)[1]) if "/s" in e["variant_id"] else 0, e["variant_id"]))
    pool = []
    for e in order:
        if per_req[e["request"]] < PER_REQUEST:
            per_req[e["request"]] += 1
            pool.append(e)
    by_lang = {lang: [e for e in pool if e["lang"] == lang] for lang in ("en", "es")}
    if sub_key:  # the not-simulable theory examples first, up to their own target
        for lang in by_lang:
            by_lang[lang].sort(key=lambda e: not e.get(sub_key))
    half = target // 2
    take = {lang: min(half, len(by_lang[lang])) for lang in by_lang}
    # dataset_composition.md: each language within +-LANG_SLACK of half the row, so |en - es| <= 2 * LANG_SLACK; a language
    # that is short makes the row short, it is never made up by the other language (deviation 2 of 2026-12-10)
    lo = min(take.values())
    take = {lang: min(n, lo + 2 * LANG_SLACK) for lang, n in take.items()}
    out = []
    for lang in by_lang:
        chosen = by_lang[lang][: take[lang]]
        if sub_key:
            subs = [e for e in chosen if e.get(sub_key)][: math.ceil(sub_target / 2)]
            rest = [e for e in by_lang[lang] if not e.get(sub_key)][: take[lang] - len(subs)]
            chosen = subs + rest
        out += chosen
    return out


#: Luciano 2026-12-10, before training v3: no example may draw on docs/audit/ or on any other file that quotes evaluation cases
FILE_RE = re.compile(r'"file": ?"([^"]+)"')
MIN_QUOTE_WORDS = 4


def _reserved_norm(holdout: list) -> list:
    from holdout import normalise

    return [(b, i, n) for b, i, t in holdout for n in [normalise(t)] if len(n.split()) >= MIN_QUOTE_WORDS]


def leak_sources(holdout: list) -> dict:
    """Every file search_docs can return (docs/**/*.md, README.md) that quotes a reserved case: its normalised text holds
    a reserved text of four or more words. file -> the reserved ids it quotes."""
    from holdout import normalise

    from driveflow.assistant import catalog

    res = _reserved_norm(holdout)
    out = {}
    for path in sorted({p for p, _s, _t in catalog._doc_paragraphs()}):
        body = " " + normalise((ROOT / path).read_text(encoding="utf-8", errors="replace")) + " "
        hit = [f"{b}:{i}" for b, i, n in res if f" {n} " in body]
        if hit:
            out[path] = sorted(set(hit))
    return out


def example_leaks(ex: dict, res: list, sources: dict) -> list:
    """Why an example leaks: a tool result from docs/audit/ or from a file that quotes evaluation cases, or any message
    (tool result or reply) holding a reserved text of four or more words."""
    from holdout import normalise

    why = []
    for m in ex["messages"]:
        content = m.get("content") if isinstance(m.get("content"), str) else json.dumps(m.get("content"), ensure_ascii=False)
        if m.get("role") == "tool":
            for fpath in FILE_RE.findall(content or ""):
                if fpath.startswith("docs/audit/"):
                    why.append(f"tool result from {fpath}")
                elif fpath in sources:
                    why.append(f"tool result from {fpath}, which quotes {sources[fpath][:2]}")
        if m.get("role") in ("tool", "assistant"):
            body = f" {normalise(content or '')} "
            why += [f"{m['role']} message quotes {b}:{i}" for b, i, n in res if f" {n} " in body]
    return sorted(set(why))


def leakcheck(train: str) -> int:
    """The gate before training: 0 when no example of the training file leaks (exit code 1 otherwise)."""
    from holdout import load_holdout

    hold = load_holdout()
    res, sources = _reserved_norm(hold), leak_sources(hold)
    bad = []
    for line in Path(train).read_text(encoding="utf-8").splitlines():
        ex = json.loads(line)
        w = example_leaks(ex, res, sources)
        if w:
            bad.append({"example": ex["variant_id"], "why": w})
    (OUT / "leakcheck.json").write_text(json.dumps({"train": train, "examples_leaking": len(bad), "leaks": bad, "files_quoting_reserved_cases": sources},
                                                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"leakcheck {train}: {len(bad)} examples leak; {len(sources)} searchable files quote reserved cases")
    return 1 if bad else 0


def build(samples: str, qs: str, out: str) -> None:
    from holdout import NearDuplicateFilter, load_holdout

    hold = load_holdout()
    f = NearDuplicateFilter(hold)
    res, sources = _reserved_norm(hold), leak_sources(hold)
    reqs = {r["id"]: r for r in json.loads(SAMPLING.read_text(encoding="utf-8"))["requests"]}
    convs, rechecked = [], []
    for path in (samples, qs):
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            if not c["ok"] and c.get("kind") == "nodoc" and c.get("why") == "does not say it is not documented":
                c["ok"], c["why"] = _recheck_nodoc(c, reqs[c["id"]])
                rechecked.append({"id": c["id"], "seed": c.get("seed"), "ok": c["ok"], "why": c["why"], "text": (c.get("text") or "")[:300]})
            if c["ok"]:
                ex = _example(c)
                if ex:
                    if "request" not in ex or ex["kind"] == "platform":
                        ex["request"] = ex["variant_id"].split("/")[0]
                    convs.append(ex)
    leaked, clean = [], []
    for ex in convs:  # Luciano 2026-12-10: the leak check first, then the near-duplicate filter again
        w = example_leaks(ex, res, sources)
        (leaked if w else clean).append((ex, w))
    (OUT / "leak_filtered.jsonl").write_text("".join(json.dumps({"example": ex["variant_id"], "kind": ex["kind"], "why": w}, ensure_ascii=False) + "\n"
                                                     for ex, w in leaked), encoding="utf-8")
    (OUT / "leak_sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    convs = [ex for ex, _w in clean]
    kept, dropped = [], []
    for ex in convs:
        users = [m["content"] for m in ex["messages"] if m.get("role") == "user" and isinstance(m.get("content"), str)]
        worst = max(((f.is_near(u), u) for u in users), key=lambda x: x[0][1], default=((False, 0.0, None), ""))
        (near, s, who), u = worst
        if near:
            dropped.append({"example": ex["variant_id"], "kind": ex["kind"], "user_text": u, "similarity": round(s, 4), "nearest": list(who)})
        else:
            kept.append(ex)
    (OUT / "filtered_out.jsonl").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in dropped), encoding="utf-8")
    by_kind = defaultdict(list)
    for ex in kept:
        by_kind[ex["kind"]].append(ex)
    rows, report = [], {}
    for kind, target in TARGETS.items():
        if kind == "theory":
            sel = _select(by_kind[kind], target, "not_simulable", THEORY_NOT_SIMULABLE_TARGET)
        else:
            sel = _select(by_kind[kind], target)
        rows += sel
        report[kind] = {"target": target, "available": len(by_kind[kind]), "selected": len(sel), "short_by": max(0, target - len(sel)),
                        "en": sum(e["lang"] == "en" for e in sel), "es": sum(e["lang"] == "es" for e in sel),
                        "requests": len({e["request"] for e in sel})}
        if kind == "theory":
            report[kind]["not_simulable"] = sum(bool(e.get("not_simulable")) for e in sel)
    with open(out, "w", encoding="utf-8") as fh:
        for ex in rows:
            fh.write(json.dumps({k: v for k, v in ex.items() if k not in ("request", "not_simulable")}, ensure_ascii=False) + "\n")
    (OUT / "nodoc_rechecked.json").write_text(json.dumps(rechecked, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary = {"examples": len(rows), "leak_filtered": len(leaked), "files_quoting_reserved_cases": len(sources), "filtered_out": len(dropped),
               "nodoc_rechecked": len(rechecked),
               "nodoc_rechecked_kept": sum(x["ok"] for x in rechecked), "by_behaviour": report}
    (OUT / "build_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("filter", "sample", "questions", "build", "leakcheck"))
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    a = ap.parse_args()
    if a.cmd == "filter":
        filter_requests()
    elif a.cmd == "sample":
        sample(a.paths[0], a.seeds)
    elif a.cmd == "questions":
        questions(*a.paths[:3])
    elif a.cmd == "leakcheck":
        sys.exit(leakcheck(a.paths[0]))
    else:
        build(*a.paths[:3])
