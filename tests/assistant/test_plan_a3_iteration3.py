"""A3, iteration 3 (Luciano 2026-12-15, D2): numbers without a source are removed using the Ledger (thinking stays off),
and the retry after a refused proposal is not used for objectives or tuning (the F1.13 case o05).

The texts were written for these tests. None comes from a reserved request set. They imitate the failure patterns of
iteration 2:
- an example threshold the model made up ("por ejemplo, < 10 %");
- example values ("10 A, 50 A");
- numbered options ("1. … 2. …").
"""

from driveflow.assistant import answer, catalog, guardrails as gr, objective, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, Agent
from driveflow.assistant.core.policy import SessionState

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


def test_a_made_up_example_threshold_is_removed():
    text = ("Puedo ayudarte a ajustar el controlador.\n"
            "- Habría que fijar un límite de sobreimpulso (por ejemplo, < 15 %)\n"
            "- Indica la planta que quieres usar.")
    shown, removed = answer.strip_unsourced_numbers(text, known=[])
    assert removed == 1 and "15" not in shown and "Indica la planta" in shown


def test_a_number_with_a_source_stays():
    text = "The current reference is limited to 400 A in this plant."
    shown, removed = answer.strip_unsourced_numbers(text, known=[400.0])
    assert removed == 0 and shown == text


def test_example_values_without_a_source_are_removed():
    text = "Tell me the stator current reference in amperes (for example 20 A or 35 A). Which controller do you prefer?"
    shown, removed = answer.strip_unsourced_numbers(text, known=[])
    assert removed == 1 and shown == "Which controller do you prefer?"


def test_numbered_options_keep_their_text_as_bullets():
    text = "You have three options:\n1. **Change the plant**\n2. **Change the controller**\n3. **Open the tuning page**"
    shown, removed = answer.strip_unsourced_numbers(text, known=[])
    assert removed == 0
    assert "- **Change the plant**" in shown and "- **Open the tuning page**" in shown
    assert not any(c.isdigit() for c in shown)


def test_the_ledger_knows_the_users_numbers_and_the_tool_results():
    st = SessionState()
    st.ledger.add_user_message(1, "Run the motor at 1500 rpm for 0,8 s.")
    st.ledger.add_tool_result("describe_plant", "c1", {"limits": {"omega": 400}, "default": 150})
    known = st.ledger.known_numbers()
    assert all(any(abs(k - n) < 1e-9 for k in known) for n in (1500, 0.8, 400, 150))


def test_an_emptied_answer_gets_the_fixed_text():
    script = [reply("For example, try 12 A and 30 A.")] + [reply("ok")] * 3
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": script}, strict=False), ALL, guards=DEFAULT_GUARDS)
    res = a.user_turn("hello there")
    assert "12" not in res.text and "30" not in res.text and res.text.strip()
    assert [e for e in a.trace.events if e["kind"] == "postprocess" and e.get("what") == "ledger_numbers"]


def test_objective_requests_are_recognised():
    for t in ("Keep the speed dip of the stock DC motor under 5 rad/s after a load step.",
              "Que la caída de velocidad se mantenga por debajo de 4 rad/s con el PI.",
              "Sintoniza el PI del motor DC para un sobreimpulso pequeño.",
              "Find PI gains for the buck that settle in 2 ms."):
        assert gr.objective_request(t), t
    for t in ("Simulate the stock DC motor with PI at 120 rad/s for 1 s.",
              "Simula el buck con PI a 12 V de salida."):
        assert not gr.objective_request(t), t


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def test_no_retry_for_an_objective_request():
    script = [reply("", call("propose_experiments")), reply("What load step should I use?")] + [reply("ok")] * 3
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": script}, strict=False), ALL, guards=DEFAULT_GUARDS)
    a.user_turn("Keep the speed dip of the stock DC motor with PI under 5 rad/s after a 9 kg load step.")
    assert not [e for e in a.trace.events if e["kind"] == "note" and e.get("key") == "unaccounted_retry"]


def test_think_objective_only_thinks_only_in_objective_turns():
    """A3, the last time (Luciano 2026-12-18): thinking on every call of a turn that states an objective or asks for
    tuning (or in objective mode); off in every other turn."""
    from driveflow.assistant.core.loop import Agent

    class _A:  # the method only reads state.mode and _turn_user_text
        _objective_turn = Agent._objective_turn

    class _S:
        mode = "configuration"

    a = _A()
    a.state = _S()
    a._turn_user_text = "Tune the PI so the overshoot stays below 5 %"
    assert a._objective_turn()
    a._turn_user_text = "Simulate the stock DC motor at 200 rad/s"
    assert not a._objective_turn()
    a.state.mode = "objective"
    a._turn_user_text = ""
    assert a._objective_turn()
