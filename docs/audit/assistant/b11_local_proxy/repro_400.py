"""Reproduce the HTTP 400 seen in T5: the same three user turns through OpenAICompatibleProvider -> a logging proxy ->
the local Ollama /v1. Logs the request and the error body of any non-200 answer. No key (a fake one), no cost."""
import http.client
import http.server
import json
import os
import socketserver
import sys
import tempfile
import threading

B = "/mnt/datos/spade/r1205/b11"
os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix="t5_repro_ws_", dir=B)
os.environ["OPENAI_COMPATIBLE_API_KEY"] = "sk-test-FAKE-repro000000000000000000"
ERRS = []


class P(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        c = http.client.HTTPConnection("127.0.0.1", 11434, timeout=900)
        c.request("POST", self.path, body=body, headers={"Content-Type": "application/json"})
        r = c.getresponse(); data = r.read()
        if r.status != 200:
            req = json.loads(body)
            ERRS.append({"status": r.status, "error": data.decode(errors="replace")[:1000],
                         "roles": [(m.get("role"), bool(m.get("tool_calls")), m.get("tool_call_id"), type(m.get("content")).__name__, len(str(m.get("content") or ""))) for m in req["messages"]]})
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), P)
threading.Thread(target=srv.serve_forever, daemon=True).start()
from driveflow.assistant.cli import build_agent
from driveflow.assistant.config import load_config
from driveflow.assistant.providers import cloud

prov = cloud.make("openai_compatible", "qwen3.5:9b", base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1")
a = build_agent(client=prov, config=load_config())
out = []
for text in ["Run the standard DC motor with a PI controller at 120 rad/s for 0.3 s", "yes, propose it",
             "I want the DC motor's speed overshoot below 4 %; tune the PI", "yes, propose it"]:
    try:
        r = a.user_turn(text)
        out.append({"user": text, "stopped": r.stopped, "text": (r.text or "")[:200], "proposal": a.state.proposal is not None})
    except Exception as exc:  # noqa: BLE001
        out.append({"user": text, "exception": f"{type(exc).__name__}: {exc}"[:400]})
    print(json.dumps(out[-1])[:400], flush=True)
print(json.dumps({"errors": ERRS}, indent=1)[:6000])
