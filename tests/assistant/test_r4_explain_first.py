"""R4 (Luciano's D6 of 2026-12-10): questions are answered with the explanation first and one last line of at most three
sources; no paths or links inside the explanation. Cards, confirmation and safety texts do not change."""

from driveflow.assistant import answer, catalog, objective, tools
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, FIXED_TEXT, GUARDS_OFF, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, **guards):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL,
                 guards={**DEFAULT_GUARDS, "explain_first": True, "defining_values_text": False, "auto_propose": False, **guards})


def test_sources_go_to_one_last_line_with_at_most_three():
    t = ("Experiment Runs keeps every run (docs/README.md) with its hash and seed, see [the guide](docs/guide.md). "
         "It also stores the logs (configs/assistant.yaml). Source: docs/a.md; docs/b.md")
    out = answer.explain_first(t, "en")
    body, last = out.rsplit("\n\n", 1)
    assert "docs/" not in body and "](" not in body and "configs/" not in body
    assert last.startswith("Sources: ") and len(last[len("Sources: "):].split("; ")) == 3
    assert "see the guide" in body and "hash and seed" in body


def test_spanish_lead_and_untouched_text():
    assert answer.explain_first("El PI integra el error.\n\nFuente: docs/VALIDATION_SUMMARY.md", "es").endswith("Fuentes: docs/VALIDATION_SUMMARY.md")
    for t in ("No lo tengo documentado.", "Esto es contexto general: el PI integra el error a 100 rad/s.", ""):
        assert answer.explain_first(t, "es") == t.strip()


def test_spade_answer_keeps_up_to_six_supported_sentences():
    cards = [{"tool": "search_docs", "title": "README.md · Pages", "lines": ["Experiment Runs: durable job queue and run history; every run keeps its configuration hash, seed and logs."]}]
    text = "Experiment Runs is the durable job queue. Every run keeps its configuration hash. It keeps the seed and the logs. It runs at 42 kHz."
    one, _ = answer.spade_answer(text, cards, "en")
    many, ok = answer.spade_answer(text, cards, "en", max_sentences=6)
    assert one.count(".") == 1 and ok and many.count(".") >= 2 and "42 kHz" not in many  # an unsupported claim is still dropped


def test_configuration_turns_and_fixed_sentences_are_not_reformatted():
    ops = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
           {"op": "set", "field": "omega_ref_rad_s", "value": 100, "unit": "rad/s"}, {"op": "set", "field": "duration_s", "value": 0.1, "unit": "s"}]
    a = agent(reply("", call("set_mode", mode="configuration"), call("update_draft", ops=ops)), reply("", call("propose_experiments")), reply("x"),
              proposal_fixed_text=True)
    res = a.user_turn("Simulate the stock DC motor with PI at 100 rad/s for 0.1 s.")
    assert res.text == FIXED_TEXT["proposal"]["en"]
    assert not any(e.get("what") == "explain_first" for e in a.trace.events)


def test_guard_on_in_the_config_and_off_in_the_library():
    assert load_config()["guards"]["explain_first"] is True
    assert DEFAULT_GUARDS["explain_first"] is False and GUARDS_OFF["explain_first"] is False
