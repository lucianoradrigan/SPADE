"""Unusual values (request of 2026-12-29): the rules of driveflow.realism, the pages and the assistant's panel.
Criteria: docs/audit/realistic_values/criteria.md. The panel's JS is tested in tests/browser/test_unusual_values.py."""

import json
import random
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from driveflow import realism as R
from driveflow.viz import unusual_values as U
from driveflow.viz.components import assistant_dock as D

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "audit" / "realistic_values"
STOCK = {"dc_motor": {**R.rules()["reference"]["dc_motor"], "load_torque": 5.0},
         "pmsm": dict(R.rules()["reference"]["pmsm"]),
         "buck": {**R.rules()["reference"]["buck"], "i_max": 15.0, "f_sw": 5e4},
         "vsc": {**R.rules()["reference"]["vsc"], "v_dc": 200.0}}
OPERATING = {"supply", "omega_ref", "load_torque", "torque_ref"}


def test_the_reference_values_are_those_of_the_simulator():
    from driveflow.control.classical.pmsm_foc import MOTOR_PARAMS, U_SUPPLY
    from driveflow.sim.buck_system import BuckParams
    from driveflow.viz.adapters import dcdc_adapter
    from driveflow.viz.adapters import simulation_adapter as sim

    ref, d = R.rules()["reference"], sim.dc_defaults()
    for k in ("r_a", "l_a", "psi_e", "j_rotor"):
        assert ref["dc_motor"][k] == pytest.approx(d["params"][k])
    for k, n in (("u_n", "u"), ("i_n", "i"), ("omega_n", "omega"), ("torque_n", "torque")):
        assert ref["dc_motor"][k] == pytest.approx(d["nominal"][n])
    assert ref["dc_motor"]["supply"] == sim.DC_SUPPLY_V
    for k in ("p", "l_d", "l_q", "r_s", "psi_p"):
        assert ref["pmsm"][k] == pytest.approx(MOTOR_PARAMS[k])
    assert ref["pmsm"]["supply"] == U_SUPPLY
    b, stock = BuckParams(), dcdc_adapter.buck_defaults()
    assert (ref["buck"]["l"], ref["buck"]["c"], ref["buck"]["r_l"]) == pytest.approx((b.l_h, b.c_f, b.r_l_ohm))
    assert (ref["buck"]["vin"], ref["buck"]["vout"], ref["buck"]["r_step"]) == pytest.approx((stock["vin_v"], stock["vout_ref_v"], stock["load_step_ohm"]))


@pytest.mark.parametrize("plant", STOCK)
def test_stock_values_give_no_warning(plant):
    assert not R.check(plant, STOCK[plant])


@pytest.mark.parametrize("plant", STOCK)
def test_accepting_the_suggestions_leaves_no_warning(plant):
    rng, flagged = random.Random(20261229), 0
    free = [k for k in STOCK[plant] if k not in ("i_max", "f_sw", "v_dc")]
    for _ in range(1000):
        p = dict(STOCK[plant])
        for k in rng.sample(free, rng.randint(1, min(4, len(free)))):
            p[k] = STOCK[plant][k] * 10 ** rng.uniform(-4, 4)
        if plant == "pmsm":
            p["p"] = max(1, round(p["p"]))
        r = R.check(plant, p)
        flagged += bool(r)
        assert not R.check(plant, {**p, **r.suggested}), p
    assert flagged > 500


@pytest.mark.parametrize("plant", ["dc_motor", "pmsm"])
@pytest.mark.parametrize("factor", [1e3, 1e-3])
def test_a_motor_value_wrong_by_a_thousand_is_noticed(plant, factor):
    for k in STOCK[plant]:
        if (k not in OPERATING or k == "supply") and not (k == "p" and factor < 1):
            assert R.check(plant, {**STOCK[plant], k: STOCK[plant][k] * factor}), k


def test_combinations_are_judged_not_only_values():
    """A resistance and an inductance that are normal in a small motor are not normal in the stock one, and the reverse."""
    small = {"r_a": 2.18, "l_a": 0.24e-3, "psi_e": 0.0234, "j_rotor": 1.03e-6, "u_n": 12, "i_n": 1.25, "supply": 12}   # maxon RE 25
    assert not R.check("dc_motor", small)
    assert [f.rule for f in R.check("dc_motor", {**STOCK["dc_motor"], "r_a": small["r_a"]}).findings][0] == "resistance_drop"


def test_the_value_to_change_is_the_one_the_user_moved():
    assert set(R.check("buck", {**STOCK["buck"], "vin": 1000.0}).suggested) == {"vin"}
    assert set(R.check("buck", {**STOCK["buck"], "vout": 1.0}).suggested) == {"vout"}


def test_nothing_is_said_without_the_values():
    assert not R.check("dc_motor", {}) and not R.check("unknown", {"x": 1}) and not R.check("pmsm", {"p": 3})


@pytest.mark.parametrize("lang", R.LANGS)
def test_every_rule_has_its_words_its_basis_and_its_sources(lang):
    cfg = R.rules()
    for plant, table in cfg["plants"].items():
        assert set(table) == set(R.QUANTITIES[plant])
        for name, r in table.items():
            assert r["label"][lang] and r["why"][lang] and r["basis"] in ("published", "datasheets", "physics", "assumed"), name
            assert r["sources"] and set(r["sources"]) <= set(cfg["sources"]), name
            assert r["basis"] != "assumed" or "spade" in r["sources"], name       # a limit of SPADE's own says so in the panel
            fields = [r["field"]] if isinstance(r.get("field"), str) else r.get("field", [])
            assert all(cfg["fields"][plant][f]["label"][lang] for f in fields), name


def test_the_machines_of_the_design_give_no_warning():
    m = {"r_a": "armature_resistance_ohm", "l_a": "armature_inductance_H", "psi_e": "torque_constant_Nm_per_A", "j_rotor": "rotor_inertia_kg_m2",
         "torque_n": "rated_torque_Nm", "i_n": "rated_current_A", "u_n": "rated_voltage_V"}
    for row in json.loads((DATA / "dc_machines.json").read_text(encoding="utf-8")):
        assert not R.check("dc_motor", {k: row[c] for k, c in m.items() if isinstance(row[c], (int, float))}), row["name"]


def _app(view):
    return AppTest.from_string(f"""
import streamlit as st
from driveflow.viz.views import {view} as v
from driveflow.viz.components.assistant_dock import render_dock
v.render()
render_dock("{view}")
""", default_timeout=120)


PAGES = [("pmsm", "pmsm_r_s", 50.0, "pmsm_run_button"), ("dc_motor", "dc_r_a", 5.0, "dc_run_button"), ("dcdc_converters", "buck_l_uh", 1.0, "buck_run_button")]


@pytest.mark.parametrize("view,key,value,run", PAGES)
def test_the_page_warns_never_blocks_and_takes_the_suggestion(view, key, value, run):
    at = _app(view).run()
    assert not at.exception and U.REPORT not in at.session_state
    at.number_input(key=key).set_value(value).run()
    r = at.session_state[U.REPORT]
    assert not at.exception and r["page"] == view and r["report"].findings
    assert not next(b for b in at.button if b.key == run).disabled
    assert any("The run is not blocked" in c.value for c in at.caption)
    U.accept(at.session_state, r)
    at.run()
    assert not at.exception and U.REPORT not in at.session_state and at.number_input(key=key).value != value


def test_a_slider_with_a_custom_value_takes_the_suggestion():
    at = _app("dc_motor").run()
    at.checkbox(key="dc_omega_ref_custom").check().run()
    at.number_input(key="dc_omega_ref_custom_input").set_value(2000.0).run()
    r = at.session_state[U.REPORT]
    assert [f.rule for f in r["report"].findings] == ["speed_reach"]
    U.accept(at.session_state, r)
    at.run()
    assert not at.exception and U.REPORT not in at.session_state


def test_kept_values_are_not_asked_again_until_they_change():
    at = _app("pmsm").run()
    at.number_input(key="pmsm_r_s").set_value(50.0).run()
    r = at.session_state[U.REPORT]
    U.keep(at.session_state, r["key"])
    at.run()
    assert U.current(at.session_state, "pmsm") is None
    at.slider(key="pmsm_n_steps_slider").set_value(5).run()                 # a value that takes no part in the warning
    assert U.current(at.session_state, "pmsm") is None
    at.number_input(key="pmsm_r_s").set_value(60.0).run()
    assert U.current(at.session_state, "pmsm")
    assert U.current(at.session_state, "dc_motor") is None


@pytest.mark.parametrize("form", U.WIDGETS)
def test_every_field_that_can_be_suggested_has_its_widget(form):
    plant = {"dc_flow": "dc_motor", "dcdc_converters": "buck", "vsc_dpc": "vsc"}.get(form, form)
    known = set(R.rules()["fields"][plant])
    assert set(U.WIDGETS[form]) <= known
    if form != "dc_flow":
        assert set(U.WIDGETS[form]) == known


def test_the_panel_speaks_the_language_of_the_conversation():
    p = {**STOCK["pmsm"], "r_s": 50.0}
    r = {"plant": "pmsm", "report": R.check("pmsm", p), "params": p, "key": "k"}
    en, es = U.content(r, "en"), U.content(r, "es")
    assert en["labels"]["keep"] == "Keep my values" and es["labels"]["keep"] == "Seguir con los míos"
    assert en["suggested"][0]["value"] == es["suggested"][0]["value"] and all(f["usual"] for f in en["findings"])
    assert "answer" in (Path(D.__file__).with_name("assistant_dock") / "dock.js").read_text(encoding="utf-8")


def test_the_ready_made_examples_give_no_warning():
    from driveflow.assistant import examples as X

    seen = 0
    for ex in X.library():
        if ex["kind"] not in ("scenario", "diagnosis"):
            continue
        for kw in ex.get("scenarios") or [ex["params"]]:
            got = R.from_condition(kw.get("plant_config_id", "dc_perm_ex_v2"), kw)
            if got:
                seen += 1
                assert not R.check(*got), ex["id"]
    assert seen >= 5


def test_the_proposal_card_says_it_and_a_usual_proposal_is_unchanged():
    from driveflow.assistant.cards import card_from_tool

    def lines(plant, e):
        return card_from_tool("propose_experiments", {}, {"plant": plant, "controller_type": "PI", "experiments": [e]})[0]["lines"]

    assert not any("UNUSUAL" in x for x in lines("dc_perm_ex_v2", {"omega_ref_rad_s": 150.0}))
    said = [x for x in lines("dc_perm_ex_v2", {"omega_ref_rad_s": 2000.0}) if "UNUSUAL" in x]
    assert len(said) == 1 and "not blocking" in said[0] and "Speed setpoint" in said[0]
    assert any("UNUSUAL" in x for x in lines("buck_v1", {"buck_vin_v": 48.0, "buck_vout_ref_v": 24.0, "buck_parameter_overrides": {"l_h": 1e-6}}))
    assert any("UNUSUAL" in x for x in lines("pmsm_v1", {"pmsm_motor_parameters": {"r_s": 50.0}}))
    assert any("UNUSUAL" in x for x in lines("vsc_dpc_v1", {"reference_magnitude_v": 150.0}))


def test_an_unusual_run_is_the_same_run_as_without_the_rules(monkeypatch):
    """Criterion R5: not blocked, and the configuration and its result do not depend on the warnings."""
    def run():
        at = _app("dcdc_converters").run()
        at.number_input(key="buck_l_uh").set_value(1.0).run()
        next(b for b in at.button if b.key == "buck_run_button").click().run()
        assert not at.exception
        return at.session_state["buck_result"]

    with_rules = run()
    monkeypatch.setattr(U, "watch", lambda *a, **k: None)
    without = run()
    assert with_rules["run"]["config_hash"] == without["run"]["config_hash"] and with_rules["params"] == without["params"]
    assert with_rules["df"].equals(without["df"])
