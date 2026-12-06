"""AI-N52 in the GUI (decision D1 of Luciano, 2026-12-05): the proposal card has a collapsed section "Defaults used (N)"
with field, value, unit and origin, including the values accepted with use_defaults. The draft hash, the run and the
experiment rows do not change. The browser test is tests/browser/test_gui_cross_os.py::test_ai_n52_defaults_used_in_the_browser."""

import pytest

from driveflow.assistant import cards, tools
from driveflow.assistant.core.policy import SessionState

STOCK = ["motor_parameter_overrides", "load_torque_nm", "dc_supply_v", "dc_limit_overrides"]
OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
       {"op": "set", "field": "omega_ref_rad_s", "value": 100, "unit": "rad/s"}, {"op": "set", "field": "duration_s", "value": 0.1, "unit": "s"}]


@pytest.fixture(autouse=True)
def _workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))


def _proposal(stock: bool):
    st = SessionState(mode="configuration")
    st.last_user_seq = st.next_seq()
    st.ledger.add_user_message(st.last_user_seq, "Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s.")
    r = tools.update_draft(st, OPS + ([{"op": "use_defaults", "fields": STOCK}] if stock else []))
    assert r.get("ok", True) is not False, r
    return st, tools.propose_experiments(st)


def test_the_card_has_a_collapsed_defaults_section_with_field_value_unit_and_origin():
    st, res = _proposal(True)
    card = cards.card_from_tool("propose_experiments", {}, res)[0]
    (sec,) = card["sections"]
    assert sec["title"] == f"Defaults used ({len(res['defaults_used'])})" and len(res["defaults_used"]) >= len(STOCK)
    by_field = {ln.split(":", 1)[0]: ln for ln in sec["lines"]}
    assert set(STOCK) <= set(by_field)
    assert "r_a 0.016" in by_field["motor_parameter_overrides"]
    supply = next(d for d in res["defaults_used"] if d["field"] == "dc_supply_v")
    assert supply["value"] is None  # the plant builder sets the supply (65 V for a 60 V motor): not "None V"
    assert by_field["dc_supply_v"].startswith("dc_supply_v: set by the plant · origin DEFAULT (accepted with use_defaults)")
    assert "None" not in by_field["dc_supply_v"].split("·")[0]
    assert "source describe_plant(dc_perm_ex_v2)" in by_field["dc_supply_v"]
    text = cards.render_text([card])
    assert f"│ {sec['title']}:" in text and "│   dc_supply_v:" in text


def test_no_section_when_nothing_is_a_default():
    _, res = _proposal(False)
    res = {**res, "defaults_used": []}
    assert "sections" not in cards.card_from_tool("propose_experiments", {}, res)[0]


def test_rows_and_hash_do_not_change():
    st, res = _proposal(True)
    _, plain = _proposal(False)
    assert res["experiments"] == plain["experiments"] and res["draft_hash"] == st.draft.hash()
    card = cards.card_from_tool("propose_experiments", {}, res)[0]
    assert card["lines"] == cards.card_from_tool("propose_experiments", {}, {**res, "defaults_used": []})[0]["lines"]


def test_the_page_renders_the_section_as_a_collapsed_expander():
    src = (cards.__file__.replace("assistant/cards.py", "viz/views/assistant.py"))
    text = open(src, encoding="utf-8").read()
    assert 'for sec in c.get("sections", []):' in text and 'st.expander(sec["title"], expanded=False)' in text
