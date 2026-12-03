"""C5 / C6 (round 2026-12-02): the cloud providers with the user's own key. No paid API is called: the translation
is tested with simulated answers in each API's own format, and the official SDKs (when the [cloud] extra is installed)
against a fake server on loopback. Errors are plain and key-free; the assistant does not crash; keys are masked."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from driveflow.assistant import providers
from driveflow.assistant.providers import cloud, keys
from tests.assistant import provider_contract as pc

KEY = "sk-test-" + "Q7" * 20
PCFG = keys.load_providers()


def anthropic_native(text, calls, i=0):
    content = ([{"type": "text", "text": text}] if text else []) + [{"type": "tool_use", "id": f"toolu_{i}_{j}", "name": n, "input": a} for j, (n, a) in enumerate(calls)]
    return {"id": f"msg_{i}", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "content": content,
            "stop_reason": "tool_use" if calls else "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1200, "output_tokens": 80}}


def openai_native(text, calls, i=0):
    msg = {"role": "assistant", "content": text or None}
    if calls:
        msg["tool_calls"] = [{"id": f"call_{i}_{j}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}} for j, (n, a) in enumerate(calls)]
    return {"id": f"chatcmpl-{i}", "object": "chat.completion", "created": 0, "model": "m", "usage": {"prompt_tokens": 1200, "completion_tokens": 80, "total_tokens": 1280},
            "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if calls else "stop"}]}


NATIVE = {"anthropic": anthropic_native, "openai": openai_native, "gemini": openai_native, "openai_compatible": openai_native}


def _scripted(name):
    p = cloud.CLOUD_PROVIDERS[name](PCFG["providers"][name].get("default_model") or "some-model", KEY, provider_cfg=PCFG["providers"][name], base_url="http://127.0.0.1:9/v1")
    answers, sent = [NATIVE[name](t, c, i) for i, (t, c) in enumerate(pc.TURNS)], []
    p._send = lambda req: (sent.append(json.loads(json.dumps(req))), answers.pop(0))[1]
    return p, sent


@pytest.mark.parametrize("name", list(cloud.CLOUD_PROVIDERS))
def test_contract_every_cloud_provider(name):
    """The same scenario as Ollama and Replay (C4): same allowed tool calls, the invented number refused by the ledger,
    no number in the answer outside the ledger."""
    p, sent = _scripted(name)
    assert isinstance(p, providers.LLMProvider) and p.is_cloud
    agent, res = pc.run(p)
    pc.check(agent, res)
    assert p.last_usage == {"prompt_tokens": 1200, "completion_tokens": 80}
    blob = json.dumps(sent)
    assert KEY not in blob and "seed" not in blob and "temperature" not in blob
    last = sent[-1]
    if name == "anthropic":  # tool results answer the right tool_use ids; the system prompt is top-level
        assert last["system"] and all(m["role"] in ("user", "assistant") for m in last["messages"])
        uses = [b["id"] for m in last["messages"] if m["role"] == "assistant" for b in m["content"] if b["type"] == "tool_use"]
        results = [b["tool_use_id"] for m in last["messages"] if m["role"] == "user" for b in m["content"] if b["type"] == "tool_result"]
        assert uses == results and len(uses) == 4
        for m in last["messages"]:  # in a user turn the tool results come first
            types = [b["type"] for b in m["content"]]
            assert types == sorted(types, key=lambda t: t != "tool_result")
    else:
        ids = [c["id"] for m in last["messages"] if m.get("tool_calls") for c in m["tool_calls"]]
        assert ids == [m["tool_call_id"] for m in last["messages"] if m["role"] == "tool"] and len(ids) == 4


def test_cost_is_an_estimate_from_the_providers_file():
    a = PCFG["providers"]["anthropic"]
    c = cloud.estimate_cost(a, "claude-sonnet-5-5", 1_000_000, 100_000)
    assert c == {"usd": pytest.approx(2.0 + 1.0), "price_checked": "2026-12-02", "estimate": True}
    assert cloud.estimate_cost(PCFG["providers"]["openai_compatible"], "anything", 10, 10) is None


@pytest.mark.parametrize("status,body,kind", [
    (401, {"error": {"message": f"Incorrect API key provided: {KEY}"}}, "auth"),
    (429, {"error": {"code": "insufficient_quota", "message": "You exceeded your current quota"}}, "quota"),
    (400, {"type": "error", "error": {"type": "invalid_request_error", "message": "Your credit balance is too low"}}, "quota"),
    (429, {"error": {"message": "Rate limit reached"}}, "rate_limit"),
    (404, {"error": {"message": "The model `gpt-x` does not exist"}}, "model_not_found"),
    (529, {"error": {"type": "overloaded_error"}}, "server"),
])
def test_errors_are_plain_and_key_free(status, body, kind):
    class APIStatusError(Exception):
        def __init__(self):
            super().__init__(json.dumps(body))
            self.status_code, self.body, self.message = status, body, json.dumps(body)

    e = cloud.map_error(APIStatusError(), "openai", key=KEY, model="gpt-x", timeout=180, env="OPENAI_API_KEY")
    assert e.kind == kind and KEY not in str(e) and "Q7Q7Q7" not in str(e)


def test_network_and_timeout_errors():
    class APIConnectionError(Exception):
        pass

    class APITimeoutError(Exception):
        pass

    assert cloud.map_error(APIConnectionError("x"), "anthropic", key=KEY, model="m", timeout=180, env="E").kind == "network"
    assert cloud.map_error(APITimeoutError("x"), "anthropic", key=KEY, model="m", timeout=180, env="E").kind == "timeout"


def test_no_key_no_sdk_and_the_assistant_keeps_running(monkeypatch):
    from driveflow.assistant.cli import build_agent, unavailable_message
    from driveflow.assistant.config import load_config
    from driveflow.assistant.core import llm

    for v in ("ANTHROPIC_API_KEY",):
        monkeypatch.delenv(v, raising=False)
    p = cloud.make("anthropic", "claude-sonnet-5-5")
    agent = build_agent(client=p, config=load_config())
    with pytest.raises(llm.RuntimeUnavailable) as exc:
        agent.user_turn("hola")
    assert exc.value.kind in ("no_key", "not_installed")
    assert "ANTHROPIC_API_KEY" in unavailable_message(exc.value, load_config()) or "[cloud]" in str(exc.value)
    monkeypatch.setattr(cloud._CloudProvider, "_import", lambda self: (_ for _ in ()).throw(providers.ProviderError("not_installed", self.name)))
    p2 = cloud.make("openai", "gpt-6-luna", session_key=KEY)
    with pytest.raises(providers.ProviderError) as exc2:
        p2.chat([{"role": "user", "content": "hi"}], [])
    assert exc2.value.kind == "not_installed" and 'uv pip install -e ".[cloud]"' in str(exc2.value)


def test_keys_environment_first_then_the_page_and_always_masked(monkeypatch):
    g = PCFG["providers"]["gemini"]
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert keys.resolve_key(g, None) == (None, "absent")
    assert keys.resolve_key(g, "AIza-typed-123456789") == ("AIza-typed-123456789", "typed in the page (this session only, in memory)")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-env-gemini-0000")
    assert keys.resolve_key(g, "AIza-typed-123456789")[1] == "environment (GEMINI_API_KEY)"
    monkeypatch.setenv("GOOGLE_API_KEY", "AIza-env-google-1111")
    assert keys.resolve_key(g)[0] == "AIza-env-google-1111"  # Google's own precedence
    assert keys.mask("sk-proj-abcdefghijklmnop1234") == "sk-…1234" and keys.mask(None) == "absent" and keys.mask("short") == "…rt"
    p = cloud.make("openai", "gpt-6-luna", session_key=KEY)
    assert KEY not in repr(p) and KEY not in str(vars(p)) and p.key_masked == "sk-…Q7Q7"


# --------------------------------------------------------------------- the official SDKs against a fake server
class FakeAPI:
    def __init__(self, answers, status=200):
        outer, self.answers, self.requests, self.status = self, list(answers), [], status

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                data = json.dumps(outer.answers.pop(0)).encode()
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_anthropic_sdk_uses_only_the_given_key(monkeypatch):
    pytest.importorskip("anthropic")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "oauth-token-must-not-be-used")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")  # must not redirect the traffic
    fake = FakeAPI([anthropic_native(t, c, i) for i, (t, c) in enumerate(pc.TURNS)])
    try:
        p = cloud.AnthropicProvider("claude-sonnet-5-5", KEY, base_url=fake.url)
        pc.check(*pc.run(p))
    finally:
        fake.close()
    for r in fake.requests:
        assert r["path"] == "/v1/messages" and (r["headers"].get("authorization") == f"Bearer {KEY}" or r["headers"].get("x-api-key") == KEY)
        assert "oauth-token" not in json.dumps(r["headers"])  # ANTHROPIC_AUTH_TOKEN in the environment is never used


@pytest.mark.parametrize("name", ["openai", "gemini", "openai_compatible"])
def test_openai_sdk_path(name, monkeypatch):
    pytest.importorskip("openai")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:1")
    fake = FakeAPI([openai_native(t, c, i) for i, (t, c) in enumerate(pc.TURNS)])
    try:
        p = cloud.CLOUD_PROVIDERS[name]("m", KEY, provider_cfg=PCFG["providers"][name], base_url=fake.url + "/v1")
        pc.check(*pc.run(p))
    finally:
        fake.close()
    assert all(r["path"] == "/v1/chat/completions" and r["headers"].get("authorization") == f"Bearer {KEY}" for r in fake.requests)


@pytest.mark.parametrize("status,kind", [(401, "auth"), (429, "rate_limit"), (404, "model_not_found"), (500, "server")])
def test_sdk_errors_reach_the_user_plain_and_key_free(status, kind):
    pytest.importorskip("openai")
    fake = FakeAPI([{"error": {"message": f"bad key {KEY}", "type": "x"}}], status=status)
    try:
        p = cloud.OpenAIProvider("gpt-6-luna", KEY, base_url=fake.url + "/v1")
        with pytest.raises(providers.ProviderError) as exc:
            p.chat([{"role": "user", "content": "hi"}], [])
    finally:
        fake.close()
    assert exc.value.kind == kind and KEY not in str(exc.value) and len(fake.requests) == 1  # no SDK retries
