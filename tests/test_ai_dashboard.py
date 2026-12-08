"""AppTest-driven smoke tests for the AI Diagnostics page (formerly the IA phase (docs/design_ai_layer_transversal.md Sec. 5.1,
Sec. 8 step 7): the landing page exposes an "Enter Fase IA" card, and entering it + generating a
sample run renders without exceptions for both domains. Each panel's state (a real result vs. a
"not registered" info message) is checked against whatever driveflow.ai.registry actually has
promoted at test time -- not a fixed assumption about registry contents, since that is real repo
state that legitimately changes as more models get trained/promoted (see
docs/design_ai_layer_transversal.md's status note for what is registered as of a given commit).
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from driveflow.ai.registry import RegistryError, resolve
from driveflow.sim.vsc_system import MIN_STABLE_LOAD_RESISTANCE_OHM
from driveflow.viz.views.ai_diagnostics import channel_upload_template_df as _channel_upload_template_df
from driveflow.viz.dpc_upload_validation import validate_dc_motor_upload, validate_vsc_dpc_forecast_upload

#: AppTest.from_file resolves a relative path against the CALLER's directory, not cwd -- absolute
#: to avoid that surprise.
APP_PATH = str(Path(__file__).resolve().parents[1] / "src" / "driveflow" / "viz" / "app.py")


def _open():
    at = AppTest.from_file(APP_PATH, default_timeout=120)
    at.run()
    at.switch_page("app_pages/ai_diagnostics.py").run()
    return at


def _open_edge():
    at = AppTest.from_file(APP_PATH, default_timeout=120)
    at.run()
    at.switch_page("app_pages/edge_deployment.py").run()
    return at


def _is_registered(domain: str, block: str) -> bool:
    try:
        resolve(domain, "pc", block)
        return True
    except RegistryError:
        return False


class TestEnterIaPhase:
    def test_renders_without_exceptions(self):
        at = _open()
        assert not at.exception
        assert at.selectbox(key="ia_domain").value == "dc_motor"


class TestGenerateSampleRun:
    @pytest.mark.parametrize("domain", ["dc_motor", "vsc_dpc"])
    def test_panels_match_registry_state(self, domain):
        at = _open()
        at.selectbox(key="ia_domain").set_value(domain).run()
        at.button(key="ia_generate").click().run()
        assert not at.exception

        info_texts = " ".join(el.value for el in at.info)
        if _is_registered(domain, "classifier"):
            assert "No classifier is registered" not in info_texts
        else:
            assert "No classifier is registered" in info_texts
        if _is_registered(domain, "regressor"):
            assert "No regressor is registered" not in info_texts
        else:
            assert "No regressor is registered" in info_texts


class TestSampleRunControlsAreReal:
    """Regression test for the sample-run sidebar actually being parametrized (not a single
    hardcoded run) -- covers the "generar sample run muy simple, no deja modificar nada" gap:
    domain-specific widgets must exist, and changing one must change the generated data."""

    def _rows_caption_count(self, at) -> int:
        text = next(el.value for el in at.caption if "row(s) available for evaluation" in el.value)
        return int(text.split()[0])

    def test_dc_motor_exposes_fault_speed_and_severity_widgets(self):
        at = _open()
        assert not at.exception
        assert at.selectbox(key="ia_fault_type").options == ["healthy", "outer_race", "inner_race", "ball", "cage"]
        # Sec. 4's default speed setpoint (Fase A's own default, GEM's real nominal ω) --
        # NOT Scenario's own dataclass default (150.0), see ai_dashboard.py's
        # _DC_MOTOR_DEFAULT_OMEGA_REF_RAD_S comment.
        assert at.slider(key="ia_omega_ref_slider").value == 150.0  # 2026-11-16 (D2): the default moved from 300 to 150 rad/s (AI-N40)
        # "healthy" is the default -- severity sliders only render for an actual fault.
        at.selectbox(key="ia_fault_type").set_value("outer_race").run()
        assert not at.exception
        assert at.slider(key="ia_elec_severity_slider") is not None
        assert at.slider(key="ia_mech_severity_slider") is not None

    def test_vsc_dpc_exposes_load_resistance_and_reference_widgets(self):
        at = _open()
        at.selectbox(key="ia_domain").set_value("vsc_dpc").run()
        assert not at.exception
        r_slider = at.slider(key="ia_load_r_slider")
        assert r_slider.min == pytest.approx(MIN_STABLE_LOAD_RESISTANCE_OHM, abs=1e-3)
        assert at.slider(key="ia_ref_mag_slider") is not None
        assert at.slider(key="ia_ref_omega_slider") is not None

    def test_changing_duration_changes_the_generated_row_count(self):
        at = _open()
        at.slider(key="ia_duration_slider").set_value(0.1).run()
        at.button(key="ia_generate").click().run()
        assert not at.exception
        short_rows = self._rows_caption_count(at)

        at.slider(key="ia_duration_slider").set_value(0.6).run()
        at.button(key="ia_generate").click().run()
        assert not at.exception
        long_rows = self._rows_caption_count(at)

        assert long_rows > short_rows

    def test_duration_custom_value_escape_hatch_goes_past_the_slider_max(self):
        """The slider alone tops out at 1.0s -- the "Custom value" checkbox must allow going
        past that, same as Fase A/B, so a value the slider itself could never reach still
        produces more rows than the slider's own max."""
        at = _open()
        at.slider(key="ia_duration_slider").set_value(1.0).run()  # slider's own max
        at.button(key="ia_generate").click().run()
        rows_at_slider_max = self._rows_caption_count(at)

        at.checkbox(key="ia_duration_custom").set_value(True).run()
        at.number_input(key="ia_duration_custom_input").set_value(1.5).run()
        at.button(key="ia_generate").click().run()
        assert not at.exception
        assert self._rows_caption_count(at) > rows_at_slider_max


class TestUploadFormatHelp:
    """Regression test for the "Upload a file" data source not specifying its expected format
    or giving an example -- the gap flagged directly ("falta especificar el formato, o dar un
    ejemplo de formato")."""

    @pytest.mark.parametrize("domain", ["dc_motor", "vsc_dpc"])
    def test_shows_format_expander_and_example_downloads(self, domain):
        at = _open()
        at.selectbox(key="ia_domain").set_value(domain).run()
        at.radio(key="ia_source").set_value("Upload a file").run()
        assert not at.exception
        expander_labels = [el.label for el in at.expander]
        assert "Required format" in expander_labels
        assert at.download_button(key=f"ia_template_csv_{domain}") is not None
        assert at.download_button(key=f"ia_template_json_{domain}") is not None

    @pytest.mark.parametrize(
        "domain,validator",
        [("dc_motor", validate_dc_motor_upload), ("vsc_dpc", validate_vsc_dpc_forecast_upload)],
    )
    def test_example_template_round_trips_through_its_own_validator(self, domain, validator):
        """The example must itself be accepted by the exact validator the upload path runs --
        otherwise "here's the format" would be actively misleading. Guards specifically against
        including an always-NaN candidate channel (dc_motor's current_s/current_t, single-phase
        model) in the template: that would make _coerce_numeric drop every row."""
        template_df = _channel_upload_template_df(domain)
        assert not template_df.empty
        clean_df, _, messages = validator(template_df)
        assert clean_df is not None, messages
        assert len(clean_df) == len(template_df)
        assert not any(level == "error" for level, _ in messages)


def _has_tflite(domain: str, tier: str, block: str) -> bool:
    try:
        run_dir = resolve(domain, tier, block)
    except RegistryError:
        return False
    return (run_dir / "model.tflite").exists()


class TestEdgeDeploymentDownloads:
    """Regression test for the gap flagged directly: the real, distilled+exported .tflite
    artifacts (Sec. 8 step 8) existed on disk but were never reachable from the tab -- a user
    could evaluate the PC-tier model here but had no way to get the Raspberry Pi 5/ESP32 files
    onto real hardware. Checked against whatever the registry actually has (like
    TestGenerateSampleRun above), not a fixed assumption."""

    @pytest.mark.parametrize("domain", ["dc_motor", "vsc_dpc"])
    def test_renders_without_exceptions(self, domain):
        at = _open_edge()
        at.selectbox(key="edge_domain").set_value(domain).run()
        assert not at.exception

    def test_warns_the_downloads_are_fixed_not_derived_from_the_sample_run_sidebar(self):
        """Direct answer to "does the downloaded model depend on the sample-run parameters?" --
        no, it's the fixed promoted artifact regardless of fault type/load resistance/etc.; that
        must be stated in the UI itself, not just known by whoever built it."""
        at = _open_edge()
        assert not at.exception
        caption_texts = " ".join(el.value for el in at.caption).lower()
        assert "not re-generated from the sample-run controls" in caption_texts

    @pytest.mark.parametrize(
        "domain,tier,block",
        [(d, t, b) for d in ["dc_motor", "vsc_dpc"] for t in ["rpi5", "esp32"] for b in ["classifier", "regressor"]],
    )
    def test_download_button_matches_real_tflite_availability(self, domain, tier, block):
        at = _open_edge()
        at.selectbox(key="edge_domain").set_value(domain).run()
        if {"classifier": "Fault classifier", "regressor": "Forecaster"}[block] not in at.selectbox(key="edge_block").options:
            assert not _has_tflite(domain, tier, block)
            return
        at.selectbox(key="edge_block").set_value(block).run()
        assert not at.exception

        button_key = f"ia_edge_dl_{domain}_{tier}_{block}"
        buttons = {el.key: el for el in at.download_button}
        if _has_tflite(domain, tier, block):
            assert button_key in buttons, f"expected a download button for {domain}/{tier}/{block}"
        else:
            assert button_key not in buttons
