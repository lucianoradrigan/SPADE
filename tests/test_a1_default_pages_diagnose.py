"""A1 (decision D2, 2026-12-01): every page that shows a prediction must show one with its own default values. Until
2026-12-01 the DC Motor page defaulted to 300 rad/s, above the promoted classifiers' trained envelope (AI-N40), so its AI
card opened on "Outside the trained range ... no diagnosis". The default is now 150 rad/s (page only: Scenario, datagen
and the data scripts are unchanged). The pages with a prediction are DC Motor (AI card), AI Diagnostics and Monitoring
(classifier-confidence monitor); nothing is changed here except the page defaults themselves."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = str(ROOT / "src" / "driveflow" / "viz" / "app.py")
OUTSIDE = "Outside the trained range"


def _page(name: str) -> AppTest:
    at = AppTest.from_file(APP_PATH, default_timeout=300)
    at.run()
    at.switch_page(f"app_pages/{name}.py").run()
    assert not at.exception
    return at


def _no_outside_box(at: AppTest) -> bool:
    return not any(OUTSIDE in w.value for w in at.warning)


def test_dc_motor_default_speed_is_150_rad_s():
    from driveflow.datagen.scenario import Scenario
    from driveflow.viz.views import dc_motor

    assert dc_motor.DC_DEFAULT_OMEGA_REF == 150.0
    assert Scenario.omega_ref_rad_s == 150.0  # the dataclass default is not touched by A1 (it already was 150)


def test_dc_motor_defaults_show_a_diagnosis():
    at = _page("dc_motor")
    assert at.slider(key="dc_omega_ref_slider").value == 150.0
    at.button(key="dc_run_button").click().run()
    assert not at.exception
    ai = at.session_state["dc_result"]["ai"]
    assert ai and not ai.get("outside_envelope") and ai.get("predicted"), ai
    assert _no_outside_box(at)
    assert not any(m.value == "no diagnosis" for m in at.metric)


def test_ai_diagnostics_defaults_show_a_diagnosis():
    at = _page("ai_diagnostics")
    assert at.slider(key="ia_omega_ref_slider").value == 150.0
    [b for b in at.button if "Generate" in b.label][0].click().run()
    assert not at.exception
    assert _no_outside_box(at)
    assert at.metric, "no prediction with the default values"


def test_monitoring_defaults_show_a_classifier_output():
    at = _page("monitoring")
    at.button(key="lm_run_button").click().run()
    assert not at.exception
    clf = at.session_state["lm_result"]["classifier"]
    assert clf and not clf.get("outside_envelope") and clf.get("predicted"), clf
    assert _no_outside_box(at)
