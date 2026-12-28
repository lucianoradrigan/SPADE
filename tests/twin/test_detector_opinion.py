"""Where the detector gives an opinion (finding AI-N88): one rule for the page and the test bench, and the wait of AI-N89."""

import json

import pytest

from driveflow.twin import cbridge, opinion
from driveflow.twin.library import SHIPPED
from driveflow.twin.profile import REPO_ROOT
from driveflow.viz.adapters import motor_twin_adapter as twin
from driveflow.viz.adapters import testbench_adapter as bench

needs_gcc = pytest.mark.skipif(not cbridge.available()[0], reason="needs gcc")


def test_the_limits_are_the_ones_that_were_measured():
    d, c = json.loads((REPO_ROOT / "docs/audit/motor_twin/w9_detector_current.json").read_text(encoding="utf-8")), opinion.limits()
    assert d["K18"] == {"pass": True, "limit_a": c["min_iq_a"]} and c["min_iq_a"] == 10.0 and c["weak_below_iq_a"] == 30.0
    assert [b["band"] for b in d["by_band"]] == c["bands"]
    for n, b in enumerate(d["by_band"]):
        assert c["false_alarms_pct"][n] == pytest.approx(100 * b["false_alarm"]["rate"], abs=0.051)
        for k, v in b["detection"].items():
            assert c["detected_pct"][k][n] == pytest.approx(100 * v["rate"], abs=0.051)
    judged = [b for b in d["by_band"][3:]]
    assert all(b["machines"] >= 300 and b["over"] <= 0.02 * b["windows"] for b in judged)


def test_the_rule_at_its_edges():
    assert opinion.refusal(9.9, 200) == opinion.refusal(-9.9, -200) == "Not evaluated: current too low"
    assert opinion.refusal(10.0, 200) is None and opinion.refusal(-60, -200) is None
    assert "speed" in opinion.refusal(60, 285) and "speed" in opinion.refusal(60, 10)
    assert opinion.weak(9.0) is None and "resistance asymmetry" in opinion.weak(10.0) and "gain error" in opinion.weak(29.9) and opinion.weak(30.0) is None


def result(reference, currents, scores):
    return {"scores": [(0.1 * n, s) for n, s in enumerate(scores)], "thresholds": [0.1] * len(scores), "i_q_a": currents, "i_q_reference_a": reference, "alarm_s": None}


def test_the_page_hides_every_window_without_an_opinion():
    low = twin.with_limits(result(5.0, [5.0, 5.0], [2.0, 2.0]), 200)
    assert low["scores"] == [] and low["alarm_s"] is None and low["not_evaluated"] == opinion.LOW_CURRENT and low["weak"] is None
    falls = twin.with_limits(result(20.0, [20.0, 8.0, 20.0], [0.1, 2.0, 2.0]), 200)
    assert len(falls["scores"]) == 1 and falls["alarm_s"] is None and falls["not_evaluated"] == opinion.LOW_CURRENT and falls["weak"]
    good = twin.with_limits(result(80.0, [80.0, 80.0], [0.1, 2.0]), 200)
    assert len(good["scores"]) == 2 and good["alarm_s"] == pytest.approx(0.1) and good["not_evaluated"] is None and good["weak"] is None


def test_the_bench_and_the_page_read_the_same_rule():
    from driveflow.twin.testbench import engine, runner

    c = runner.configure(runner.setup(mode="s1"))
    assert (c.det_iq_min, c.det_speed_min, c.det_speed_max) == (opinion.limits()["min_iq_a"], *opinion.limits()["speed_rad_s"]) and c.det_settle_s == engine.rig()["detector"]["settle_s"] == 1.0
    assert "min_iq_a" not in engine.rig()["detector"]
    d = bench.data()["detector"]
    assert d["min_iq"] == 10.0 and d["weak_below"] == 30.0 and d["low"] == opinion.LOW_CURRENT and d["weak"] == opinion.weak_text()


@needs_gcc
@pytest.mark.parametrize("load, says", [(1.0, "low"), (5.0, "weak"), (40.0, None)])
def test_the_detector_of_the_page_by_load(load, says):
    d = twin.detector(SHIPPED / "foc", 200, load, None)
    assert (d["not_evaluated"] == opinion.LOW_CURRENT and not d["scores"]) == (says == "low") and bool(d["weak"]) == (says == "weak")


@needs_gcc
def test_the_bench_waits_until_the_speed_has_settled():
    from driveflow.twin.testbench import engine, runner

    b = engine.Bench(runner.configure(runner.setup(mode="manual", topology="T2")))
    b.command("power", 1)
    b.run(2.0)
    b.command("setpoint", 200)
    b.command("load", 20)
    b.command("run")
    near = None
    for _ in range(600):
        r = b.run(0.01).read()
        near = r["t"] if near is None and abs(r["omega"] - 200) < 3 and abs(r["reference"] - 200) < 0.01 else near
        if r["det_state"] == 2:
            break
    assert r["det_state"] == 2 and 0.9 <= r["t"] - near <= 1.5
    assert b.run(4.0).read()["windows_over"] == 0 and b.read()["windows_scored"] > 20


def test_the_table_of_the_page_starts_where_the_detector_has_an_opinion():
    rows = twin.detector_by_current()
    assert len(rows) == 8 and all(list(r) == ["%", "10–15 A", "15–20 A", "20–30 A", "> 30 A"] for r in rows)
    assert rows[0]["10–15 A"] == opinion.limits()["false_alarms_pct"][3] <= 2.0
