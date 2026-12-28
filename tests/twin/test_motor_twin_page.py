"""MT11: the Motor Twin page (AppTest; the 3D scene has its own browser test) and its two jobs."""

import json
import re
import shutil

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from driveflow.jobs.handlers import HANDLERS, JobContext, handler_for
from driveflow.runs.schemas import ExperimentSpec, SpadeError
from driveflow.twin import library
from driveflow.twin.profile import REPO_ROOT
from driveflow.viz.components import motor_twin_scene as scene

APP = str(REPO_ROOT / "src/driveflow/viz/app.py")


@pytest.fixture
def workspace_artifact(foc_artifact, tmp_path, monkeypatch):
    """An artifact in a temporary workspace, so the tests do not depend on what is installed."""
    shutil.copytree(foc_artifact, tmp_path / "ws" / "test_foc")
    monkeypatch.setattr(library, "WORKSPACE", tmp_path / "ws")
    monkeypatch.setattr(library, "SHIPPED", tmp_path / "none")
    monkeypatch.setattr(library, "REPO_ROOT", tmp_path)
    return "ws/test_foc"


def open_page():
    at = AppTest.from_file(APP, default_timeout=180).run()
    return at.switch_page("app_pages/motor_twin.py").run()


def text(at) -> str:
    return "\n".join(str(getattr(e, "value", None) or getattr(e, "body", "") or "") for k in ("markdown", "caption", "info", "warning", "error", "html") for e in at.get(k))


def test_page_opens_simulates_and_labels_everything():
    at = open_page()
    assert not at.exception and "NO MOTOR ENERGIZED" in text(at)
    at.button(key="twin_run_button").click().run()
    assert not at.exception and "SIMULATED" in text(at) and "uncalibrated" in text(at)
    assert at.button(key="twin_run_button").disabled            # the same configuration is not run twice
    assert not re.search(r"production ready|hardware verified|\blive\b", re.sub(r"<[^>]+>", " ", text(at)), re.I)


def test_an_open_phase_trips_and_the_page_says_so():
    at = open_page()
    at.selectbox(key="twin_fault").set_value("open_phase").run()
    at.button(key="twin_run_button").click().run()
    assert not at.exception and any("open phase" in e.value for e in at.error)


def test_gate_tab_never_offers_a_go_for_a_real_motor(workspace_artifact):
    at = open_page()
    assert not at.exception
    t = text(at)
    assert "Simulation: INCOMPLETE" in t and "Bring-up: INCOMPLETE" in t and "No verdict on this page allows a motor to be energized" in t


# ------------------------------------------------------------------------------ jobs
def context(kind, params, tmp):
    files = {}
    return JobContext(spec=ExperimentSpec.create(kind, params=params), run_id="r", log=lambda m: None, progress=lambda *a: None, cancel_requested=lambda: False, write_artifact=lambda n, b: files.setdefault(n, b) and {}), files


def test_sweep_job_gives_one_entry_per_motor(workspace_artifact, tmp_path):
    ctx, _ = context("twin_sweep", {"artifact": workspace_artifact, "conditions": 6}, tmp_path)
    handler_for("twin_sweep").validate(ctx.spec)
    r = HANDLERS["twin_sweep"].fn(ctx)
    assert [c["index"] for c in r.conditions] == list(range(6)) and all(c["status"] == "ok" for c in r.conditions) and r.metrics["E1_pass"] and r.origin == "SIMULATED"


@pytest.mark.parametrize("params", [{"conditions": 5, "partition": "test"}, {"conditions": 0}, {"conditions": 2000}, {"artifact": "../../etc"}, {"artifact": ""}])
def test_sweep_job_refuses_test_and_unknown_artifacts(workspace_artifact, params):
    with pytest.raises(SpadeError):
        handler_for("twin_sweep").validate(ExperimentSpec.create("twin_sweep", params={"artifact": workspace_artifact, **params}))


def test_gate_job_writes_the_report_and_not_the_artifact(workspace_artifact, tmp_path):
    before = sorted(p.name for p in (tmp_path / "ws/test_foc").rglob("*"))
    ctx, files = context("twin_gate", {"artifact": workspace_artifact, "topology": "T2"}, tmp_path)
    r = HANDLERS["twin_gate"].fn(ctx)
    assert set(files) == {"gate_report.json", "gate_report.md"} and r.metrics["simulation"] == "INCOMPLETE"
    assert json.loads(files["gate_report.json"])["topology"] == "T2" and sorted(p.name for p in (tmp_path / "ws/test_foc").rglob("*")) == before


# ------------------------------------------------------------------------------ scene files and data
def test_scene_assets_are_local_licensed_and_small():
    cfg = scene.scene_config()
    for m in cfg["models"].values():
        p = scene.ASSETS / m["file"]
        assert p.is_file() and p.stat().st_size <= scene.MAX_MODEL_BYTES and p.read_bytes()[:4] == b"glTF"
    assert {p.name for p in (REPO_ROOT / "licenses/motor_twin").glob("*")} >= {"LICENSE-models.txt", "LICENSE-control_rpi5.txt", "LICENSE-three.txt"}
    code = (scene.ASSETS / "three.bundle.min.js").read_text(encoding="utf-8") + "".join(p.read_text(encoding="utf-8") for p in scene._DIR.glob("*"))
    assert set(re.findall(r"https?://[\w./-]+", code)) <= {"http://www.w3.org/1999/xhtml"}


def test_scene_receives_the_arrays_of_the_charts():
    sig = {k: np.linspace(0, 1, 7) + n for n, k in enumerate(scene.SIGNALS)}
    p = scene.scene_props("r1", sig, "rpi5", {"name": "x"}, {"current_a": 1, "temp_c": [40, 155]}, {"kind": "encoder_offset", "name": "Encoder offset", "at_s": 0.5, "phase": 0})
    assert all(p["run"][k] == sig[k].tolist() for k in scene.SIGNALS) and p["fault"]["part"] == "encoder" and set(p["models"]) == {"motor", "drive", "rpi5"}
    assert p["models"]["motor"] is None                                # without a server there is no URL: the scene draws plain boxes


def test_every_fault_has_a_place_in_the_scene():
    from driveflow.twin.plant.faults import KINDS

    assert set(scene.scene_config()["fault_parts"]) == set(KINDS)


def test_v2_the_scene_changes_no_result(foc_artifact, tmp_path, monkeypatch):
    """The run and the gate report are the same without the scene, with it, and with another 3D model."""
    import hashlib

    from driveflow.twin.gate import checks
    from driveflow.viz.adapters import motor_twin_adapter as twin

    def digest():
        sig = twin.run(None, 120.0, 30.0, 0.3)["signals"]
        gate = json.dumps(checks.run(foc_artifact, "T2", evidence=tmp_path), sort_keys=True)
        return hashlib.sha256(b"".join(sig[k].tobytes() for k in sorted(sig)) + gate.encode()).hexdigest(), sig

    before, sig = digest()
    args = ("r", sig, "c2000", {"name": "x"}, twin.scales(), None)
    scene.scene_props(*args)
    other = tmp_path / "scene.yaml"
    other.write_text(scene.SCENE.read_text(encoding="utf-8").replace("motor_industrial.glb", "drive_vfd.glb").replace("scale: 1.0", "scale: 2.0"), encoding="utf-8")
    assert digest()[0] == before
    monkeypatch.setattr(scene, "SCENE", other)
    assert scene.scene_props(*args)["scene"]["models"]["motor"]["file"] == "drive_vfd.glb" and digest()[0] == before


def test_without_a_compiler_the_page_works_and_says_what_changes(workspace_artifact, monkeypatch):
    """Windows, or a computer without gcc: the Python controller runs, and nothing claims the C core or its protections."""
    from driveflow.twin import cbridge

    monkeypatch.setattr(cbridge, "available", lambda: (False, "gcc is not installed"))
    monkeypatch.setattr(cbridge, "library", lambda: pytest.fail("the C core was used"))
    at = open_page()
    assert not at.exception and "without the protections" in text(at)
    at.selectbox(key="twin_fault").set_value("open_phase").run()
    at.button(key="twin_run_button").click().run()
    assert not at.exception and "Python reference controller, without protections" in text(at) and "C core compiled for this computer" not in text(at)
    assert not at.error
    at.button(key="twin_detector_button").click().run()
    assert not at.exception and "No diagnosis" in text(at) and "gcc is not installed" in text(at)
    at.segmented_control(key="twin_compare_mode").set_value("Boards").run()
    assert not at.exception and "Not available here" in text(at)


def test_the_detector_of_the_shipped_artifact_is_the_network_and_states_its_margin():
    from driveflow.twin import cbridge

    if not cbridge.available()[0]:
        pytest.skip(cbridge.available()[1])
    at = open_page()
    at.selectbox(key="twin_controller").set_value(next(o for o in at.selectbox(key="twin_controller").options if o.startswith("foc") and "tuned" not in o)).run()
    at.selectbox(key="twin_fault").set_value("open_phase").run()
    at.button(key="twin_run_button").click().run()
    at.button(key="twin_detector_button").click().run()
    t = text(at)
    assert not at.exception and "AI SUGGESTION" in t and "Change detected" in t
    assert "detector network (C code, 1,584 MAC)" in t and "92.3 %" in t and "86.7 to 95.6 %" in t and "backup thresholds" in t


def test_without_current_the_page_gives_no_opinion():
    from driveflow.twin import cbridge

    if not cbridge.available()[0]:
        pytest.skip(cbridge.available()[1])
    at = open_page()
    at.selectbox(key="twin_controller").set_value(next(o for o in at.selectbox(key="twin_controller").options if o.startswith("foc") and "tuned" not in o)).run()
    load = next(s for s in at.slider if s.key == "twin_load_slider")
    load.set_value(load.min).run()
    at.button(key="twin_run_button").click().run()
    at.button(key="twin_detector_button").click().run()
    t = text(at)
    assert not at.exception and "Not evaluated: current too low" in t and "No change detected" not in t and "Change detected" not in t
