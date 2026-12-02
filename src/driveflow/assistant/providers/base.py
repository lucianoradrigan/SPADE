"""The provider interface (round 2026-12-02, task C4).

The assistant's loop (``core.loop.Agent``) talks to a provider with one call::

    reply = provider.chat(messages, tools, seed=seed, think=None)

- ``messages`` and ``tools`` are in the assistant's own format, which is Ollama's chat format (role / content /
  tool_calls / tool_name; tools as ``{"type": "function", "function": {name, description, parameters}}``). A cloud
  provider translates them to its API and its answer back; the loop never sees the difference.
- ``reply`` is ``core.llm.Reply``: the text, the tool calls (invalid arguments are kept as errors for the loop to hand
  back, F1.3), ``prompt_tokens`` / ``completion_tokens`` as the provider reports them (None when it does not), latency.
- Errors are normalized to :class:`ProviderError` with a ``kind`` (``ERROR_KINDS``) and a plain-language message that
  never contains the key. ``ProviderError`` is a ``core.llm.RuntimeUnavailable``, so the loop ends the turn with the
  "unavailable" state and the page shows the message: the assistant does not crash.
- ``streaming``: whether the provider streams. None of SPADE's providers does: the page's word-by-word display is
  visual only, as it is with Ollama (F1.10).

Nothing here changes the tools, their policies, the confirmation, the cards, the ledger or the safety texts.
"""

from __future__ import annotations

import re
from typing import Protocol, runtime_checkable

from driveflow.assistant.core import llm

#: Normalized error kinds, each with the sentence the user reads (no key, no provider stack trace).
ERROR_KINDS = {
    "no_key": "no API key: set {env} in the environment, or type a key in the page (kept in memory for this session only)",
    "auth": "the API key was rejected (invalid, revoked, or not allowed for this model)",
    "quota": "the account has no credit or reached its spending limit; check the billing page of the provider",
    "rate_limit": "the provider's rate limit was reached; wait a minute and try again",
    "model_not_found": "the model {model!r} does not exist or this key cannot use it; choose another model",
    "network": "no connection to the provider (network down, proxy, or the service is unreachable)",
    "timeout": "the provider did not answer within {timeout:.0f} s",
    "server": "the provider had an internal error; try again later",
    "bad_request": "the provider refused the request ({detail})",
    "not_installed": "the cloud providers need the optional extra: uv pip install -e \".[cloud]\" (then restart spade gui)",
    "bad_response": "the provider's answer could not be read ({detail})",
}

_KEY_SHAPES = (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}"),
               re.compile(r"hf_[A-Za-z0-9]{12,}"))


def redact(text: str, *secrets: str | None) -> str:
    """Remove the given secrets and anything shaped like an API key from a text (C6)."""
    out = str(text)
    for s in secrets:
        if s and len(s) >= 4:
            out = out.replace(s, "<key>")
    for rx in _KEY_SHAPES:
        out = rx.sub("<key>", out)
    return out


class ProviderError(llm.RuntimeUnavailable):
    """A provider failed. ``kind`` is one of ERROR_KINDS; ``str(e)`` is the plain-language sentence, key-free."""

    def __init__(self, kind: str, provider: str, *, secret: str | None = None, **fmt):
        self.kind, self.provider = kind, provider
        fmt = {"env": "the provider's key variable", "model": "?", "timeout": 0.0, "detail": "", **fmt}
        fmt["detail"] = redact(str(fmt["detail"]), secret)[:200]
        super().__init__(f"{provider}: " + ERROR_KINDS[kind].format(**fmt))


@runtime_checkable
class LLMProvider(Protocol):
    name: str          # "ollama", "replay", "anthropic", "openai", "gemini", "openai_compatible"
    is_cloud: bool     # True: messages leave this computer (cloud mode, C7)
    streaming: bool

    def chat(self, messages: list, tools: list, *, seed: int = 0, think: bool | None = None) -> llm.Reply: ...

    def model_id(self) -> str: ...


class OllamaProvider(llm.OllamaClient):
    """The local model through Ollama: the default (D7). Exactly ``core.llm.OllamaClient``; only labelled."""

    name = "ollama"
    is_cloud = False
    streaming = False


class ReplayProvider(llm.ReplayClient):
    """Recorded cassettes, for tests: exactly ``core.llm.ReplayClient``; only labelled."""

    name = "replay"
    is_cloud = False
    streaming = False
