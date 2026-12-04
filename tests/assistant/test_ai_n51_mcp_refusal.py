"""AI-N51 (found in β12, 2026-12-04; correction authorized by Luciano the same day): over MCP, run_experiments without a
current proposal answered with the assistant's mode and a tool list that included tools the MCP server does not offer
(set_mode, recommend_plant, suggest_value). Claude Code's model then told the user that launching was disabled by a
SPADE setting. Now it says what to do, and every tool list shown over MCP holds only this server's tools."""

import re

import pytest

from driveflow.assistant import mcp_server

from tests.assistant.test_mcp_server import Client, _n_jobs, _ready


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))


def _listed(text: str) -> list:
    m = re.search(r"available: \[([^\]]*)\]", text)
    return re.findall(r"'([a-z_]+)'", m.group(1)) if m else []


def test_a_second_launch_says_to_propose_again_and_launches_nothing():
    c = Client(elicitation=True)
    _ready(c)
    assert not c.call("propose_experiments")["isError"]
    assert not c.call("run_experiments")["isError"]
    n = _n_jobs()
    r = c.call("run_experiments")
    err = r["structuredContent"]["error"]
    assert r["isError"] and r["structuredContent"]["launched"] is False and _n_jobs() == n
    assert err.startswith(mcp_server.NOTHING_TO_CONFIRM) and "launched already" in err
    assert "set_mode" not in err and "mode configuration" not in err


def test_launch_before_any_proposal():
    c = Client(elicitation=True)
    _ready(c)
    err = c.call("run_experiments")["structuredContent"]["error"]
    assert err == mcp_server.NOTHING_TO_CONFIRM and _n_jobs() == 0


def test_a_draft_changed_after_the_proposal_asks_to_propose_again():
    c = Client(elicitation=True)
    _ready(c)
    assert not c.call("propose_experiments")["isError"]
    c.call("update_draft", ops=[{"op": "set", "field": "omega_ref_rad_s", "value": 120, "unit": "rad/s", "origin": "user"}], user_message="make it 120 rad/s")
    err = c.call("run_experiments")["structuredContent"]["error"]
    assert "the draft changed after the proposal" in err and _n_jobs() == 0


def test_tool_lists_over_mcp_hold_only_this_servers_tools():
    c = Client(elicitation=True)
    c.initialize()
    s = c.server
    text = s._for_mcp("tool 'x' is not available now (mode configuration); available: ['set_mode', 'explain_spade', 'recommend_plant', "
                      "'suggest_value', 'update_draft', 'propose_experiments']")
    assert _listed(text) == ["explain_spade", "update_draft", "propose_experiments"]
    assert all(n in s.tools for n in _listed(text))
    assert s._for_mcp("no list here") == "no list here"


def test_the_assistants_own_loop_is_unchanged():
    from driveflow.assistant.core.policy import SessionState, check_call

    assert "set_mode" in check_call(SessionState(), "run_experiments")  # the GUI / CLI assistant still has set_mode
