"""Cloud providers with the user's own API key (round 2026-12-02, task C5; decisions D7-D10).

Behind the optional extra ``[cloud]`` (D9): ``uv pip install -e ".[cloud]"`` installs the official SDKs ``anthropic``
and ``openai``. Without it, choosing a cloud provider gives the plain-language error ``not_installed`` and everything
else in SPADE works as before. Google Gemini is reached through Google's documented OpenAI-compatible endpoint
(``https://generativelanguage.googleapis.com/v1beta/openai/``, "still in beta" per Google), with the ``openai`` SDK.

What every provider here does:

- translates the assistant's messages and tools (Ollama format) to the provider's API, and its answer back to
  ``core.llm.Reply`` through ``core.llm.parse_reply`` (so invalid tool arguments are handled exactly as with Ollama);
- passes the key **explicitly** to the SDK, never letting it look for credentials of its own (the Anthropic SDK would
  otherwise also try ``ANTHROPIC_AUTH_TOKEN`` and OAuth profiles on disk: D8 forbids reusing account tokens), and
  passes the base URL explicitly (an ``*_BASE_URL`` variable in the environment does not redirect the traffic);
- turns off the SDK's own retries (``max_retries=0``): a failure reaches the user once, in plain words;
- maps errors to ``ProviderError`` (``base.ERROR_KINDS``), with the key removed from any detail.

What they do not do: send a seed or a temperature (the current cloud models do not take them, so cloud answers are
not reproducible, unlike the local model at temperature 0 with a fixed seed), stream, or send any file: the messages
are the chat text, the tools' results (configurations, simulated results, SPADE's documentation) and SPADE's prompt
(D10).
"""

from __future__ import annotations

import json
import time

from driveflow.assistant.core import llm
from driveflow.assistant.providers import keys as K
from driveflow.assistant.providers.base import ProviderError

MAX_OUTPUT_TOKENS = 4096
ANTHROPIC_BASE_URL = "https://api.anthropic.com"
OPENAI_BASE_URL = "https://api.openai.com/v1"


# ------------------------------------------------------------------------------------------------- errors
def map_error(exc: BaseException, provider: str, *, key: str | None, model: str, timeout: float, env: str) -> ProviderError:
    """An SDK exception (or any exception) as a ProviderError. Duck-typed on the SDKs' attributes, so it works the same
    for both SDKs and is testable without them."""
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    text = (json.dumps(body, default=str) if body is not None else str(exc)).lower()
    fmt = {"secret": key, "model": model, "timeout": timeout, "env": env, "detail": str(getattr(exc, "message", "") or exc)}
    if "Timeout" in name:
        kind = "timeout"
    elif "Connection" in name:
        kind = "network"
    elif status in (401, 403):
        kind = "auth"
    elif status == 402 or any(w in text for w in ("insufficient_quota", "credit balance", "billing", "spend limit", "quota")):
        kind = "quota"
    elif status == 404:
        kind = "model_not_found"
    elif status == 429:
        kind = "rate_limit"
    elif isinstance(status, int) and status >= 500:
        kind = "server"
    elif status in (400, 422):
        kind = "model_not_found" if "model" in text and ("not found" in text or "does not exist" in text or "invalid model" in text) else "bad_request"
    else:
        kind = "bad_response"
    return ProviderError(kind, provider, **fmt)


# ------------------------------------------------------------------------------------------------- translation
def _args_obj(arguments) -> dict:
    if isinstance(arguments, dict):
        return arguments
    if isinstance(arguments, str):
        try:
            v = json.loads(arguments) if arguments.strip() else {}
            return v if isinstance(v, dict) else {"_raw": arguments}
        except json.JSONDecodeError:
            return {"_raw": arguments}
    return {}


def _with_ids(messages: list) -> list:
    """Give every tool call an id and every tool message the id of the call it answers (in order). The assistant's
    messages carry no ids (Ollama does not need them); the cloud APIs do."""
    out, pending = [], []
    for i, m in enumerate(messages):
        m = dict(m)
        if m.get("role") == "assistant" and m.get("tool_calls"):
            calls = []
            for j, c in enumerate(m["tool_calls"]):
                cid = f"call_{i}_{j}"
                calls.append({"id": cid, "name": (c.get("function") or {}).get("name", ""), "arguments": (c.get("function") or {}).get("arguments")})
                pending.append(cid)
            m["_calls"] = calls
        elif m.get("role") == "tool":
            m["_id"] = pending.pop(0) if pending else f"call_orphan_{i}"
        out.append(m)
    return out


def to_anthropic(messages: list, tools: list) -> dict:
    """Messages API request (system, messages, tools). The first system message is the system prompt; later system
    messages (the harness's notes) go as user text marked as SPADE's, after any tool results of that user turn."""
    system, conv = [], []

    def user_block(block):
        if conv and conv[-1]["role"] == "user":
            conv[-1]["content"].append(block)
        else:
            conv.append({"role": "user", "content": [block]})

    for m in _with_ids(messages):
        role, content = m.get("role"), m.get("content") or ""
        if role == "system":
            if not conv:
                system.append(content)
            else:
                user_block({"type": "text", "text": f"[SPADE note] {content}"})
        elif role == "user":
            user_block({"type": "text", "text": content})
        elif role == "tool":
            block = {"type": "tool_result", "tool_use_id": m["_id"], "content": content}
            if conv and conv[-1]["role"] == "user":  # tool results first in a user turn
                c = conv[-1]["content"]
                c.insert(sum(1 for b in c if b.get("type") == "tool_result"), block)
            else:
                conv.append({"role": "user", "content": [block]})
        elif role == "assistant":
            blocks = [{"type": "text", "text": content}] if content else []
            blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": _args_obj(c["arguments"])} for c in m.get("_calls", [])]
            conv.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "(no text)"}]})
    req = {"system": "\n\n".join(system), "messages": conv}
    if tools:
        req["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description", ""), "input_schema": t["function"]["parameters"]}
                        for t in tools]
    return req


def from_anthropic(data: dict, latency: float) -> llm.Reply:
    text, calls = [], []
    for b in data.get("content") or []:
        if b.get("type") == "text":
            text.append(b.get("text") or "")
        elif b.get("type") == "tool_use":
            calls.append({"id": b.get("id"), "function": {"name": b.get("name"), "arguments": b.get("input")}})
    usage = data.get("usage") or {}
    msg = {"role": "assistant", "content": "".join(text)}
    if calls:
        msg["tool_calls"] = calls
    return llm.parse_reply({"model": data.get("model"), "message": msg, "prompt_eval_count": usage.get("input_tokens"),
                            "eval_count": usage.get("output_tokens"), "stop_reason": data.get("stop_reason")}, latency)


def to_openai(messages: list, tools: list) -> dict:
    """Chat Completions request (OpenAI, Gemini's compatible endpoint, OpenRouter, LM Studio, vLLM)."""
    conv = []
    for m in _with_ids(messages):
        role, content = m.get("role"), m.get("content") or ""
        if role in ("system", "user"):
            conv.append({"role": role, "content": content})
        elif role == "tool":
            conv.append({"role": "tool", "tool_call_id": m["_id"], "content": content})
        elif role == "assistant":
            # AI-N54 (2026-12-06): content may be null only next to tool_calls; an empty reply without calls goes as ""
            # (Chat Completions and Ollama's /v1 refuse it with 400 "invalid message content type: <nil>")
            out = {"role": "assistant", "content": content or (None if m.get("_calls") else "")}
            if m.get("_calls"):
                out["tool_calls"] = [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(_args_obj(c["arguments"]))}}
                                     for c in m["_calls"]]
            conv.append(out)
    req = {"messages": conv}
    if tools:
        req["tools"] = tools  # the assistant's tool format is already OpenAI's function format
    return req


def from_openai(data: dict, latency: float) -> llm.Reply:
    choices = data.get("choices") or []
    if not choices:
        raise llm.LLMResponseError(f"no choices in the answer: {json.dumps(data)[:200]}")
    m = choices[0].get("message") or {}
    calls = [{"id": c.get("id"), "function": {"name": (c.get("function") or {}).get("name"), "arguments": (c.get("function") or {}).get("arguments")}}
             for c in m.get("tool_calls") or []]
    msg = {"role": "assistant", "content": m.get("content") or ""}
    if calls:
        msg["tool_calls"] = calls
    usage = data.get("usage") or {}
    return llm.parse_reply({"model": data.get("model"), "message": msg, "prompt_eval_count": usage.get("prompt_tokens"),
                            "eval_count": usage.get("completion_tokens"), "finish_reason": choices[0].get("finish_reason")}, latency)


# ------------------------------------------------------------------------------------------------- providers
class _CloudProvider:
    name = "cloud"
    is_cloud = True
    streaming = False
    sdk = ""

    def __init__(self, model: str, key: str | None, *, provider_cfg: dict | None = None, base_url: str | None = None, timeout_s: float | None = None):
        self.provider_cfg = provider_cfg or K.load_providers()["providers"][self.name]
        self.model = model
        self.__key = (lambda k: (lambda: k))(key)  # a closure: the key is not in the object's attributes (C6)
        self.base_url = base_url or self.provider_cfg.get("base_url")
        self.timeout_s = float(timeout_s or self.provider_cfg.get("timeout_s") or 180)
        self.env = " or ".join(self.provider_cfg.get("key_env") or []) or "the key variable"
        self.last_usage: dict = {}
        self.usage_total: dict = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}  # C7: tokens of the session

    def __repr__(self) -> str:  # never the key
        return f"{type(self).__name__}(model={self.model!r}, key={K.mask(self.__key())})"

    @property
    def key_masked(self) -> str:
        return K.mask(self.__key())

    def model_id(self) -> str:
        return f"{self.name}/{self.model}"

    def _key(self) -> str:
        if not self.__key():
            raise ProviderError("no_key", self.name, env=self.env)
        return self.__key()

    def _err(self, exc: BaseException) -> ProviderError:
        return map_error(exc, self.name, key=self.__key(), model=self.model, timeout=self.timeout_s, env=self.env)

    def _import(self):
        try:
            return __import__(self.sdk)
        except ImportError:
            raise ProviderError("not_installed", self.name) from None

    def _send(self, request: dict) -> dict:  # one HTTP call through the official SDK; tests replace it
        raise NotImplementedError

    def chat(self, messages: list, tools: list, *, seed: int = 0, think: bool | None = None) -> llm.Reply:
        """``seed`` and ``think`` are accepted for the loop's sake and not sent (see the module docstring)."""
        request = self._request(messages, tools)
        t0 = time.perf_counter()
        try:
            data = self._send(request)
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001 -- every SDK error becomes a plain, key-free message
            raise self._err(exc) from None
        try:
            reply = self._parse(data, time.perf_counter() - t0)
        except llm.LLMError as exc:
            raise ProviderError("bad_response", self.name, secret=self.__key(), detail=str(exc)) from None
        self.last_usage = {"prompt_tokens": reply.prompt_tokens, "completion_tokens": reply.completion_tokens}
        self.usage_total["calls"] += 1
        for k in ("prompt_tokens", "completion_tokens"):
            self.usage_total[k] += int(self.last_usage[k] or 0)
        return reply


class AnthropicProvider(_CloudProvider):
    name = "anthropic"
    sdk = "anthropic"

    def list_models(self) -> list[str]:
        """spade doctor --check-cloud: a call that uses no tokens."""
        anthropic = self._import()
        client = anthropic.Anthropic(api_key=self._key(), base_url=self.base_url or ANTHROPIC_BASE_URL, timeout=30, max_retries=0)
        try:
            return [m.id for m in client.models.list()]
        except Exception as exc:  # noqa: BLE001
            raise self._err(exc) from None

    def _request(self, messages, tools):
        return {"model": self.model, "max_tokens": MAX_OUTPUT_TOKENS, **to_anthropic(messages, tools)}

    def _parse(self, data, latency):
        return from_anthropic(data, latency)

    def _send(self, request: dict) -> dict:
        anthropic = self._import()
        client = anthropic.Anthropic(api_key=self._key(), base_url=self.base_url or ANTHROPIC_BASE_URL, timeout=self.timeout_s, max_retries=0)
        req = dict(request)
        if not req.get("system"):
            req.pop("system", None)
        return client.messages.create(**req).to_dict()


class OpenAIProvider(_CloudProvider):
    name = "openai"
    sdk = "openai"
    default_base_url = OPENAI_BASE_URL

    def _request(self, messages, tools):
        return {"model": self.model, **to_openai(messages, tools)}

    def _parse(self, data, latency):
        return from_openai(data, latency)

    def list_models(self) -> list[str]:
        """spade doctor --check-cloud: a call that uses no tokens."""
        openai = self._import()
        client = openai.OpenAI(api_key=self._key(), base_url=self.base_url or self.default_base_url, timeout=30, max_retries=0)
        try:
            return [m.id for m in client.models.list()]
        except Exception as exc:  # noqa: BLE001
            raise self._err(exc) from None

    def _send(self, request: dict) -> dict:
        openai = self._import()
        base = self.base_url or self.default_base_url
        if not base:
            raise ProviderError("bad_request", self.name, detail="no base URL: set the endpoint's URL in the page or in configs/assistant.yaml")
        client = openai.OpenAI(api_key=self._key(), base_url=base, timeout=self.timeout_s, max_retries=0)
        return client.chat.completions.create(**request).to_dict()


class GeminiProvider(OpenAIProvider):
    """Google's OpenAI-compatible endpoint with the user's Gemini API key (the URL is in the providers file)."""

    name = "gemini"
    default_base_url = None


class OpenAICompatibleProvider(OpenAIProvider):
    """OpenRouter, LM Studio, vLLM… : the user gives the base URL; a local server may need no key."""

    name = "openai_compatible"
    default_base_url = None

    def _key(self) -> str:
        try:
            return super()._key()
        except ProviderError:
            return "not-needed"  # a local server without a key; the SDK insists on a non-empty string


CLOUD_PROVIDERS = {c.name: c for c in (AnthropicProvider, OpenAIProvider, GeminiProvider, OpenAICompatibleProvider)}


def make(provider: str, model: str | None, *, session_key: str | None = None, base_url: str | None = None, providers_cfg: dict | None = None):
    """A cloud provider for the page / benchmark. The key: environment first, then the one typed in the page (C6)."""
    cfg = (providers_cfg or K.load_providers())["providers"][provider]
    key, _ = K.resolve_key(cfg, session_key)
    return CLOUD_PROVIDERS[provider](model or cfg.get("default_model"), key, provider_cfg=cfg, base_url=base_url)


def estimate_cost(provider_cfg: dict, model: str, prompt_tokens: int | None, completion_tokens: int | None) -> dict | None:
    """USD from the providers file's prices (an ESTIMATE, with the date of the price). None when the price is unknown."""
    price = (provider_cfg.get("models") or {}).get(model)
    if not price or prompt_tokens is None or completion_tokens is None:
        return None
    usd = prompt_tokens / 1e6 * price["input_per_mtok"] + completion_tokens / 1e6 * price["output_per_mtok"]
    return {"usd": usd, "price_checked": provider_cfg.get("price_checked"), "estimate": True}
