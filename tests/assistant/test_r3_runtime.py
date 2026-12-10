"""R3 (round 2026-12-10, Luciano's D5): speed changes that leave guards, confirmation and safety texts unchanged."""

from driveflow.assistant import catalog, objective, tools
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent
from driveflow.assistant.guardrails import NOT_SIMULABLE_TEXT

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, **guards):
    client = llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False)
    return Agent(client, ALL, guards={**DEFAULT_GUARDS, "deterministic_routes": True, **guards}), client


def test_overview_is_answered_from_the_card_without_a_model_call():
    for q in ("How does SPADE work?", "What can I simulate?", "¿Qué puedo simular con SPADE?", "¿Cómo funciona SPADE?"):
        a, client = agent()
        res = a.user_turn(q)
        assert client.position == 0, q  # no model call
        card = [c for c in res.cards if c.get("tool") == "explain_spade" and c.get("title") == "SPADE"]
        assert card and any(str(ln).startswith("can simulate:") for ln in card[0]["lines"]) and res.text.strip(), q


def test_a_not_simulable_request_gets_spades_sentence_without_a_model_call():
    a, client = agent()
    res = a.user_turn("Simulate an induction motor with V/f control.")
    assert client.position == 0 and a.state.proposal is None and not a.state.jobs
    assert res.text.startswith(NOT_SIMULABLE_TEXT["en"].split("{")[0][:20]) and "buck_v1" in res.text or "dc_" in res.text


def test_other_requests_keep_the_model_path():
    for q in ("What does the Tuning Studio do?", "What does SPADE offer for fault diagnosis?", "How does an induction motor work?",
              "Simulate the stock DC motor with PI at 100 rad/s for 0.1 s."):
        a, client = agent(reply("ok"), reply("ok"), reply("ok"), reply("ok"))
        a.user_turn(q)
        assert client.position >= 1, q


def test_keep_alive_is_sent_and_guards_are_on_only_in_the_config():
    cfg = load_config()
    assert cfg["keep_alive"] == "30m" and cfg["guards"]["deterministic_routes"] is True
    assert DEFAULT_GUARDS["deterministic_routes"] is False and GUARDS_OFF["deterministic_routes"] is False
    sent = {}

    class Fake(llm.OllamaClient):
        def _request(self, path, payload, timeout):
            sent.update(payload)
            return {"message": {"role": "assistant", "content": "x"}, "model": "m"}

        def refresh_placement(self):
            return {}

        def check(self):
            self.checked = True

    c = Fake({**cfg, "base_url": "http://127.0.0.1:1"})
    c.tag, c.checked = "qwen3.5:9b", True
    c.chat([{"role": "user", "content": "hi"}], [], seed=0)
    assert sent.get("keep_alive") == "30m"
