"""T5: the bench's sensors and what each missing one blocks in Gate 4."""

import copy

import pytest
import yaml

from driveflow.twin.gate import bench, checks

SENSOR_CHECKS = {"G4-current", "G4-voltage", "G4-position", "G4-temperature"}


def _write(tmp_path, d):
    p = tmp_path / "sensors.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    return p


def test_the_shipped_file_is_a_template_that_invents_nothing():
    d = bench.load()
    assert d["status"] == "TEMPLATE" and all(s[f] is None for s in d["sensors"].values() for f in bench.FIELDS)
    declared = {k for k, s in d["sensors"].items() if s["state"] == "declared"}
    assert declared == {"phase_current", "voltage", "accelerometer_triaxial"} and d["sensors"]["voltage"]["measures"] is None


def test_gate_4_says_what_is_missing_and_stays_incomplete(foc_artifact, tmp_path):
    r = checks.run(foc_artifact, "T1", evidence=tmp_path)
    c = {x["id"]: x for x in r["checks"] if x["id"] in SENSOR_CHECKS}
    assert set(c) == SENSOR_CHECKS and all(x["gate"] == 4 and x["status"] == "not_executed" for x in c.values())
    assert "no estimator" in c["G4-position"]["value"] and c["G4-temperature"]["value"].startswith("protection not available")
    assert "bus (mandatory)" in c["G4-voltage"]["value"] and "model" in c["G4-current"]["value"]
    assert r["verdicts"]["bring_up"] == "INCOMPLETE"


def test_a_complete_bench_passes_its_checks_and_still_gives_no_go(foc_artifact, tmp_path):
    d = copy.deepcopy(bench.load())
    for s in d["sensors"].values():
        s.update(state="declared", source="test", model="m", range="r", bandwidth_hz=1.0, channel="c")
    d["sensors"]["voltage"]["measures"] = "bus"
    template = bench.rows(_write(tmp_path, d))
    assert not any(done for *_, done in template)                       # everything filled in, but still a TEMPLATE
    d["status"] = "BENCH"
    r = checks.run(foc_artifact, "T1", evidence=tmp_path, sensors=_write(tmp_path, d))
    assert all(x["status"] == "pass" for x in r["checks"] if x["id"] in SENSOR_CHECKS) and r["verdicts"]["bring_up"] == "INCOMPLETE"
    d["sensors"]["voltage"]["measures"] = "phase"
    assert not {k: done for k, *_, done in bench.rows(_write(tmp_path, d))}["G4-voltage"]


@pytest.mark.parametrize("change", [lambda d: d.update(status="READY"), lambda d: d["sensors"].pop("rotor_position"), lambda d: d["sensors"]["rotor_position"].update(state="declared"), lambda d: d["sensors"]["winding_temperature"].update(model="x")])
def test_a_wrong_file_is_refused_and_passes_nothing(tmp_path, change):
    d = copy.deepcopy(bench.load())
    change(d)
    p = _write(tmp_path, d)
    with pytest.raises(bench.BenchError):
        bench.load(p)
    assert not any(done for *_, done in bench.rows(p))


def test_the_encoder_counts_are_null_until_a_person_writes_them(tmp_path, capsys):
    from driveflow.twin import cli

    assert bench.load()["sensors"]["rotor_position"]["counts_per_turn"] is None
    with pytest.raises(bench.BenchError, match="not chosen"):
        bench.encoder_counts()
    assert cli.main(["run", "--encoder-counts", "bench"]) == 2 and "not chosen" in capsys.readouterr().err
    d = copy.deepcopy(bench.load())
    d["sensors"]["rotor_position"].update(state="declared", source="test", counts_per_turn=4000)
    assert bench.encoder_counts(_write(tmp_path, d)) == 4000
    for wrong in (0, 2.5, "4000", True):
        d["sensors"]["rotor_position"]["counts_per_turn"] = wrong
        with pytest.raises(bench.BenchError):
            bench.load(_write(tmp_path, d))


def test_a_run_uses_the_counts_it_is_given_and_16384_by_default():
    import numpy as np

    from driveflow.twin.experiment import simulate
    from driveflow.twin.profile import MotorProfile

    p = MotorProfile.load("spade_pmsm_stock")
    r = {n: simulate(None, p, 150.0, 20.0, 0.1, encoder_counts=n) for n in (None, 16384, 4000)}
    assert r[None]["metrics"]["encoder_counts"] == 16384 and r[4000]["metrics"]["encoder_counts"] == 4000
    assert np.array_equal(r[None]["signals"]["i_q_a"], r[16384]["signals"]["i_q_a"]) and not np.array_equal(r[None]["signals"]["i_q_a"], r[4000]["signals"]["i_q_a"])
    with pytest.raises(ValueError):
        simulate(None, p, 150.0, 20.0, 0.1, encoder_counts=2)
