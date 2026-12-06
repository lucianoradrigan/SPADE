"""Run the SPADE GUI with OllamaClient._request and the page's _paint_all wrapped to log timings (measurement only)."""
import json, os, sys, time
LOG = os.environ["LAT_LOG"]
def log(rec):
    with open(LOG, "a") as f: f.write(json.dumps(rec) + "\n")
from driveflow.assistant.core import llm
_o = llm.OllamaClient._request
def _req(self, path, payload=None, timeout=None):
    t0 = time.time(); d = _o(self, path, payload, timeout)
    if path == "/api/chat":
        log({"ev": "chat", "t0": t0, "wall": time.time() - t0, "prompt_s": (d.get("prompt_eval_duration") or 0) / 1e9,
             "out_s": (d.get("eval_duration") or 0) / 1e9, "out_tok": d.get("eval_count"), "n_msgs": len(payload["messages"]),
             "tools": len(payload.get("tools") or [])})
    return d
llm.OllamaClient._request = _req
import driveflow.viz.views.assistant as A
_p = A._paint_all
def _paint(*a, **k):
    t0 = time.time(); r = _p(*a, **k); log({"ev": "paint", "t0": t0, "wall": time.time() - t0, "speaking": bool(k.get("speaking"))}); return r
A._paint_all = _paint
_t = A.agent_turn if hasattr(A, "agent_turn") else None
_u = A._turn
def _turn(agent, text, how, slot):
    t0 = time.time(); log({"ev": "turn_start", "t0": t0, "text": text}); r = _u(agent, text, how, slot); log({"ev": "turn_end", "t0": time.time(), "wall": time.time() - t0}); return r
A._turn = _turn
from streamlit.web import cli
sys.argv = ["streamlit", "run"] + sys.argv[1:]
sys.exit(cli.main())
