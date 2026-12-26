"""Gate 1 sweep (MT4): grouping, metrics, and the recorded evidence."""

import json
from pathlib import Path

import numpy as np
import pytest

from driveflow.twin import randomize, sweep
from driveflow.twin.control.foc import design
from driveflow.twin.profile import MotorProfile

PROFILE = MotorProfile.load("spade_pmsm_stock")
AUDIT = Path(__file__).resolve().parents[2] / "docs" / "audit" / "motor_twin"


def test_the_grouping_does_not_change_a_result():
    c = randomize.conditions("validation", range(6))
    c.duration_s = np.linspace(0.06, 0.11, 6)[::-1].copy()
    a = sweep.run(PROFILE, c, design(PROFILE), size=6)
    b = sweep.run(PROFILE, c, design(PROFILE), size=2)
    for k in a:
        np.testing.assert_array_equal(a[k], b[k], err_msg=k)


def test_gate1_on_a_few_validation_conditions():
    c = randomize.conditions("validation", range(8))
    ev = sweep.evaluate(sweep.run(PROFILE, c, design(PROFILE)), c, sweep.Gate1Limits.from_profile(PROFILE.si()))
    assert all(ev[k]["pass"] for k in ("E1", "E2", "E3", "E4", "E5"))


def test_evaluate_counts_what_is_beyond_each_limit():
    c = randomize.conditions("validation", range(4))
    lim = sweep.Gate1Limits.from_profile(PROFILE.si())
    ok = dict(bad=np.zeros(4, bool), peak_a=np.full(4, 200.0), speed_error_rad_s=np.zeros(4), ripple_a=np.zeros(4), winding_c=np.full(4, 60.0))
    assert all(v["pass"] for k, v in sweep.evaluate(ok, c, lim).items() if k != "conditions")
    bad = {**ok, "bad": np.array([1, 0, 0, 0], bool), "peak_a": np.array([276.1, 1, 1, 1]), "speed_error_rad_s": np.array([50.0, 0, 0, 0]), "ripple_a": np.array([12.1, 0, 0, 0]), "winding_c": np.array([156.0, 0, 0, 0])}
    ev = sweep.evaluate(bad, c, lim)
    assert not any(ev[k]["pass"] for k in ("E1", "E2", "E3", "E4", "E5")) and all(ev[k]["beyond"] == 1 for k in ("E1", "E2", "E3", "E4", "E5"))


@pytest.mark.parametrize("partition, n", [("validation", 1000), ("test", 2000)])
def test_the_recorded_gate1_is_complete_and_passes(partition, n):
    d = json.loads((AUDIT / f"mt4_gate1_foc_{partition}.json").read_text(encoding="utf-8"))
    ev = d["evaluation"]
    assert ev["conditions"] == n and all(ev[k]["pass"] for k in ("E1", "E2", "E3", "E4", "E5"))
    assert d["profile_sha256"] == PROFILE.sha256
    if partition == "test":
        assert not d["commit"].endswith("uncommitted")
