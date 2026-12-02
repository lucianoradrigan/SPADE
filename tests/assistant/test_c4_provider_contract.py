"""C4 (round 2026-12-02): the LLMProvider interface. Ollama (the default, unchanged) and Replay carry the same scenario
through the same path: the same allowed tool calls, the invented number refused by the ledger, no number in the answer
outside the ledger. No network (a fake Ollama on loopback), no LLM."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from driveflow.assistant import providers
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
from tests.assistant import provider_contract as pc


class FakeOllama:
    def __init__(self, replies):
        outer, self.replies, self.requests = self, list(replies), []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, obj):
                body = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                cfg = load_config()["model"]
                self._send({"version": "0.0.fake"} if self.path == "/api/version" else
                           {"models": [{"name": cfg["tag"], "digest": cfg["digest"]}]} if self.path == "/api/tags" else {"models": []})

            def do_POST(self):
                outer.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self._send(outer.replies.pop(0))

        self.server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_ollama_provider_is_the_default_and_unchanged():
    from driveflow.assistant.cli import build_agent

    agent = build_agent(config=load_config())
    assert isinstance(agent.client, providers.OllamaProvider) and isinstance(agent.client, llm.OllamaClient)
    assert agent.client.name == "ollama" and agent.client.is_cloud is False
    assert isinstance(agent.client, providers.LLMProvider)
    assert providers.OllamaProvider.chat is llm.OllamaClient.chat  # no behaviour of its own


def test_contract_ollama():
    fake = FakeOllama([pc.ollama_reply(t, c) for t, c in pc.TURNS])
    try:
        p = providers.OllamaProvider(load_config(overrides={"base_url": fake.url}))
        agent, res = pc.run(p)
    finally:
        fake.close()
    pc.check(agent, res)
    assert all(r["options"]["temperature"] == 0 and "seed" in r["options"] for r in fake.requests)


def test_contract_replay():
    cassette = {"format": llm.CASSETTE_FORMAT, "exchanges": [{"request": {"messages": [], "tools": [], "seed": 0}, "reply": pc.ollama_reply(t, c)}
                                                            for t, c in pc.TURNS]}
    p = providers.ReplayProvider(cassette, strict=False)
    assert p.name == "replay" and isinstance(p, providers.LLMProvider)
    pc.check(*pc.run(p))


def test_provider_errors_are_plain_and_never_carry_the_key():
    key = "sk-proj-" + "x" * 40
    e = providers.ProviderError("bad_request", "openai", secret=key, detail=f"invalid header Authorization: Bearer {key}")
    assert key not in str(e) and "x" * 20 not in str(e) and str(e).startswith("openai: the provider refused the request")
    assert isinstance(e, llm.RuntimeUnavailable)  # the loop ends the turn as "unavailable"; nothing crashes
    for kind in providers.ERROR_KINDS:
        assert str(providers.ProviderError(kind, "x", env="X_API_KEY", model="m", timeout=10, detail="d"))


def test_a_provider_error_ends_the_turn_as_unavailable():
    from driveflow.assistant.cli import build_agent, unavailable_message

    class Down:
        name, is_cloud, streaming = "openai", True, False

        def chat(self, *a, **k):
            raise providers.ProviderError("rate_limit", "openai")

        def model_id(self):
            return "openai/x"

    agent = build_agent(client=Down(), config=load_config())
    with pytest.raises(llm.RuntimeUnavailable) as exc:
        agent.user_turn("hola")
    msg = unavailable_message(exc.value, load_config())
    assert msg == "Assistant unavailable: openai: the provider's rate limit was reached; wait a minute and try again." and "ollama" not in msg
