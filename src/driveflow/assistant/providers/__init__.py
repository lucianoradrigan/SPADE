"""Language-model providers of the assistant (round 2026-12-02, tasks C4-C6; decisions D7-D11 of Luciano).

One interface, :class:`LLMProvider` (``base.py``), for everything the assistant's loop uses: chat with tools in the
assistant's message format, token counts on each reply, and normalized errors. Every provider goes through the same
path: the tools, their policies, the confirmation, the cards, the evidence ledger, ``numbers.py`` and the safety texts
do not know which provider answered.

- ``OllamaProvider``: the local model (the DEFAULT, D7); it is ``core.llm.OllamaClient`` unchanged.
- ``ReplayProvider``: recorded cassettes (tests).
- Cloud providers with the user's own API key (C5, extra ``[cloud]``): ``AnthropicProvider``, ``OpenAIProvider``,
  ``GeminiProvider``, ``OpenAICompatibleProvider`` (``cloud.py``).
"""

from driveflow.assistant.providers.base import (  # noqa: F401
    ERROR_KINDS,
    LLMProvider,
    OllamaProvider,
    ProviderError,
    ReplayProvider,
    redact,
)
