"""T5: the bench's sensors and what each missing one blocks in Gate 4."""

import copy

import pytest
import yaml

from driveflow.twin.gate import bench, checks

SENSOR_CHECKS = {"G4-current", "G4-voltage", "G4-position", "G4-temperature", "G4-bus"}


def _write(tmp_path, d):
    p = tmp_path / "sensors.yaml"
    p.write_text(yaml.safe_dump(d), encoding="utf-8")
    return p


def test_the_shipped_file_is_a_template_that_invents_nothing():
    d = bench.load()
    assert d["status"] == "TEMPLATE" and all(s[f] is None for s in d["sensors"].values() for f in bench.FIELDS)
    s, b = d["sensors"], d["supply"]["braking_resistor"]
    assert all(x["state"] == "declared" for x in s.values())                                     # Luciano, 2026-12-26 and 2026-12-27
    assert s["voltage"]["measures"] == "bus" and s["voltage"]["phases"] is False and s["temperature"]["measures"] == "winding"
    assert s["rotor_position"]["type"] == "incremental encoder with index" and s["rotor_position"]["counts_per_turn"] is None and s["rotor_position"]["preferred_counts"] == 10000
    assert b["state"] == "declared" and b["acts_below_overvoltage_pct"] == 13 and all(b[f] is None for f in bench.RESISTOR)
    assert d["supply"]["absorbs_energy"] is None and d["supply"]["bus_capacitance_f"] is None


def test_gate_4_says_what_is_missing_and_stays_incomplete(foc_artifact, tmp_path):
    r = checks.run(foc_artifact, "T1", evidence=tmp_path)
    c = {x["id"]: x for x in r["checks"] if x["id"] in SENSOR_CHECKS}
    assert set(c) == SENSOR_CHECKS and all(x["gate"] == 4 and x["status"] == "not_executed" for x in c.values())
    assert "counts per turn" in c["G4-position"]["value"] and "incremental encoder" in c["G4-position"]["value"]
    assert c["G4-temperature"]["value"].startswith("protection not available yet") and "model" in c["G4-temperature"]["value"]
    assert "model" in c["G4-voltage"]["value"] and "model" in c["G4-current"]["value"]
    assert all(x in c["G4-bus"]["value"] for x in ("braking resistor declared", "activation voltage", "resistance", "power", "bus capacitance")) and "under 373 V" in c["G4-bus"]["limit"]
    assert next(x for x in r["checks"] if x["id"] == "G4-alignment")["status"] == "not_executed"
    assert r["verdicts"]["bring_up"] == "INCOMPLETE"


def _complete():
    d = copy.deepcopy(bench.load())
    for s in d["sensors"].values():
        s.update(state="declared", source="test", model="m", range="r", bandwidth_hz=1.0, channel="c")
    d["sensors"]["rotor_position"]["counts_per_turn"], d["sensors"]["temperature"]["measures"] = 4000, "winding"
    d["supply"]["bus_capacitance_f"] = 1e-3
    d["supply"]["braking_resistor"].update(activation_v=360.0, resistance_ohm=1.0, power_w=1.0)
    return d


def _done(tmp_path, d):
    p = _write(tmp_path, d)
    return {k: done for k, *_, done in bench.rows(p)} | {"G4-bus": bench.bus_row(373.0, p)[2]}


def test_a_complete_bench_passes_its_checks_and_still_gives_no_go(foc_artifact, tmp_path):
    d = _complete()
    assert not any(_done(tmp_path, d).values())                         # everything filled in, but still a TEMPLATE
    d["status"] = "BENCH"
    r = checks.run(foc_artifact, "T1", evidence=tmp_path, sensors=_write(tmp_path, d))
    assert all(x["status"] == "pass" for x in r["checks"] if x["id"] in SENSOR_CHECKS) and r["verdicts"]["bring_up"] == "INCOMPLETE"
    assert next(x for x in r["checks"] if x["id"] == "G4-alignment")["status"] == "not_executed"   # no file can declare it done


@pytest.mark.parametrize("cid, change", [
    ("G4-voltage", lambda d: d["sensors"]["voltage"].update(measures="phase")), ("G4-temperature", lambda d: d["sensors"]["temperature"].update(measures=None)),
    ("G4-temperature", lambda d: d["sensors"]["temperature"].update(measures="housing")), ("G4-position", lambda d: d["sensors"]["rotor_position"].update(counts_per_turn=None)),
    ("G4-bus", lambda d: d["supply"]["braking_resistor"].update(activation_v=373.0)), ("G4-bus", lambda d: d["supply"]["braking_resistor"].update(power_w=None)), ("G4-bus", lambda d: d["supply"].update(bus_capacitance_f=None)),
    ("G4-bus", lambda d: d["supply"].update(absorbs_energy=False, braking_resistor={"state": "not_declared", "source": None}))])
def test_one_missing_or_wrong_part_blocks_only_its_check(tmp_path, cid, change):
    d = _complete() | {"status": "BENCH"}
    change(d)
    assert [k for k, done in _done(tmp_path, d).items() if not done] == [cid]


def test_a_supply_that_absorbs_energy_needs_no_resistor_and_the_phases_are_optional(tmp_path):
    d = _complete() | {"status": "BENCH"}
    d["supply"].update(absorbs_energy=True, braking_resistor={"state": "not_declared", "source": None})
    assert all(_done(tmp_path, d).values()) and d["sensors"]["voltage"]["phases"] is False


@pytest.mark.parametrize("change", [lambda d: d.update(status="READY"), lambda d: d["sensors"].pop("rotor_position"), lambda d: d["sensors"]["rotor_position"].update(source=None), lambda d: d["sensors"]["temperature"].update(state="not_declared", source=None, model="x"),
                                    lambda d: d["sensors"]["temperature"].update(measures="air"), lambda d: d.pop("supply"), lambda d: d["supply"]["braking_resistor"].update(resistance_ohm=-1.0), lambda d: d["supply"]["braking_resistor"].update(source=None)])
def test_a_wrong_file_is_refused_and_passes_nothing(tmp_path, change):
    d = copy.deepcopy(bench.load())
    change(d)
    p = _write(tmp_path, d)
    with pytest.raises(bench.BenchError):
        bench.load(p)
    assert not any(done for *_, done in bench.rows(p)) and not bench.bus_row(373.0, p)[2]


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
