"""C4 (round 2026-12-01): the assistant's CONNECTION to an Ollama server, end to end. **This checks the connection,
not the quality.** The model used here is a small one chosen only because it downloads fast on a CI runner; its
answers say nothing about SPADE's assistant, whose quality is measured only with the pinned `qwen3.5:9b`
(docs/assistant/BENCHMARKS.md), by hand, on a GPU.

    OLLAMA_HOST=127.0.0.1:11434 python scripts/ci_ollama_plumbing.py --model qwen3:0.6b [--out report.json]

What it checks: `load_config()` takes the server from OLLAMA_HOST (AI-N32); the client finds the runtime and the model;
one real assistant turn (`build_agent` + `Agent.user_turn`, the same path as the CLI and the Assistant page) makes at
least one model call through that server and gets the reply back, with no exception or timeout. How the turn ends and
what the answer says are recorded, not judged. The pinned tag and digest are replaced by --model in memory only (configs/assistant.yaml is not
touched). Exit code 0 only if the connection worked."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

REQUEST = "Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s."


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", required=True, help="a small Ollama model, only to exercise the connection")
    ap.add_argument("--out", default=None, help="write the report as JSON here")
    ap.add_argument("--timeout", type=float, default=600.0, help="per model call (a CPU runner is slow)")
    args = ap.parse_args(argv)
    from driveflow.assistant.cli import build_agent
    from driveflow.assistant.config import load_config
    from driveflow.assistant.core import llm

    cfg = load_config(overrides={"model": {"tag": args.model, "digest": None, "status": "C4 plumbing check only"}, "timeout_s": args.timeout})
    rep = {"what": "connection (plumbing) check, NOT a quality measurement; quality is measured only with qwen3.5:9b",
           "model": args.model, "base_url": cfg["base_url"], "base_url_source": cfg["base_url_source"], "request": REQUEST}
    client = llm.OllamaClient(cfg)
    try:
        info = client.check()
    except (llm.RuntimeUnavailable, llm.ModelNotAvailable) as exc:
        rep.update(ok=False, error=f"{type(exc).__name__}: {exc}")
        return _finish(rep, args.out)
    rep["ollama_version"] = info["runtime_version"]
    agent = build_agent(client=client, config=cfg)
    t0 = time.perf_counter()
    try:
        res = agent.user_turn(REQUEST)
    except Exception as exc:  # noqa: BLE001 -- the report must say what broke
        rep.update(ok=False, error=f"{type(exc).__name__}: {exc}", latency_s=round(time.perf_counter() - t0, 1))
        return _finish(rep, args.out)
    calls = [e for e in agent.trace.events if e.get("kind") == "model"]
    rep.update(latency_s=round(time.perf_counter() - t0, 1), model_calls=res.model_calls, tool_calls=res.tool_calls, stopped=res.stopped,
               reply_chars=len(res.text or ""), reply_excerpt=(res.text or "")[:300], tools_called=[c["name"] for e in calls for c in e.get("tool_calls", [])])
    # Connection only: at least one model call went to the server and came back. How the turn ended (a small model
    # often calls tools wrongly, so the loop may stop on "errors") is recorded, not judged: that is quality.
    rep["ok"] = res.model_calls >= 1
    return _finish(rep, args.out)


def _finish(rep: dict, out: str | None) -> int:
    text = json.dumps(rep, indent=1, ensure_ascii=False)
    print(text)
    if out:
        Path(out).write_text(text + "\n", encoding="utf-8")
    print("ollama plumbing:", "OK (connection works; quality not measured)" if rep.get("ok") else "FAILED")
    return 0 if rep.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
