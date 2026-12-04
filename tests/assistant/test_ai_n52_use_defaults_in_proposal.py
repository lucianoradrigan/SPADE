"""AI-N52 (found in β12, 2026-12-04; correction authorized by Luciano the same day): fields accepted with the
use_defaults operation (the stock DC motor: motor parameters, load torque, supply, limits) disappeared from the proposal
the user confirms. They are now listed in ``defaults_used`` with their values and sources. The run, the experiment
rows and the draft hash do not change."""

import pytest

from tests.assistant.test_mcp_server import Client, _ready

STOCK = ["motor_parameter_overrides", "load_torque_nm", "dc_supply_v", "dc_limit_overrides"]


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))


def _proposal(accept_stock: bool):
    c = Client(elicitation=True)
    _ready(c)
    if accept_stock:
        r = c.call("update_draft", ops=[{"op": "use_defaults", "fields": STOCK}], user_message="use the stock motor")
        assert not r["isError"], r
    return c, c.call("propose_experiments")["structuredContent"]


def test_defaults_accepted_with_use_defaults_are_in_the_proposal():
    c, p = _proposal(True)
    used = {d["field"]: d for d in p["defaults_used"]}
    assert set(STOCK) <= set(used)
    for f in STOCK:
        assert used[f]["accepted_with"] == "use_defaults" and used[f]["source"].startswith("describe_plant(") and "value" in used[f]
    assert used["motor_parameter_overrides"]["value"]  # the stock motor's parameters, not an empty value
    assert not any(d["field"] in STOCK for d in p["important_left_at_default"])
    v = c.call("validate_draft")["structuredContent"]
    assert set(STOCK) <= {d["field"] for d in v["defaults_used"]}


def test_the_run_rows_and_hash_do_not_change():
    _, before = _proposal(False)
    _, after = _proposal(True)
    assert after["experiments"] == before["experiments"]  # use_defaults values are still not passed to Scenario
    c, p = _proposal(True)
    assert c.server.state.draft.hash() == p["draft_hash"]


def test_without_use_defaults_nothing_new_is_listed():
    _, p = _proposal(False)
    assert not any(d.get("accepted_with") for d in p["defaults_used"])
    assert set(STOCK) <= {d["field"] for d in p["important_left_at_default"]}
