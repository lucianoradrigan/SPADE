"""AI-N72 (hotfix v0.4.1, H1): tolerant, deterministic match of feature names with typos, a clarifying question when the
match is doubtful, no silent substitution, and the fixed PLECS note. Scripted model replies, no Ollama. The questions
here were written for these tests (H1.5 of the hotfix instructions); none comes from an evaluation set."""

import pytest

from driveflow.assistant import catalog, feature_match as fm, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def agent(*replies, **guards):
    return Agent(llm.ReplayClient({"format": 1, "exchanges": list(replies)}, strict=False), ALL, guards={**DEFAULT_GUARDS, **guards})


def test_guard_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["feature_match"] and not GUARDS_OFF["feature_match"]


@pytest.mark.parametrize("a,b,ok", [("plcs", "plecs", True), ("estudio", "studio", True), ("modle", "model", True),
                                    ("tunning", "tuning", True), ("pi", "pid", False), ("plant", "tuning", False)])
def test_word_similarity(a, b, ok):
    assert bool(fm.word_sim(a, b)) is ok


@pytest.mark.parametrize("q,fid", [
    ("PLCS", "plecs_plant_studio"),
    ("what is PLCS?", "plecs_plant_studio"),
    ("how do I use plecs studio", "plecs_plant_studio"),
    ("quiero usar el PLCS plan estudio pero no se como, me das un resumen y un ejemplo?", "plecs_plant_studio"),
    ("open modelika fmu, how do I import it?", "plecs_plant_studio"),
    ("qué es el open modelika", "plecs_plant_studio"),
    ("how do I use tunning studio", "tuning_studio"),
    ("where are the experimnet runs?", "experiment_runs"),
    ("donde veo las experiment runs", "experiment_runs"),
    ("what is the modle registery?", "model_registry"),
    ("como uso el registro de modleos", "model_registry"),
])
def test_typos_resolve_clearly(q, fid):
    m = fm.resolve(q)
    assert m.verdict == "clear" and m.best == fid, (q, m)


def test_the_original_request_never_resolves_to_tuning_studio():
    q = "quiero usar el PLCS plan estudio pero no se como, me das un resumen y un ejemplo de como usarlo?"
    assert all(f != "tuning_studio" for f, _s in fm.resolve(q).options)


@pytest.mark.parametrize("q,opts", [("tell me about the studio", {"plecs_plant_studio", "tuning_studio"}),
                                    ("how do i use the thing to tune gains", {"tuning_studio"})])
def test_vague_descriptions_ask(q, opts):
    m = fm.resolve(q)
    assert m.verdict == "doubtful" and {f for f, _s in m.options} == opts


@pytest.mark.parametrize("q", ["is there a simulink live link?", "¿se conecta a LabVIEW?", "how do I use the quantum flux module?"])
def test_no_match(q):
    assert fm.resolve(q).verdict == "none"


def test_clarify_text_names_the_options():
    m = fm.resolve("tell me about the studio")
    assert fm.clarify_text(m, "es") == "¿Te refieres a PLECS Plant Studio o Tuning Studio? Dime cuál y te explico cómo usarla."
    one = fm.resolve("how do i use the thing to tune gains")
    assert fm.clarify_text(one, "en").startswith("Do you mean Tuning Studio or something else?")


def test_a_configuration_request_is_not_a_feature_question():
    assert not fm.is_feature_question("can I simulate the DC motor with a PI at 150 rad/s?")
    assert fm.is_feature_question("quiero usar el PLCS plan estudio pero no se como")


def test_doubtful_turn_asks_without_a_model_call():
    a = agent()
    res = a.user_turn("tell me about the studio")
    assert res.model_calls == 0 and res.text.startswith("Do you mean PLECS Plant Studio or Tuning Studio?")


def test_typo_turn_gets_the_right_usage_card_and_the_plecs_note():
    q = "quiero usar el PLCS plan estudio pero no se como, me das un resumen y un ejemplo de como usarlo?"
    a = agent(reply("En la página PLECS Plant Studio creas plantas desde circuitos externos."))
    res = a.user_turn(q)
    assert [c["page"] for c in res.cards if c.get("tool") == "usage"] == ["plecs_plant_studio"]
    assert "Tuning Studio" not in res.text and fm.PLECS_NOTE["es"] in res.text


def test_silent_substitution_is_replaced():
    q = "quiero usar el PLCS plan estudio pero no se como"
    a = agent(reply("Tuning Studio sirve para sintonizar controladores con tres métodos."))
    res = a.user_turn(q)
    assert "Tuning Studio" not in res.text and res.text.startswith(fm.ABOUT["es"].format(name="PLECS Plant Studio"))


def test_nodoc_turn_asserts_nothing_about_an_unnamed_feature():
    a = agent()
    from driveflow.assistant.core.loop import TurnResult

    r = TurnResult(text="Tuning Studio sirve para sintonizar.")
    r.cards.append({"tool": "search_docs", "title": "No documentation found for: xyz", "lines": []})
    a._feature = None
    a._feature_guards(r, "¿cómo uso el xyz?", "es")
    assert r.text == fm.NODOC["es"]


@pytest.mark.parametrize("q", ["what is PLECS?", "how does the plecs sweep work?", "¿necesito licencia de PLCS?"])
def test_every_plecs_answer_has_the_note(q):
    lang = "es" if q.startswith("¿") else "en"
    text = "PLECS Plant Studio builds plants from external circuits." if lang == "en" else "PLECS Plant Studio crea plantas."
    a = agent(*[reply(text)] * 4)
    res = a.user_turn(q)
    assert fm.PLECS_NOTE[lang] in res.text


def test_plecs_note_states_the_code_facts():
    for lang in ("es", "en"):
        t = fm.PLECS_NOTE[lang]
        assert "RPC" in t and "FMU" in t and ("nunca se ha ejecutado" in t or "never been run" in t)


def test_a_wrong_usage_card_from_misspelled_words_is_replaced(monkeypatch):
    from driveflow.assistant import usage

    monkeypatch.setattr(usage, "match_pages", lambda text: ["tuning_studio"])  # what the usual path picked before AI-N72
    a = agent(reply("PLECS Plant Studio crea plantas desde circuitos."))
    res = a.user_turn("¿cómo uso el PLCS plan estudio?")
    assert [c["page"] for c in res.cards if c.get("tool") == "usage"] == ["plecs_plant_studio"]
    assert not any("Tuning Studio" in m["content"] for m in a.messages if m["role"] == "system")


def test_a_name_written_correctly_keeps_the_usual_path():
    a = agent(reply("Use the Tuning Studio page to start a tuning run."))
    res = a.user_turn("How do I start a tuning run?")
    assert res.text == "Use the Tuning Studio page to start a tuning run."
