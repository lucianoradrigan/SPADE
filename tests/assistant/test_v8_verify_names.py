"""AI-N55 v8, change 2 (Luciano's D4 of 2026-12-14; the lesson of R4): every SPADE name in an answer must appear in what
the tools returned (assistant/verify.py, guard verify_names). Scripted model replies, no Ollama. The texts are written
for these tests."""

from driveflow.assistant import catalog, objective, tools, verify
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, **guards):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards={**DEFAULT_GUARDS, **guards})


def test_what_counts_as_a_spade_name():
    t = ("See S-21 and AI-N12 in docs/VALIDATION_SUMMARY.md; the plant dc_perm_ex_v2 runs in driveflow.datagen through "
         "`propose_experiments` and run_experiments(). The Tuning Studio and the Monitoring page help.")
    names = verify.spade_names(t)
    for n in ("S-21", "AI-N12", "docs/VALIDATION_SUMMARY.md", "dc_perm_ex_v2", "driveflow.datagen", "propose_experiments", "Tuning Studio", "Monitoring"):
        assert n in names, n


def test_general_engineering_words_are_not_spade_names():
    t = ("A PI controller with anti-windup, e.g. a clamp, keeps the integrator bounded. Monitoring a drive needs MPC or FOC "
         "knowledge, i.e. control theory; the documentation of a converter lists 0.5 s.")
    assert verify.spade_names(t) == []


def test_a_sentence_with_an_unsupported_name_is_removed_and_the_rest_kept():
    text = ("The Alert History page lists past alerts. They are stored in ServerAgent.alert_history.\n\n"
            "Sources: Alert History (configs/assistant_catalog.yaml), docs/ALERTS.md")
    src = "Alert History: Filterable, exportable alert log. source configs/assistant_catalog.yaml"
    cleaned, bad = verify.check(text, src)
    assert cleaned == "The Alert History page lists past alerts.\n\nSources: Alert History (configs/assistant_catalog.yaml)"
    assert set(bad) == {"ServerAgent.alert_history", "alert_history", "docs/ALERTS.md"}


def test_supported_text_is_unchanged():
    text = "The Alert History page lists past alerts."
    assert verify.check(text, "Alert History: alert log") == (text, [])


def test_the_guard_is_on_in_the_config_and_off_in_the_library():
    assert DEFAULT_GUARDS["verify_names"] and not GUARDS_OFF["verify_names"]


def test_in_the_loop_an_invented_name_is_removed():
    look = reply("", call("set_mode", mode="question"), call("explain_spade", topic="Alert History"))
    a = agent(look, reply("The Alert History page is a filterable, exportable alert log. Its rows come from the "
                          "alert_store_v2 table.\n\nSources: Alert History (configs/assistant_catalog.yaml)"))
    res = a.user_turn("What is on the Alert History page?")
    assert "alert_store_v2" not in res.text and res.text.startswith("The Alert History page is a filterable")
    ev = [e for e in a.trace.events if e["kind"] == "postprocess" and e.get("what") == "verify_names"]
    assert ev and ev[0]["removed"] == ["alert_store_v2"]


def test_when_nothing_is_left_the_model_is_asked_once_more():
    look = reply("", call("set_mode", mode="question"), call("explain_spade", topic="Alert History"))
    a = agent(look, reply("It is driven by the AlertEngine.dispatch_v3() hook."),
              reply("The Alert History page is a filterable, exportable alert log."))
    res = a.user_turn("What is on the Alert History page?")
    assert res.text.startswith("The Alert History page is a filterable")
    assert any("which no tool result contains" in m.get("content", "") for m in a.messages)


def test_a_name_the_user_wrote_may_be_repeated():
    nodoc = reply("SPADE does not document frobnicate_widget.")
    a = agent(reply("", call("set_mode", mode="question"), call("search_docs", query="frobnicate_widget")),
              reply("", call("search_docs", query="frobnicate widget function")), nodoc, nodoc, nodoc)
    res = a.user_turn("What does frobnicate_widget do in SPADE?")
    assert "frobnicate_widget" in res.text


def test_a_spade_answer_keeps_up_to_five_checked_sentences_and_its_sources():
    from driveflow.assistant import answer

    cards = [{"title": "Alert History", "lines": ["what: Filterable, exportable alert log."], "source": "configs/assistant_catalog.yaml"}]
    text = ("The Alert History page is a filterable alert log. You can export it. It keeps 400 alerts. This is general background, "
            "not SPADE's documentation.\n\nSources: Alert History (configs/assistant_catalog.yaml)")
    shown, kept = answer.spade_answer(text, cards, "en", max_sentences=5)
    assert kept and shown == ("The Alert History page is a filterable alert log. You can export it.\n\n"
                              "Sources: Alert History (configs/assistant_catalog.yaml)")  # 400 is not in the card; the label is dropped
    assert answer.spade_answer(text, cards, "en")[0] == "The Alert History page is a filterable alert log."  # the library keeps one
    assert DEFAULT_GUARDS["spade_answer_sentences"] == 5 and GUARDS_OFF["spade_answer_sentences"] == 1
