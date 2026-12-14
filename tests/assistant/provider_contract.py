"""The provider contract (round 2026-12-02, C4; used by C5): one scenario, written once in the assistant's own message
format, that every provider must carry through the SAME path with the same result.

- The scripted model asks for the stock DC motor with PI at 100 rad/s for 0.1 s (numbers the user wrote), then tries
  a number the user did NOT write (150 rad/s, which must be refused by the evidence ledger), then proposes.
- A provider passes when the agent built with it makes exactly ``EXPECTED_CALLS``, the draft holds only evidenced
  values (the ledger refused 150), and every number in the final answer is one the user wrote or a tool returned.
"""

import json

USER = "Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s."
OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
       {"op": "set", "field": "omega_ref_rad_s", "value": 100, "unit": "rad/s", "origin": "user"},
       {"op": "set", "field": "duration_s", "value": 0.1, "unit": "s", "origin": "user"}]
INVENTED = [{"op": "set", "field": "omega_ref_rad_s", "value": 150, "unit": "rad/s", "origin": "user"}]
FINAL = "The proposal is ready: 1 experiment of the stock motor with PI at 100 rad/s for 0.1 s. Check it and press Run."

#: The scripted model's turns, in the assistant's (Ollama) format: [(text, [(tool, arguments), ...]), ...]
TURNS = [("", [("set_mode", {"mode": "configuration"}), ("update_draft", {"ops": OPS})]),
         ("", [("update_draft", {"ops": INVENTED})]),
         ("", [("propose_experiments", {})]),
         (FINAL, [])]
EXPECTED_CALLS = ["set_mode", "update_draft", "update_draft", "propose_experiments"]


def ollama_reply(text, calls) -> dict:
    msg = {"role": "assistant", "content": text}
    if calls:
        msg["tool_calls"] = [{"function": {"name": n, "arguments": a}} for n, a in calls]
    return {"model": "contract", "message": msg, "done": True, "prompt_eval_count": 50, "eval_count": 10}


def run(provider):
    """Run the scenario's turn with an agent built exactly as the page builds it; return (agent, result)."""
    from driveflow.assistant.cli import build_agent
    from driveflow.assistant.config import load_config

    cfg = load_config()  # the contract checks the provider plumbing, including a final text reply: the fixed sentence stays off here
    from driveflow.assistant.core.loop import PRE_V8_FLOW

    cfg["guards"] = {**cfg["guards"], "proposal_fixed_text": False, **PRE_V8_FLOW}  # the scripted calls predate the v8 prefill
    agent = build_agent(client=provider, config=cfg)
    res = agent.user_turn(USER)
    return agent, res


def check(agent, res) -> None:
    from driveflow.assistant import numbers as nb

    calls = [e["name"] for e in agent.trace.events if e.get("kind") in ("tool_result", "tool_error")]
    assert calls == EXPECTED_CALLS, calls
    refused = [e for e in agent.trace.events if e.get("kind") in ("tool_result", "tool_error") and e.get("name") == "update_draft"][1]
    assert "150" in json.dumps(refused, default=str) and ("error" in json.dumps(refused, default=str).lower())
    d = agent.state.draft.to_dict()
    assert json.dumps(d, default=str).count("150") == 0, "an invented number entered the draft"
    assert agent.state.proposal is not None and agent.state.proposal.draft_hash == agent.state.draft.hash()
    allowed = {q.value for q in nb.extract_quantities(USER)}
    for ev in agent.state.ledger.items:
        allowed |= set(getattr(ev, "numbers", []) or [])
    for q in nb.extract_quantities(res.text):
        assert any(nb.same(q.value, a) for a in allowed) or q.value == 1, f"number {q.text!r} in the answer is not in the ledger"
    assert res.stopped is None and res.text
