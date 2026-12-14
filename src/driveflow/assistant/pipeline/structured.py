"""Structured (JSON) model calls for the pipeline engine (PLAN_V040 D5: no new dependency).

- A client with ``chat_json`` (``core.llm.OllamaClient``) gets the JSON schema as Ollama's ``format``: the runtime
  constrains the output to it. No thinking, no tools.
- Any other client (cloud providers, cassettes) gets the schema in the prompt and a plain ``chat`` call, without tools
  and without thinking; the caller validates the answer and retries once (``DESIGN_pipeline.md`` §3).
"""

from __future__ import annotations

import json


def ask(client, messages: list, schema: dict, *, seed: int = 0) -> str:
    fn = getattr(client, "chat_json", None)
    if fn is not None:
        return fn(messages, schema, seed=seed)
    msgs = list(messages)
    msgs[-1] = {**msgs[-1], "content": msgs[-1]["content"] + "\n\nAnswer with one JSON object matching this schema, nothing else:\n"
                + json.dumps(schema)}
    reply = client.chat(msgs, [], seed=seed, think=False)
    text = (reply.text or "").strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[-1].rsplit("```", 1)[0]
    return text


def write(client, messages: list, *, seed: int = 0) -> str:
    """A plain text call without tools and without thinking (the writer, B5)."""
    return client.chat(messages, [], seed=seed, think=False).text or ""
