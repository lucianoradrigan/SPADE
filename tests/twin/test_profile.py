"""Motor profiles of the twin: schema, conventions, and the stock profile against the code it comes from."""

import json
import math

import pytest
import yaml

from driveflow.control.classical import pmsm_foc
from driveflow.sim import PermanentMagnetSynchronousMotor
from driveflow.twin.profile import PROFILE_DIR, MotorProfile, ProfileError, to_phase_peak


@pytest.fixture
def stock():
    return MotorProfile.load("spade_pmsm_stock")


def test_stock_profile_matches_the_code(stock):
    si = stock.si()
    motor = PermanentMagnetSynchronousMotor
    assert si["pole_pairs"] == pmsm_foc.MOTOR_PARAMS["p"]
    for name in ("l_d", "l_q", "r_s", "psi_p"):
        assert si[name] == pmsm_foc.MOTOR_PARAMS[name]
    assert si["v_dc"] == pmsm_foc.U_SUPPLY and si["i_abs"] == pmsm_foc.I_LIM
    assert si["j_rotor"] == motor._default_motor_parameter["j_rotor"]
    assert si["i_max"] == motor._default_nominal_values["i"]
    assert si["omega_nominal"] == pytest.approx(motor._default_nominal_values["omega"], rel=1e-15)
    assert si["omega_max"] == pytest.approx(motor._default_limits["omega"], rel=1e-15)


def test_stock_thermal_values_are_marked_assumed(stock):
    assert {"r_th_wh", "r_th_ha", "c_th_w", "c_th_h"} <= set(stock.assumed())
    assert stock.assumed(electrical_only=True) == []


def test_template_loads_but_cannot_be_simulated():
    t = MotorProfile.load("bench_template")
    assert t.is_template and t.missing()
    with pytest.raises(ProfileError, match="no value for"):
        t.si()


@pytest.mark.parametrize("suffix", [".yaml", ".json"])
def test_round_trip_loses_nothing(stock, tmp_path, suffix):
    again = MotorProfile.load(stock.dump(tmp_path / f"p{suffix}"))
    assert again.data == stock.data and again.sha256 == stock.sha256 and again.si() == stock.si()


def test_line_to_line_and_rms_conversion():
    # star winding: the terminals see two phases in series
    assert to_phase_peak("r_s", 0.036, "line_to_line") == pytest.approx(0.018)
    assert to_phase_peak("l_q", 2.4e-3, "line_to_line") == pytest.approx(1.2e-3)
    assert to_phase_peak("i_max", 100.0, "phase_rms") == pytest.approx(141.42135623730951)
    # line-to-line peak back-EMF at 1 mechanical rad/s = sqrt(3) * psi * p
    ke = math.sqrt(3) * 0.066 * 3
    assert to_phase_peak("psi_p", ke, "ke_line_to_line_peak", 3) == pytest.approx(0.066)
    assert to_phase_peak("psi_p", ke / math.sqrt(2), "ke_line_to_line_rms", 3) == pytest.approx(0.066)


def test_same_motor_in_either_convention(stock):
    d = json.loads(json.dumps(stock.data))
    for n in ("r_s", "l_d", "l_q"):
        d["parameters"][n].update(value=2 * d["parameters"][n]["value"], convention="line_to_line")
    assert MotorProfile(d).si() == pytest.approx(stock.si())


@pytest.mark.parametrize("change, message", [
    (lambda p: p["l_d"].update(value=0.37), None),  # allowed range is wide; 0.37 H is a valid (odd) value
    (lambda p: p["l_d"].update(value=370.0), "outside"),
    (lambda p: p["l_d"].update(unit="mH"), "unit must be"),
    (lambda p: p["r_s"].update(source="guess"), "source must be"),
    (lambda p: p["r_s"].update(convention="rms"), "convention must be"),
    (lambda p: p["r_s"].update(value=float("nan")), "finite"),
    (lambda p: p.pop("psi_p"), "missing"),
    (lambda p: p.update(extra={}), "unknown"),
    (lambda p: p["i_max"].update(value=500.0), "above i_abs"),
    (lambda p: p["pole_pairs"].update(value=2.5), "integer"),
])
def test_validation(stock, change, message):
    d = json.loads(json.dumps(stock.data))
    change(d["parameters"])
    if message is None:
        MotorProfile(d)
        return
    with pytest.raises(ProfileError, match=message):
        MotorProfile(d)


def test_every_profile_file_loads():
    for path in PROFILE_DIR.glob("*.yaml"):
        assert MotorProfile(yaml.safe_load(path.read_text(encoding="utf-8"))).id == path.stem
