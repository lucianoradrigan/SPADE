"""Where the time of an assistant turn goes (round 2026-12-10, R2; Luciano's request before any speed change).

    python experiments/profile_latency.py backend --out docs/audit/assistant/latency_profile_2026-12-10_raw.json
    python experiments/profile_latency.py browser --out docs/audit/assistant/latency_profile_2026-12-10_browser.json
    python experiments/profile_latency.py report                                # writes latency_profile_2026-12-10.{md,json}

backend: 10 representative requests (theory, overview, configuration, proposal, "not documented"; English and Spanish,
written for this profile and checked against the reserved evaluation cases) x 3 repetitions (seeds 0-2), each in a fresh
session of SPADE's real agent (cli.build_agent, configs/assistant.yaml, the pinned qwen3.5:9b on the local Ollama). The
client and every tool are wrapped with timers; nothing of the agent changes. Per model call it keeps Ollama's own
durations: load, prompt evaluation (prefill: prompt_eval_count tokens in prompt_eval_duration), generation (eval_count
tokens in eval_duration: the thinking and the visible output together; the split is estimated by tokenising both texts
with the Qwen tokenizer in `report`). The turn's remaining time (guards, post-processing, cards) is the turn wall time
minus model calls and tools.

browser: `spade gui` on the same model; each request typed into the Assistant page of a fresh browser page; times from
Enter to the first visible text of the reply and to the "Answered in" line (the end of the turn), as the user sees them.

Units without the whole model on the GPU (AI-N48, checked through Ollama /api/ps) are marked and not used; a unit
without any model call is valid by its own rule (AI-N61).

A2 of 2026-12-14 (baseline for v8): ``--tag`` names the output files (default 2026-12-10, R2's), ``--reps`` repeats the
browser requests, and the report adds the p95 per kind and the browser first text per kind. What is measured does not
change.

    python experiments/profile_latency.py backend --tag 2026-12-14_dev
    python experiments/profile_latency.py browser --tag 2026-12-14_dev --reps 3
    python experiments/profile_latency.py report  --tag 2026-12-14_dev
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))
OUT = ROOT / "docs/audit/assistant"
REQUESTS = [
    ("theory", "en", "Why does a current loop need to be faster than the speed loop?"),
    ("theory", "es", "¿Por qué el lazo de corriente debe ser más rápido que el de velocidad?"),
    ("overview", "en", "Give me a short tour of what SPADE offers."),
    ("overview", "es", "Cuéntame brevemente qué ofrece SPADE."),
    ("configuration", "en", "I want to simulate the stock DC motor with a PI controller."),
    ("configuration", "es", "Quiero simular el motor DC de serie con un controlador PI."),
    ("proposal", "en", "Please set up a 0.3-second run: stock DC motor, PI control, speed target of 110 rad/s."),
    ("proposal", "es", "Prepara una corrida de 0,3 segundos: motor DC de serie, control PI, velocidad objetivo de 115 rad/s."),
    ("not_documented", "en", "Does SPADE include a Profibus gateway page?"),
    ("not_documented", "es", "¿SPADE trae una página de pasarela Profibus?"),
]


class Timed:
    """Wraps the LLM client: wall time and Ollama's own durations for every call."""

    def __init__(self, inner):
        self.inner, self.calls = inner, []

    def chat(self, messages, tools, *, seed=0, think=None):
        t0 = time.perf_counter()
        r = self.inner.chat(messages, tools, seed=seed, **({"think": think} if think is not None else {}))
        raw = r.raw or {}
        self.calls.append({"wall_s": time.perf_counter() - t0, "n_messages": len(messages), "n_tools": len(tools),
                           "load_s": (raw.get("load_duration") or 0) / 1e9, "prefill_tokens": raw.get("prompt_eval_count"),
                           "prefill_s": (raw.get("prompt_eval_duration") or 0) / 1e9, "gen_tokens": raw.get("eval_count"),
                           "gen_s": (raw.get("eval_duration") or 0) / 1e9, "total_s": (raw.get("total_duration") or 0) / 1e9,
                           "thinking_text": r.thinking or "", "text": r.text or "", "tool_calls": [c.name for c in r.tool_calls],
                           "tool_args": json.dumps([c.arguments for c in r.tool_calls], ensure_ascii=False, default=str)})
        return r

    def __getattr__(self, name):
        return getattr(self.inner, name)


def _wrap_tools(agent, sink: list) -> None:
    from dataclasses import replace

    for name, tool in list(agent.tools.items()):
        fn = tool.fn

        def timed(*a, _fn=fn, _name=name, **k):
            t0 = time.perf_counter()
            try:
                return _fn(*a, **k)
            finally:
                sink.append({"tool": _name, "s": time.perf_counter() - t0})

        agent.tools[name] = replace(tool, fn=timed)


def backend(out: str, seeds: list[int]) -> None:
    import os
    import tempfile

    from driveflow.assistant import cli, hardware
    from driveflow.assistant.config import load_config
    from driveflow.assistant.providers import OllamaProvider

    cfg = load_config()
    units = []
    for seed in seeds:
        for kind, lang, text in REQUESTS:
            os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix="spade_r2_")
            client = Timed(OllamaProvider(cfg))
            agent = cli.build_agent(client, cfg)
            agent.seed = seed
            tools: list = []
            _wrap_tools(agent, tools)
            t0 = time.perf_counter()
            res = agent.user_turn(text)
            wall = time.perf_counter() - t0
            log = getattr(client.inner, "placement_log", None)  # AI-N48: every /api/ps reading of the turn, as F1.13
            gpu = {**hardware.residency_verdict(log), "readings": log}
            units.append({"kind": kind, "lang": lang, "text": text, "seed": seed, "turn_s": wall, "calls": client.calls, "tools": tools,
                          "reply": res.text, "proposal": agent.state.proposal is not None, "gpu": gpu,
                          "system_prompt": agent.messages[0]["content"] if agent.messages and agent.messages[0]["role"] == "system" else "",
                          "tool_schemas": json.dumps([t.schema() for t in agent.tools.values()], ensure_ascii=False)})
            print(kind, lang, seed, round(wall, 1), "s,", len(client.calls), "model calls", flush=True)
    Path(out).write_text(json.dumps({"model": cfg["model"], "think": cfg.get("think"), "context_tokens": cfg.get("context_tokens"),
                                     "units": units}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def browser(out: str, reps: int = 1) -> None:
    import os
    import socket
    import subprocess
    import tempfile
    import urllib.request

    from playwright.sync_api import sync_playwright

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = {**os.environ, "SPADE_WORKSPACE": tempfile.mkdtemp(prefix="spade_r2_gui_"), "TF_CPP_MIN_LOG_LEVEL": "3"}
    # this checkout's code (PYTHONPATH), never another installed `spade`
    cmd = [sys.executable, "-m", "driveflow.spade_cli", "gui", "--port", str(port)]
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base, timeout=2)
                break
            except Exception:  # noqa: BLE001
                time.sleep(1)
        units = []
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
            for rep_i, (kind, lang, text) in [(i, r) for i in range(reps) for r in REQUESTS]:
                page = b.new_page(viewport={"width": 1400, "height": 1000})
                page.goto(base + "/assistant")
                page.wait_for_selector("[data-testid='stChatInputTextArea'], textarea", timeout=120000)
                page.wait_for_timeout(1500)
                n0 = page.locator("[data-testid='stChatMessage']").count()
                box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
                box.fill(text)
                t0 = time.perf_counter()
                box.press("Enter")
                first = done = None
                while time.perf_counter() - t0 < 240:
                    msgs = page.locator("[data-testid='stChatMessage']")
                    n = msgs.count()
                    if first is None and n >= n0 + 2 and len((msgs.nth(n - 1).inner_text() or "").strip()) > 20:
                        first = time.perf_counter() - t0
                    if "Answered in" in (msgs.nth(n - 1).inner_text() if n else ""):
                        done = time.perf_counter() - t0
                        break
                    page.wait_for_timeout(100)
                units.append({"kind": kind, "lang": lang, "text": text, "rep": rep_i, "first_text_s": first, "done_s": done})
                print(kind, lang, first, done, flush=True)
                page.close()
            b.close()
        Path(out).write_text(json.dumps({"units": units}, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        proc.terminate()
        proc.wait(timeout=30)


def _q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def report(raw_path: str, browser_path: str, tokens_path: str | None, out_path: str | None = None) -> None:
    raw = json.loads(Path(raw_path).read_text(encoding="utf-8"))
    br = json.loads(Path(browser_path).read_text(encoding="utf-8")) if Path(browser_path).exists() else {"units": []}
    tok = json.loads(Path(tokens_path).read_text(encoding="utf-8")) if tokens_path and Path(tokens_path).exists() else {}
    def invalid(u) -> bool:  # AI-N48; AI-N61: a unit without any model call has its own rule (the model never ran)
        st = str((u.get("gpu") or {}).get("status", "")) if isinstance(u.get("gpu"), dict) else ""
        return st.startswith("invalid") and not (not u["calls"] and st == "invalid: GPU residency unknown")

    units = [u for u in raw["units"] if not invalid(u)]
    rows = {}
    for u in units:
        calls = u["calls"]
        model_wall = sum(c["wall_s"] for c in calls)
        tools_s = sum(t["s"] for t in u["tools"])
        load = sum(c["load_s"] for c in calls)
        prefill = sum(c["prefill_s"] for c in calls)
        gen = sum(c["gen_s"] for c in calls)
        think_share = tok.get("think_share", {}).get(f"{u['kind']}/{u['lang']}/{u['seed']}")
        rec = {"turn_s": u["turn_s"], "model_calls": len(calls), "load_s": load, "prefill_s": prefill, "gen_s": gen,
               "thinking_s": gen * think_share if think_share is not None else None, "output_s": gen * (1 - think_share) if think_share is not None else None,
               "http_overhead_s": model_wall - load - prefill - gen, "tools_s": tools_s, "rest_s": u["turn_s"] - model_wall - tools_s,
               "prefill_tokens": sum(c["prefill_tokens"] or 0 for c in calls), "gen_tokens": sum(c["gen_tokens"] or 0 for c in calls)}
        rows.setdefault(u["kind"], []).append(rec)
    allr = [r for v in rows.values() for r in v]

    def med(rs, k):
        xs = [r[k] for r in rs if r[k] is not None]
        return round(statistics.median(xs), 2) if xs else None

    def share(rs, k):
        tot = sum(r["turn_s"] for r in rs)
        xs = [r[k] for r in rs if r[k] is not None]
        return round(sum(xs) / tot, 3) if xs and tot else None

    summary = {"units": len(allr), "invalid_ai_n48": len(raw["units"]) - len(units),
               "per_kind": {k: {**{m: med(v, m) for m in ("turn_s", "model_calls", "prefill_tokens", "prefill_s", "gen_tokens", "thinking_s", "output_s", "tools_s", "rest_s")},
                                "turn_p95_s": round(_q([r["turn_s"] for r in v], .95), 2), "n": len(v),
                                "browser_first_text_median_s": med([u for u in br["units"] if u["kind"] == k and u["first_text_s"]], "first_text_s") if br["units"] else None,
                                "browser_done_median_s": med([u for u in br["units"] if u["kind"] == k and u["done_s"]], "done_s") if br["units"] else None}
                            for k, v in rows.items()},
               "share_of_turn_time": {m: share(allr, m) for m in ("load_s", "prefill_s", "thinking_s", "output_s", "gen_s", "http_overhead_s", "tools_s", "rest_s")},
               "model_calls_median": med(allr, "model_calls"), "turn_median_s": med(allr, "turn_s"), "turn_p95_s": round(_q([r["turn_s"] for r in allr], .95), 2),
               "prompt_tokens": tok.get("prompt_tokens"),
               "browser": {"first_text_median_s": med([u for u in br["units"] if u["first_text_s"]], "first_text_s") if br["units"] else None,
                           "done_median_s": med([u for u in br["units"] if u["done_s"]], "done_s") if br["units"] else None, "units": br["units"]}}
    Path(out_path or OUT / "latency_profile_2026-12-10.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("backend", "browser", "report"))
    ap.add_argument("--out")
    ap.add_argument("--raw", default=str(OUT / "latency_profile_2026-12-10_raw.json"))
    ap.add_argument("--browser-file", default=str(OUT / "latency_profile_2026-12-10_browser.json"))
    ap.add_argument("--tokens", default=str(OUT / "latency_profile_2026-12-10_tokens.json"))
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--tag", help="names the files latency_profile_<tag>{,_raw,_browser}.json (A2 of 2026-12-14)")
    ap.add_argument("--reps", type=int, default=1, help="browser repetitions of the requests")
    a = ap.parse_args()
    if a.tag:
        a.raw, a.browser_file = str(OUT / f"latency_profile_{a.tag}_raw.json"), str(OUT / f"latency_profile_{a.tag}_browser.json")
        a.tokens = str(OUT / f"latency_profile_{a.tag}_tokens.json")
    if a.cmd == "backend":
        backend(a.out or a.raw, a.seeds)
    elif a.cmd == "browser":
        browser(a.out or a.browser_file, a.reps)
    else:
        report(a.raw, a.browser_file, a.tokens, str(OUT / f"latency_profile_{a.tag}.json") if a.tag else None)
