"""Plan 2026-12-19, F4: pages opened configured by the assistant (viz/handoff.py), in AppTest. The page shows the notice,
holds the example's values, runs nothing, and "Back to my values" restores the user's; a page opened normally is untouched.
AppTest does not run JS: the browser tests are in tests/browser/test_gui_cross_os.py."""

import textwrap

import pytest
from streamlit.testing.v1 import AppTest

from driveflow.assistant import examples as X


def page(view: str, handoff: dict | None = None, query: str | None = None):
    pre = f"st.session_state.setdefault('assistant_handoff', {handoff!r})" if handoff else ""
    qp = f"st.query_params['example'] = {query!r}" if query else ""
    script = textwrap.dedent(f"""
        import streamlit as st
        if not st.session_state.get('_boot'):
            st.session_state['_boot'] = True
            {pre or 'pass'}
            {qp or 'pass'}
        import driveflow.viz.views.{view} as v
        v.render()
    """)
    return AppTest.from_string(script, default_timeout=180)


def notice(at) -> str:
    return " ".join(i.value for i in at.info)


def req(example):
    return {"page": X.get(example)["page"], "example": example, "scenario": None, "title": "", "applied": False}


CASES = [("dc_motor", "dc_load_20pct", {"dc_omega_ref_slider": 150.0, "dc_load_torque_nm": 3.2, "dc_controller": "PI"}),
         ("dcdc_converters", "buck_load_step", {"buck_vref_slider": 24.0, "buck_load_slider": 6.0, "buck_step_on": True, "buck_step_ohm": 3.0}),
         ("vsc_dpc", "vsc_dpc_80v", {"dpc_magnitude_slider": 80.0, "dpc_duration_slider": 0.1}),
         ("tuning_studio", "tune_pi_current", {"tun_method": "pso", "tun_evals": 48}),
         ("ai_diagnostics", "diag_outer_race", {"ia_fault_type": "outer_race", "ia_omega_ref_slider": 150.0, "ia_domain": "dc_motor"}),
         ("pmsm", "pmsm_mtpa", {})]


@pytest.mark.parametrize("view,example,expect", CASES, ids=[c[0] for c in CASES])
def test_a_configured_page_holds_the_values_shows_the_notice_and_runs_nothing(view, example, expect, tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path))
    at = page(view, req(example)).run()
    assert not at.exception
    assert "Configured by the assistant: " + X.get(example)["title"]["en"] in notice(at)
    for k, v in expect.items():
        assert at.session_state[k] == v, k
    assert not any(k.endswith("_result") and at.session_state[k] is not None for k in at.session_state if isinstance(k, str)), "a page ran on opening"
    back = next(b for b in at.button if b.label == "Back to my values")
    back.click().run()
    assert not at.exception and "Configured by the assistant" not in notice(at)


@pytest.mark.parametrize("view", ["dc_motor", "dcdc_converters", "vsc_dpc", "ai_diagnostics", "tuning_studio", "pmsm"])
def test_a_page_opened_normally_is_untouched(view):
    at = page(view).run()
    assert not at.exception and "Configured by the assistant" not in notice(at)
    assert "assistant_handoff" not in at.session_state


def test_back_to_my_values_restores_what_the_user_had():
    at = page("dc_motor").run()
    at.slider(key="dc_omega_ref_slider").set_value(220.0).run()
    at.session_state["assistant_handoff"] = req("dc_no_load_start")
    at.run()
    assert at.slider(key="dc_omega_ref_slider").value == 150.0
    next(b for b in at.button if b.label == "Back to my values").click().run()
    assert at.slider(key="dc_omega_ref_slider").value == 220.0


def test_the_url_carries_only_an_example_id():
    at = page("vsc_dpc", query="vsc_dpc_80v").run()
    assert not at.exception and at.session_state["dpc_magnitude_slider"] == 80.0
    assert "example" not in at.query_params


def test_an_example_of_another_page_or_an_unknown_one_changes_nothing():
    at = page("vsc_dpc", query="buck_default").run()
    assert "Configured by the assistant" not in notice(at)
    at = page("dc_motor", {"page": "dc_motor", "example": "pmg132_no_load", "scenario": None, "title": "", "applied": False}).run()
    assert "could not be applied" in " ".join(w.value for w in at.warning)  # the PMG 132 is not a plant mode of this page


def test_a_result_condition_opens_with_its_values():
    sc = {"plant_config_id": "dc_perm_ex_v2", "controller_type": "MPC", "omega_ref_rad_s": 120.0, "duration_s": 0.5, "scenario_id": "x"}
    at = page("dc_motor", {"page": "dc_motor", "example": None, "scenario": sc, "title": "run-1", "applied": False}).run()
    assert not at.exception and at.session_state["dc_controller"] == "MPC" and at.session_state["dc_omega_ref_slider"] == 120.0


def test_values_outside_a_slider_go_to_its_custom_box():
    from driveflow.viz import handoff

    v = handoff.widget_values("dc_motor", {"omega_ref_rad_s": 400.0, "duration_s": 1.0})
    assert v["dc_omega_ref_custom"] is True and v["dc_omega_ref_custom_input"] == 400.0 and v["dc_omega_ref_slider"] == 350.0
