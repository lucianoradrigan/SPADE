"""Latency breakdown of the local assistant (qwen3.5:9b, Ollama). Read-only on SPADE: it wraps OllamaClient._request
to record Ollama's own timings per /api/chat call. Usage: python measure.py <out.json> [variant]
variant: baseline | (others are passed as config overrides by name below). All simulated; no paid call."""
import json, os, sys, tempfile, time
B = os.path.dirname(os.path.abspath(__file__))
os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix="lat_ws_", dir=B)
from driveflow.assistant.core import llm
from driveflow.assistant.cli import build_agent
from driveflow.assistant.config import load_config
from driveflow.assistant import hardware

CALLS = []
_orig = llm.OllamaClient._request
def _req(self, path, payload=None, timeout=None):
    t0 = time.perf_counter(); data = _orig(self, path, payload, timeout); wall = time.perf_counter() - t0
    if path == "/api/chat":
        msg = data.get("message") or {}
        CALLS.append({"wall_s": wall, "think": payload.get("think"), "tools": len(payload.get("tools") or []),
                      "n_messages": len(payload["messages"]), "keep_alive": payload.get("keep_alive"),
                      "load_s": (data.get("load_duration") or 0) / 1e9, "prompt_tokens": data.get("prompt_eval_count"),
                      "prompt_s": (data.get("prompt_eval_duration") or 0) / 1e9, "out_tokens": data.get("eval_count"),
                      "out_s": (data.get("eval_duration") or 0) / 1e9, "thinking_chars": len(msg.get("thinking") or ""),
                      "content_chars": len(msg.get("content") or ""), "tool_calls": [c["function"]["name"] for c in msg.get("tool_calls") or []]})
    return data
llm.OllamaClient._request = _req

SCRIPTS = {
    "config": ["Run the standard DC motor with a PI controller at 120 rad/s for 0.3 s", "yes, propose it"],
    "objective": ["I want the DC motor's speed overshoot below 4 %; tune the PI", "yes, propose it"],
    "docs": ["What is S-21 and which plants does it affect?"],
}
if os.environ.get("LAT_SCRIPTS"):
    SCRIPTS = json.loads(os.environ["LAT_SCRIPTS"])
out_path = sys.argv[1]; variant = sys.argv[2] if len(sys.argv) > 2 else "baseline"
cfg = load_config()
VARIANTS = {"baseline": {}, "keep_alive": {"_keep_alive": "30m"}, "think_off": {"think": False}}
cfg.update(VARIANTS.get(variant, {}))
if os.environ.get("LAT_BASE_URL"):
    cfg["base_url"] = os.environ["LAT_BASE_URL"]  # a private Ollama instance (server-settings experiments)
if variant == "constant_tools":  # EXPERIMENT ONLY: the model sees every tool, in a fixed order; check_call stays strict
    from driveflow.assistant.core import loop as _loop
    from driveflow.assistant import catalog as _c, objective as _o, tools as _t
    _ALL = ["set_mode"] + [t.name for t in _t.CONFIG_TOOLS + _o.OBJECTIVE_TOOLS + _c.CATALOG_TOOLS]
    _loop.visible_tools = lambda state: list(_ALL)
if variant == "keep_alive":
    _orig_chat = llm.OllamaClient._request

res = {"variant": variant, "placement_before": hardware.query_placement(cfg["base_url"], cfg["model"]["tag"]), "turns": []}
for name, msgs in SCRIPTS.items():
    a = build_agent(config=cfg)
    for text in msgs:
        CALLS.clear(); t0 = time.perf_counter()
        r = a.user_turn(text)
        wall = time.perf_counter() - t0
        llm_s = sum(c["wall_s"] for c in CALLS)
        res["turns"].append({"script": name, "user": text, "wall_s": round(wall, 2), "llm_wall_s": round(llm_s, 2),
                             "other_s": round(wall - llm_s, 2), "n_calls": len(CALLS), "proposal": a.state.proposal is not None,
                             "text": (r.text or "")[:160], "calls": CALLS[:]})
        t = res["turns"][-1]
        print(f"{name:9s} {wall:6.1f}s llm {llm_s:6.1f}s calls {len(CALLS)} out_tok {sum(c['out_tokens'] or 0 for c in CALLS)} "
              f"prompt_tok {sum(c['prompt_tokens'] or 0 for c in CALLS)} load {sum(c['load_s'] for c in CALLS):.1f}s", flush=True)
res["placement_after"] = hardware.query_placement(cfg["base_url"], cfg["model"]["tag"])
json.dump(res, open(out_path, "w"), indent=1)
