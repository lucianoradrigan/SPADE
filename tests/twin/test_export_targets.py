"""MT8: artifact, staged projects, board cards and computed support levels."""

import json
import re
import shutil
import subprocess

import numpy as np
import pytest
import yaml

from driveflow.twin import cbridge
from driveflow.twin.export import artifact, vectors
from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.targets import kit, levels, stage

pytestmark = pytest.mark.control
TWIN = REPO_ROOT / "src" / "driveflow" / "twin"


def test_artifact_round_trip(foc_artifact, stock):
    a = artifact.load(foc_artifact)
    assert a["manifest"]["status"] == "candidate" and a["manifest"]["build_mode"] == "DRY_RUN" and a["profile"].sha256 == stock.sha256


@pytest.mark.parametrize("name", ["params.json", "profile.yaml", "spade_params.c", "manifest.json"])
def test_a_changed_file_is_refused(foc_artifact, tmp_path, name):
    folder = tmp_path / "a"
    shutil.copytree(foc_artifact, folder)
    text = (folder / name).read_text(encoding="utf-8")
    (folder / name).write_text(text.replace("DRY_RUN", "RUN") if name == "manifest.json" else text + " ", encoding="utf-8")
    with pytest.raises(artifact.ArtifactError):
        artifact.load(folder)


def test_float_literals_read_back_to_the_same_bits():
    x = np.random.default_rng(0).normal(size=2000).astype(np.float32) * np.float32(10.0) ** np.random.default_rng(1).integers(-20, 20, 2000).astype(np.float32)
    assert all(np.float32(artifact.c_float(v).rstrip("f")) == v for v in x)


def test_vectors_replay_bit_by_bit(foc_artifact):
    a = artifact.load(foc_artifact)
    meas, refs, expected = vectors.record(a, 300)
    assert (cbridge.CoreBatch(a["controller"], 1).replay(meas, refs) == expected).all()


@pytest.mark.skipif(shutil.which("gcc") is None or shutil.which("make") is None, reason="needs gcc and make")
@pytest.mark.parametrize("target", stage.TARGETS)
def test_staged_project_is_self_contained_and_builds_on_a_pc(foc_artifact, tmp_path, target):
    out = stage.stage(target, foc_artifact, tmp_path / target, steps=300, episodes=0)
    text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in out.rglob("*") if p.suffix in (".c", ".h", ".py", ".txt", ".cmd") or p.name == "Makefile")
    assert str(REPO_ROOT) not in text
    assert bool(list(out.rglob("spade_dnet*"))) == (target != "c2000")          # the C2000 runs only the accumulator
    if target == "c2000":
        r = subprocess.run(["make", "host"], cwd=out, capture_output=True, text=True)
        assert r.returncode == 0 and "enable_mismatches=0" in r.stdout, r.stdout + r.stderr
    elif target == "rpi5":
        assert subprocess.run(["make"], cwd=out, capture_output=True).returncode == 0
        assert subprocess.run(["python3", "-c", "import ast,sys; ast.parse(open('supervisor.py').read())"], cwd=out).returncode == 0
    else:
        core = out / "components" / "spade_core"
        assert subprocess.run(["bash", "-c", "gcc -std=c99 -ffp-contract=off -c *.c"], cwd=core, capture_output=True).returncode == 0


def test_stage_does_not_write_over_a_foreign_folder(foc_artifact, tmp_path):
    (tmp_path / "mine.txt").write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError):
        stage.stage("rpi5", foc_artifact, tmp_path, steps=10)


def test_nothing_in_the_twin_can_load_a_board():
    """No flashing tool, no debugger and no serial port is called from the package."""
    banned = re.compile(r"dslite|loadti|esptool(?![^\n]*merge_bin)|idf\.py[^\n]{0,20}flash|import serial\b|serial\.Serial|/dev/tty(USB|ACM)\d")
    for p in TWIN.rglob("*"):
        if p.suffix in (".py", ".c", ".h", ".sh") or p.name in ("Makefile", "CMakeLists.txt"):
            assert not banned.search(p.read_text(encoding="utf-8")), p


def test_dryrun_never_connects_the_gates():
    text = (TWIN / "targets/c2000/main_dryrun.c").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    assert "NOT EXECUTED ON THE BOARD" in text and "EPWM_forceTripZoneEvent" in code
    assert not re.search(r"GPIO_setPinConfig\s*\(\s*GPIO_\d+_EPWM", code)


# ------------------------------------------------------------------------------ cards and levels
@pytest.mark.parametrize("target", levels.FILES)
def test_card_facts_have_a_source(target):
    c = levels.card(target)
    assert all(f["source"] for f in c["facts"].values()) and c["safety"] and {i["state"] for i in c["interfaces"]} <= set(levels.STATES)


def test_a_card_cannot_declare_its_level(tmp_path, monkeypatch):
    d = yaml.safe_load((levels.CARDS / levels.FILES["rpi5"]).read_text(encoding="utf-8")) | {"level": "Board-measured"}
    (tmp_path / levels.FILES["rpi5"]).write_text(yaml.safe_dump(d), encoding="utf-8")
    monkeypatch.setattr(levels, "CARDS", tmp_path)
    with pytest.raises(levels.CardError):
        levels.card("rpi5")


def test_level_needs_every_lower_step_and_current_sources(tmp_path):
    get = lambda: levels.level("esp32s3", tmp_path)["level"]
    assert get() == "Described"
    levels.write_evidence("esp32s3", "Emulated", True, {}, "t", tmp_path)
    assert get() == "Described"                                      # the lower steps are missing
    levels.write_evidence("esp32s3", "Host-tested", True, {}, "t", tmp_path)
    assert get() == "Host-tested"
    levels.write_evidence("esp32s3", "Cross-compiled", True, {}, "t", tmp_path)
    assert get() == "Emulated"
    p = levels.evidence_path("esp32s3", "Host-tested", tmp_path)
    p.write_text(json.dumps(json.loads(p.read_text(encoding="utf-8")) | {"core_sha256": "0" * 64}), encoding="utf-8")
    assert get() == "Described"                                      # evidence of older sources
    levels.write_evidence("esp32s3", "Host-tested", False, {}, "t", tmp_path)
    assert get() == "Described"


def test_no_board_is_measured_in_this_round():
    assert all(levels.level(t)["level"] != "Board-measured" for t in levels.FILES)


# ------------------------------------------------------------------------------ measurement kit
def _report(kit_info, cycles=4000, err=0, name=None):
    return (f"SPADE-TWIN-BEGIN artifact={name or kit_info['artifact_id']} steps={kit_info['steps']} sysclk=200000000 mode=0\nCTRL max_cycles={cycles} at=7 min_cycles=3000 mean_cycles=3500\n"
            f"RESIDUAL max_cycles=900\nPARITY max_duty_err_bits={err} enable_mismatches=0\nSPADE-TWIN-END\n")


def test_kit_sheet_is_empty_and_the_log_becomes_evidence(foc_artifact, tmp_path, monkeypatch):
    monkeypatch.setattr(kit.Path, "home", lambda: tmp_path)          # no cl2000: only the host part
    info = kit.create(foc_artifact, tmp_path / "kit", steps=200)
    assert not info["replay_built"]
    text = (tmp_path / "kit" / "SHEET.md").read_text(encoding="utf-8")
    assert "Nothing in this file has been measured on the board" in text and "| 1 | | | | | | | | | | | |" in text and "NOT built here" in text
    log, ev = tmp_path / "log.txt", tmp_path / "ev"
    log.write_text("garbage\n" + _report(info) * 3 + "SPADE-TWIN-BEGIN art", encoding="utf-8")
    r = kit.read_log(tmp_path / "kit", log, ev)
    assert r["pass"] and r["reports"] == 3 and r["worst_us"] == pytest.approx(20.0)
    log.write_text(_report(info, cycles=12000), encoding="utf-8")
    assert not kit.read_log(tmp_path / "kit", log, ev)["pass"]
    for bad in (_report(info, name="foc-000000000000"), "nothing"):
        log.write_text(bad, encoding="utf-8")
        with pytest.raises(ValueError):
            kit.read_log(tmp_path / "kit", log, ev)


def test_the_kit_report_format_is_the_one_of_the_firmware():
    src = (TWIN / "targets/c2000/main_replay.c").read_text(encoding="utf-8")
    for token in ("SPADE-TWIN-BEGIN artifact=", " steps=", " sysclk=", " mode=", "max_cycles=", " at=", " min_cycles=", " mean_cycles=", "max_duty_err_bits=", " enable_mismatches=", "SPADE-TWIN-END"):
        assert token in src, token


def test_a_missing_temperature_is_never_a_healthy_reading(foc_artifact, stock):
    """T5: without a sensor the core is told so, and nobody fills the gap with a constant."""
    from driveflow.twin.plant.twin_plant import Conditions, TwinPlant
    from driveflow.twin.sil import _supervisor_module

    if not cbridge.available()[0]:
        pytest.skip(cbridge.available()[1])
    a, m = artifact.load(foc_artifact), TwinPlant().reset(stock, Conditions(1, omega0_rad_s=50.0)).measured
    for temp, flag, trips in ((np.nan, 0, ["nan"]), (np.nan, cbridge.FLAG_NO_TEMP, []), (900.0, 0, ["overtemperature"]), (900.0, cbridge.FLAG_NO_TEMP, [])):
        core, meas = artifact.core(a), cbridge.pack_measured(m, flag)
        meas["temp_c"] = temp
        core.step_packed(meas, 50.0)
        assert cbridge.trip_names(core.field("trips")[0]) == trips, (temp, flag)
    board, dry = ((TWIN / "targets/c2000" / f).read_text(encoding="utf-8") for f in ("board_map.h", "main_dryrun.c"))
    assert "#define MAP_TEMP_PRESENT 0" in board and "m.temp_c = NAN" in dry and "SPADE_FLAG_NO_TEMP" in dry and "overtemperature=protection_not_available" in dry
    sup = _supervisor_module().Supervisor(None)
    for _ in range(200):
        sup.step(100.0, {"score": 0.2})
    assert "protection not available" in sup.health["temperature"] and sup.health["temp_slope_c_per_s"] is None
