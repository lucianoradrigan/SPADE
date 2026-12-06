"""AI-N54 (found in T5, β11-local-proxy, 2026-12-06): after the model answered with an empty message (no text, no tool
calls), the next Chat Completions request carried {"role": "assistant", "content": null} without tool_calls. Ollama's
/v1 endpoint refused it with HTTP 400 "invalid message content type: <nil>" (OpenAI's API requires content unless
tool_calls are given), and the conversation could not go on in cloud mode with an OpenAI-compatible provider."""

from driveflow.assistant.providers import cloud


def _conv(messages):
    return cloud.to_openai(messages, [])["messages"]


def test_an_empty_assistant_reply_without_calls_is_an_empty_string():
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}, {"role": "assistant", "content": ""},
            {"role": "user", "content": "yes, propose it"}]
    out = _conv(msgs)
    a = [m for m in out if m["role"] == "assistant"]
    assert a == [{"role": "assistant", "content": ""}]
    assert all(m.get("content") is not None or m.get("tool_calls") for m in out)


def test_content_stays_null_only_next_to_tool_calls():
    msgs = [{"role": "user", "content": "go"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "validate_draft", "arguments": {}}}]},
            {"role": "tool", "content": "{}"}]
    a = [m for m in _conv(msgs) if m["role"] == "assistant"][0]
    assert a["content"] is None and a["tool_calls"][0]["function"]["name"] == "validate_draft"


def test_text_is_unchanged():
    a = [m for m in _conv([{"role": "user", "content": "q"}, {"role": "assistant", "content": "an answer"}]) if m["role"] == "assistant"][0]
    assert a == {"role": "assistant", "content": "an answer"}
