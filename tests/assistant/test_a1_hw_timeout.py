"""Round 2026-12-02, task A1 (decisions D1, D2): the timeout per model call follows where Ollama reports the model
(GET /api/ps): 180 s on the GPU, 900 s on the CPU, partly on the CPU or unknown; without a GPU, doctor and the Assistant
page warn "CPU only: ~8–10 min per turn, assistant not recommended" with the time measured in docs/HARDWARE.md.

The /api/ps answers are cassettes recorded on 2026-12-02 (tests/assistant/cassettes/ollama_ps/: the system Ollama on
the RTX 5060 Ti, and a user `ollama serve` with the GPU hidden). No test talks to a real Ollama."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from driveflow import doctor
from driveflow.assistant import hardware
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm

ROOT = Path(__file__).resolve().parents[2]
PS = {k: json.loads((ROOT / "tests/assistant/cassettes/ollama_ps" / f"{k}.json").read_text(encoding="utf-8")) for k in ("gpu", "cpu")}
TAG = "qwen3.5:9b"


def _partial():
    d = json.loads(json.dumps(PS["gpu"]))
    d["models"][0]["size_vram"] = d["models"][0]["size"] // 2
    return d


@pytest.mark.parametrize("name,ps,placement,timeout", [
    ("gpu", PS["gpu"], "gpu", 180.0),
    ("cpu", PS["cpu"], "cpu", 900.0),
    ("partial", _partial(), "partial", 900.0),
    ("not loaded", {"models": []}, "unknown", 900.0),
    ("other model", {"models": [{"name": "other:1b", "size": 1, "size_vram": 1}]}, "unknown", 900.0),
    ("no sizes", {"models": [{"name": TAG}]}, "unknown", 900.0),
    ("garbage", {"oops": 1}, "unknown", 900.0),
    ("none", None, "unknown", 900.0),
])
def test_placement_and_timeout_from_api_ps(name, ps, placement, timeout):
    info = hardware.placement_from_ps(ps, TAG)
    assert info["placement"] == placement, name
    assert hardware.timeout_for(placement, load_config()) == timeout
    assert (hardware.warning_for(info) is not None) == (placement in ("cpu", "partial"))


def test_the_config_holds_the_two_timeouts_of_d1():
    cfg = load_config()
    assert cfg["timeout_s"] == 180 and cfg["timeout_s_cpu"] == 900


def test_the_cpu_warning_is_d2s_text_with_the_measured_time():
    text = hardware.cpu_only_detail()
    assert text.startswith("CPU only: ~8–10 min per turn, assistant not recommended")
    assert "8.3 min" in text and "10.6 min" in text and "docs/HARDWARE.md" in text


def test_the_measured_times_match_docs_hardware():
    doc = (ROOT / "docs/HARDWARE.md").read_text(encoding="utf-8")
    for where in ("gpu", "cpu"):
        for v in hardware.MEASURED_TURN_S[where].values():
            assert f"{v} s" in doc, (where, v)


class FakeOllama:
    """/api/version, /api/tags, /api/ps (a cassette, or 404) and /api/chat; records nothing but the path order."""

    def __init__(self, ps):
        outer, self.paths, self.ps = self, [], ps

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                outer.paths.append(self.path)
                if self.path == "/api/version":
                    self._send(200, {"version": "0.0.fake"})
                elif self.path == "/api/tags":
                    self._send(200, {"models": [{"name": TAG, "digest": load_config()["model"]["digest"]}]})
                elif self.path == "/api/ps" and outer.ps is not None:
                    self._send(200, outer.ps)
                else:
                    self._send(404, {"error": "404 page not found"})

            def do_POST(self):
                outer.paths.append(self.path)
                self.rfile.read(int(self.headers["Content-Length"]))
                self._send(200, {"model": TAG, "message": {"role": "assistant", "content": "ok"}, "done": True})

        self.server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.mark.parametrize("ps,placement,timeout", [(PS["gpu"], "gpu", 180.0), (PS["cpu"], "cpu", 900.0), (None, "unknown", 900.0)])
def test_the_client_asks_ollama_before_each_call_and_uses_the_matching_timeout(monkeypatch, ps, placement, timeout):
    fake = FakeOllama(ps)
    try:
        client = llm.OllamaClient(load_config(overrides={"base_url": fake.url}))
        seen = []
        real = client._request

        def spy(path, payload=None, timeout=None):
            if path == "/api/chat":
                seen.append(timeout)
            return real(path, payload, timeout)

        monkeypatch.setattr(client, "_request", spy)
        client.chat([{"role": "user", "content": "hi"}], [])
        assert seen == [timeout] and client.placement["placement"] == placement
        chat_at = fake.paths.index("/api/chat")
        assert "/api/ps" in fake.paths[:chat_at] and "/api/ps" in fake.paths[chat_at:]  # asked before the call and after it
    finally:
        fake.close()


@pytest.mark.parametrize("ps,status,needle", [
    (PS["gpu"], "OK", "GPU: the whole model is on the GPU; timeout per model call 180 s"),
    (PS["cpu"], "WARN", "CPU only: ~8–10 min per turn, assistant not recommended"),
    (_partial(), "WARN", "Model partially on CPU: assistant quality degrades significantly (AI-N48). Only 50% of the model"),
    (None, "OK", "unknown"),
])
def test_doctor_reports_the_placement_and_warns_without_a_gpu(ps, status, needle):
    fake = FakeOllama(ps)
    try:
        c = doctor.check_placement(fake.url, TAG, load_config(), load=False)
    finally:
        fake.close()
    assert c.name == "assistant hardware" and c.status == status and needle in c.detail
    assert c.data["timeout_s"] == (180.0 if ps is PS["gpu"] else 900.0)
    if ps is PS["cpu"]:
        assert "8.3 min" in c.detail and "docs/HARDWARE.md" in c.action


def test_doctor_loads_a_model_that_is_not_loaded_then_asks_again(monkeypatch):
    calls = []
    answers = iter([hardware.placement_from_ps({"models": []}, TAG), hardware.placement_from_ps(PS["cpu"], TAG)])
    monkeypatch.setattr(hardware, "query_placement", lambda base, tag, timeout=5.0: next(answers))
    monkeypatch.setattr(doctor, "_load_model", lambda base, tag, timeout: calls.append(tag))
    c = doctor.check_placement("http://127.0.0.1:9", TAG, load_config())
    assert calls == [TAG] and c.status == "WARN" and c.data["placement"] == "cpu"


@pytest.mark.parametrize("ps,warn,caption", [
    (PS["gpu"], None, "Model on: GPU · timeout per model call 180 s"),
    (PS["cpu"], "CPU only: ~8–10 min per turn, assistant not recommended", "Model on: CPU only · timeout per model call 900 s"),
    ({"models": []}, None, "Model on: unknown · timeout per model call 900 s (known after the first question)"),
])
def test_the_assistant_page_shows_the_placement_and_d2s_warning(ps, warn, caption):
    from driveflow.viz.views import assistant as page

    client = llm.OllamaClient(load_config())
    client.placement = hardware.placement_from_ps(ps, TAG)
    w, cap = page.placement_notice(client)
    assert cap == caption
    assert (w is None) if warn is None else w.startswith(warn)
    assert page.placement_notice(llm.ReplayClient({"format": llm.CASSETTE_FORMAT, "exchanges": []})) == (None, None)
