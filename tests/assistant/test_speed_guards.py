"""Speed guards (request of Luciano, 2026-12-06; docs/audit/assistant/latency_2026-12-06.md §6), with scripted
model replies: proposal_fixed_text, empty_fixed_text and think_policy "selective". All three are OFF by default
(configs/assistant.yaml and DEFAULT_GUARDS), so the assistant's behaviour does not change until they are switched on."""

from driveflow.assistant import catalog, objective, tools
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, FIXED_TEXT, GUARDS_OFF, PRE_V8_FLOW, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS
OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
       {"op": "set", "field": "omega_ref_rad_s", "value": 100, "unit": "rad/s"}, {"op": "set", "field": "duration_s", "value": 0.1, "unit": "s"}]
USER = "Simula el motor DC de stock con PI a 100 rad/s durante 0,1 s."


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


class Recording(llm.ReplayClient):
    def __init__(self, *replies):
        super().__init__({"format": 1, "exchanges": list(replies)}, strict=False)
        self.thinks = []

    def chat(self, messages, tools, *, seed=0, think=None):
        self.thinks.append(think)
        return super().chat(messages, tools, seed=seed)


def agent(*replies, **guards):
    client = Recording(*replies)
    # the defining-values sentence (AI-N55 v2) would follow the fixed sentence; these tests check the fixed sentence alone
    return Agent(client, ALL, guards={**DEFAULT_GUARDS, "defining_values_text": False, "auto_propose": False, **PRE_V8_FLOW, **guards}), client


def test_only_the_fixed_proposal_sentence_is_on_and_only_in_the_config():
    """Luciano's OK of 2026-12-07: proposal_fixed_text (passed the paired F1.13 check of 2026-12-06) is on in the config;
    empty_fixed_text and think_policy (did not pass) stay off everywhere; the library defaults stay off."""
    for g in ("proposal_fixed_text", "empty_fixed_text"):
        assert DEFAULT_GUARDS[g] is False and GUARDS_OFF[g] is False
    assert DEFAULT_GUARDS["think_policy"] is None and GUARDS_OFF["think_policy"] is None
    cfg = load_config()["guards"]
    assert cfg.get("proposal_fixed_text") is True and not cfg.get("empty_fixed_text") and cfg.get("think_policy") is None


def test_off_a_proposal_still_gets_the_models_sentence():
    a, client = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS)), reply("", call("propose_experiments")),
                      reply("¿Lanzo la simulación?"))
    res = a.user_turn(USER)
    assert res.text == "¿Lanzo la simulación?" and client.position == 3


def test_on_a_proposal_ends_the_turn_with_the_fixed_sentence_and_no_more_calls():
    a, client = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS)), reply("", call("propose_experiments")),
                      reply("this reply must never be requested"), proposal_fixed_text=True)
    res = a.user_turn(USER)
    assert client.position == 2  # the third scripted reply was not requested
    assert res.text == FIXED_TEXT["proposal"]["es"] and a.state.proposal is not None
    assert any(c.get("title", "").startswith("Proposal") for c in res.cards)
    assert a.messages[-1] == {"role": "assistant", "content": FIXED_TEXT["proposal"]["es"]}
    assert not any(ch.isdigit() for ch in res.text)  # the values are only in the card and the panel


def test_on_a_launch_ends_the_turn_with_the_fixed_sentence():
    a, client = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS)), reply("", call("propose_experiments")),
                      reply("", call("run_experiments")), reply("never requested"), proposal_fixed_text=True)
    a.user_turn(USER)
    res = a.user_turn("/run", confirmed_how="button")
    # AI-N56: the Run button keeps the conversation's language (Spanish here); before, "/run" was read as English
    assert a.state.jobs and res.text == FIXED_TEXT["launch"]["es"] and client.position == 3


def test_a_refused_launch_is_not_a_launch():
    a, client = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS), call("run_experiments")),
                      reply("Primero hay que proponerlo."), proposal_fixed_text=True)
    res = a.user_turn(USER)
    assert not a.state.jobs and res.text == "Primero hay que proponerlo."


def test_empty_reply_after_a_change_gets_the_fixed_sentence_only_when_on():
    script = (reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS[:2])), reply(""), reply("¿Qué velocidad?"))
    a, client = agent(*script, empty_fixed_text=True)
    res = a.user_turn("Simula el motor DC de stock con PI.")
    assert res.text == FIXED_TEXT["empty"]["es"]
    assert client.position == 2
    b, client_b = agent(*script)
    assert b.user_turn("Simula el motor DC de stock con PI.").text != FIXED_TEXT["empty"]["es"] and client_b.position == 3


def test_empty_reply_without_any_change_keeps_the_final_call():
    a, client = agent(reply(""), reply("Hola, ¿qué quieres simular?"), empty_fixed_text=True)
    assert a.user_turn("hola").text == "Hola, ¿qué quieres simular?" and client.position == 2


def test_selective_thinking_is_off_only_in_undetermined_and_question_mode():
    a, client = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS)), reply("", call("propose_experiments")),
                      reply("¿Lanzo?"), think_policy="selective")
    a.guards["think_objective_only"] = False  # the policy before A3's last change (tested in test_plan_a3_iteration3.py)
    a.user_turn(USER)
    # call 1 starts in undetermined mode -> off; calls 2 (configuration) -> as configured (None); the final call keeps final_think
    assert client.thinks[0] is False and client.thinks[1] is None
    b, client_b = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS)), reply("", call("propose_experiments")),
                        reply("¿Lanzo?"))
    b.guards["think_objective_only"] = False
    b.user_turn(USER)
    assert client_b.thinks[0] is None


# Luciano's D4 of 2026-12-09: the fixed sentence follows the language of the user's LAST message; only a message too short
# to tell (answer.MIN_WORDS_FOR_LANGUAGE) keeps the conversation's language.
EN_USER = "Simulate the stock DC motor with PI at 100 rad/s for 0.1 s."


def _two_turns(first, second):
    a, client = agent(reply("Do you want me to set it up?" if first == EN_USER else "¿Quieres que lo prepare?"),
                      reply("", call("set_mode", mode="configuration"), call("update_draft", ops=OPS)), reply("", call("propose_experiments")),
                      reply("never requested"), proposal_fixed_text=True, language_note=True)
    a.user_turn(first)
    res = a.user_turn(second)
    assert a.state.proposal is not None and client.position == 3  # the fourth reply is never requested
    return res


def test_d4_an_english_conversation_answered_ok_keeps_english():
    from driveflow.assistant import answer

    assert answer.MIN_WORDS_FOR_LANGUAGE == 3
    assert _two_turns(EN_USER, "ok").text == FIXED_TEXT["proposal"]["en"]


def test_d4_a_spanish_conversation_that_switches_to_english_gets_english():
    res = _two_turns(USER, "Now please propose it with these values for me.")
    assert res.text == FIXED_TEXT["proposal"]["en"]


def test_d4_a_last_message_in_spanish_gets_spanish():
    res = _two_turns(EN_USER, "Sí, por favor, prepara la propuesta con esos valores.")
    assert res.text == FIXED_TEXT["proposal"]["es"]


def test_d4_short_replies_keep_the_conversations_language():
    from driveflow.assistant import answer

    for short in ("ok", "sí", "dale", "RUN", "/run", "ok 👍"):
        assert answer.turn_language(short, "es") == "es" and answer.turn_language(short, "en") == "en", short
