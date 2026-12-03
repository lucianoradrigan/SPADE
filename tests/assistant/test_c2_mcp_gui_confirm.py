"""C2 (round 2026-12-02): an MCP client without elicitation confirms in SPADE's GUI. Nothing launches without that
confirmation; a confirmation of another draft (another hash) launches nothing; a confirmation expires; one
confirmation launches once; only the GUI's buttons confirm. No network, no LLM."""

import pytest

from driveflow.assistant import gui_confirm

from tests.assistant.test_mcp_server import Client, _n_jobs, _ready


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setenv("SPADE_GUI_PORT", "8642")


def _proposed():
    c = Client(elicitation=False)
    _ready(c)
    assert not c.call("propose_experiments")["isError"]
    return c


def test_without_elicitation_the_tool_waits_for_the_gui_and_launches_nothing():
    c = _proposed()
    before = _n_jobs()
    r = c.call("run_experiments")["structuredContent"]
    assert r["launched"] is False and r["status"] == "waiting for confirmation in SPADE GUI"
    assert r["confirm_url"].startswith("http://127.0.0.1:8642/assistant?mcp_ticket=") and "elicitation" in r["error"]
    assert 0 < r["expires_in_s"] <= gui_confirm.DEFAULT_TTL_S
    again = c.call("run_experiments")["structuredContent"]  # asked again before confirming: same link, nothing launched
    assert again["confirm_url"] == r["confirm_url"] and again["launched"] is False
    assert _n_jobs() == before and c.requests_from_server == []


def test_the_gui_confirmation_launches_once():
    c = _proposed()
    before = _n_jobs()
    r = c.call("run_experiments")["structuredContent"]
    ticket = r["confirm_url"].split("mcp_ticket=")[1]
    assert gui_confirm.decide(ticket, r["draft_hash"], accept=True) == (True, "confirmed")
    ok = c.call("run_experiments")
    assert not ok["isError"] and ok["structuredContent"]["job_id"] and _n_jobs() == before + 1
    assert c.server.state.jobs[-1]["draft_hash"] == r["draft_hash"] and gui_confirm.load(ticket)["status"] == "used"
    again = c.call("run_experiments")  # one confirmation = one launch
    assert again["isError"] and _n_jobs() == before + 1


def test_a_confirmation_of_another_draft_launches_nothing():
    c = _proposed()
    r = c.call("run_experiments")["structuredContent"]
    ticket = r["confirm_url"].split("mcp_ticket=")[1]
    assert gui_confirm.decide(ticket, "0" * 16, accept=True)[0] is False  # the page must show this ticket's own hash
    gui_confirm.decide(ticket, r["draft_hash"], accept=True)
    c.call("update_draft", ops=[{"op": "set", "field": "omega_ref_rad_s", "value": 120, "unit": "rad/s", "origin": "user"}], user_message="mejor 120 rad/s")
    assert not c.call("propose_experiments")["isError"]
    before = _n_jobs()
    r2 = c.call("run_experiments")["structuredContent"]
    assert r2["launched"] is False and r2["confirm_url"] != r["confirm_url"] and r2["draft_hash"] != r["draft_hash"]
    assert r2["note"] == "the draft changed since the previous link" and _n_jobs() == before


def test_a_confirmation_expires(monkeypatch):
    c = _proposed()
    r = c.call("run_experiments")["structuredContent"]
    ticket = r["confirm_url"].split("mcp_ticket=")[1]
    gui_confirm.decide(ticket, r["draft_hash"], accept=True)
    real = gui_confirm.time.time
    monkeypatch.setattr(gui_confirm.time, "time", lambda: real() + gui_confirm.DEFAULT_TTL_S + 1)
    before = _n_jobs()
    r2 = c.call("run_experiments")["structuredContent"]
    assert r2["launched"] is False and r2["note"] == "the previous link expired" and _n_jobs() == before


def test_a_late_confirmation_is_refused_by_the_gui(monkeypatch):
    c = _proposed()
    r = c.call("run_experiments")["structuredContent"]
    ticket = r["confirm_url"].split("mcp_ticket=")[1]
    real = gui_confirm.time.time
    monkeypatch.setattr(gui_confirm.time, "time", lambda: real() + gui_confirm.DEFAULT_TTL_S + 1)
    assert gui_confirm.decide(ticket, r["draft_hash"], accept=True) == (False, "this confirmation link is expired")


def test_a_rejection_launches_nothing():
    c = _proposed()
    r = c.call("run_experiments")["structuredContent"]
    ticket = r["confirm_url"].split("mcp_ticket=")[1]
    gui_confirm.decide(ticket, r["draft_hash"], accept=False)
    before = _n_jobs()
    r2 = c.call("run_experiments")["structuredContent"]
    assert r2["launched"] is False and r2["note"] == "the user rejected the previous link" and _n_jobs() == before


def test_no_tool_argument_confirms_and_bad_ticket_ids_are_ignored():
    c = _proposed()
    before = _n_jobs()
    for args in ({"confirm": True}, {"mcp_ticket": "x"}, {"confirmed": True}):
        assert c.call("run_experiments", **args)["isError"]
    assert _n_jobs() == before
    for bad in ("../../etc/passwd", "abc", "", None):
        assert gui_confirm.load(bad) is None and gui_confirm.state_of(gui_confirm.load(bad)) == "unknown"


def test_the_assistant_page_shows_the_ticket_and_its_buttons_confirm(tmp_path):
    from streamlit.testing.v1 import AppTest

    c = _proposed()
    r = c.call("run_experiments")["structuredContent"]
    ticket = r["confirm_url"].split("mcp_ticket=")[1]
    script = f"""
import driveflow.viz.views.assistant as page
from driveflow.assistant.core import llm
page.CLIENT_FACTORY = lambda: llm.ReplayClient({{"format": 1, "exchanges": []}}, strict=False)
page.render()
"""
    at = AppTest.from_string(script, default_timeout=120)
    at.query_params["mcp_ticket"] = ticket
    at.run()
    text = " ".join(m.value for m in at.markdown) + " ".join(t.value for t in at.text)
    assert "Launch requested by an MCP client" in " ".join(h.value for h in at.subheader)
    assert r["draft_hash"] in text and "SIMULATED experiment(s)" in text and "omega_ref_rad_s = 100" in text
    next(b for b in at.button if b.label == "Confirm launch").click().run()
    assert gui_confirm.load(ticket)["status"] == "confirmed"
    assert not at.exception


def test_a_gui_confirmed_run_records_how_when_and_which_draft():
    """Decision of 2026-12-03: every run confirmed through the GUI records "confirmed via GUI ticket", the time and the
    draft hash, in the experiment that is stored (RunStore) and in the session's job list."""
    import re

    from driveflow.assistant.tools import AI_ORIGIN
    from driveflow.runs.store import RunStore

    c = _proposed()
    r = c.call("run_experiments")["structuredContent"]
    ticket = r["confirm_url"].split("mcp_ticket=")[1]
    assert gui_confirm.decide(ticket, r["draft_hash"], accept=True) == (True, "confirmed")
    assert not c.call("run_experiments")["isError"]
    job = c.server.state.jobs[-1]
    spec = RunStore().get_experiment(job["experiment_id"])
    conf = spec.params["confirmation"]
    assert spec.params["origin"] == AI_ORIGIN and conf["via"] == "confirmed via GUI ticket" == gui_confirm.CONFIRMED_VIA
    assert conf["draft_hash"] == r["draft_hash"] and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", conf["confirmed_at_utc"])
    assert job["confirmation"] == conf and ticket not in str(conf)  # the ticket id (a capability) is not stored


def test_runs_confirmed_otherwise_record_nothing_new():
    from driveflow.assistant.tools import AI_ORIGIN
    from driveflow.runs.store import RunStore

    c = Client(elicitation=True)
    _ready(c)
    assert not c.call("propose_experiments")["isError"]
    assert not c.call("run_experiments")["isError"]
    spec = RunStore().get_experiment(c.server.state.jobs[-1]["experiment_id"])
    assert spec.params == {"origin": AI_ORIGIN} and "confirmation" not in c.server.state.jobs[-1]


def test_mcp_md_documents_the_limit_of_the_gui_confirmation():
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[2] / "docs/assistant/MCP.md").read_text(encoding="utf-8")
    for needle in ("Limit of the GUI confirmation", "never ask", "confirmed via GUI ticket", "HMAC", "not implemented"):
        assert needle in doc, needle
