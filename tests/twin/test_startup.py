"""V2: the initial angle with an incremental encoder (Python only, simulated)."""

import numpy as np
import pytest

from driveflow.twin.control import startup as st
from driveflow.twin.control.foc import design
from driveflow.twin.plant import inverter, sensors
from driveflow.twin.plant.incremental import DryFrictionPlant, IncrementalEncoder
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinPlant
from driveflow.twin.profile import MotorProfile

pytestmark = pytest.mark.control
PROFILE = MotorProfile.load("spade_pmsm_stock")
SI, FOC = PROFILE.si(), design(PROFILE)
QUICK = st.StartupConfig(ramp_s=0.1, hold_s=0.9, move_s=0.2, settle_s=0.9, search_rad_s=15.0, search_accel_rad_s2=60.0, search_s=1.0)


def test_the_encoder_counts_from_power_on_and_latches_the_index():
    c = Conditions(3, omega0_rad_s=np.array([20.0, 20.0, -20.0]), theta0_rad=np.array([1.0, -2.0, 0.5]), encoder_offset_rad=0.02)
    plant = TwinPlant()
    out = plant.reset(PROFILE, c)
    start = out.true.theta_e_rad.copy()
    index = start / plant.p["pole_pairs"] + np.array([0.1, 0.1, -0.1])
    enc = IncrementalEncoder(plant, index, np.array([True, False, True]))
    assert (enc.read()[0] == 0).all()                       # nobody knows the initial angle
    seen_at = np.zeros(3)
    for k in range(100):
        out = plant.step_duty(np.full((3, 3), 0.5), np.zeros(3, dtype=bool))
        turned, seen, latched = enc.read()
        seen_at += seen
        if seen[0]:
            believed = sensors.wrap(enc.stored_angle() - latched + turned)[0]
            assert abs(sensors.wrap(believed - out.true.theta_e_rad[0] - 0.02)) <= 2 * 2 * np.pi * 3 / 16384
    assert seen_at.tolist() == [1, 0, 0]                    # forwards and present; the third one crosses it backwards
    count = 2 * np.pi * 3 / 16384
    assert np.abs(turned - (out.true.theta_e_rad - start)).max() <= 1.01 * count


def test_dry_friction_holds_the_shaft_and_only_opposes_the_motion():
    c = Conditions(2, load_nm=np.array([3.0, 3.0]), omega0_rad_s=np.array([0.0, 0.5]))
    plant = DryFrictionPlant()
    out = plant.reset(PROFILE, c)
    for _ in range(400):
        out = plant.step_duty(np.full((2, 3), 0.5), np.zeros(2, dtype=bool))
    assert np.abs(out.true.omega_rad_s).max() < 0.01        # no torque: one never moves, the other stops and does not turn back


def _sequence(theta0, index, present=True, cfg=QUICK, load=0.0, plant_class=TwinPlant):
    n = len(theta0)
    plant = plant_class()
    out = plant.reset(PROFILE, Conditions(n, theta0_rad=np.asarray(theta0), load_nm=load, current_offset_a=np.array([[4.0, -3.0, 1.0]] * n), encoder_offset_rad=np.deg2rad(1.5)))
    enc = IncrementalEncoder(plant, index, present)
    seq, (turned, seen, latched), top = st.Startup(FOC, SI, n, enc.stored_angle(), cfg), enc.read(), np.zeros(2)
    error = lambda: np.abs(np.rad2deg(sensors.wrap(seq.angle(turned) - out.true.theta_e_rad)))
    while (seq.phase < st.DONE).any():
        a, b, on = seq.step(out.measured, turned, seen, latched)
        v = out.measured.v_dc_v
        assert (np.hypot(a, b) <= 0.1 * v / np.sqrt(3) + 1e-9).all()
        out = plant.step_duty(np.stack(inverter.svpwm(a, b, v), -1), on)
        turned, seen, latched = enc.read()
        top = np.maximum(top, [np.abs(out.true.i_abc_a).max(), np.abs(out.true.omega_rad_s).max()])
        if seq.k == seq.k_align:
            aligned = error()
    return seq, aligned, error(), top


def test_both_methods_find_the_angle_inside_the_bring_up_limits_and_stop_without_the_index():
    """A shorter sequence than the one of the study, so no rotor starts opposite to the field: that takes longer to settle."""
    seq, aligned, final, top = _sequence([2.2, -1.6, 0.2, 0.5], np.array([-1.0, 0.5, 2.0, 0.0]), present=np.array([True, True, True, False]))
    assert (seq.align_reason == 0).all() and aligned.max() < 2.0
    assert seq.phase.tolist() == [st.DONE] * 3 + [st.FAULT] and seq.reason.tolist() == [0, 0, 0, st.NO_INDEX]
    assert np.abs(final[:3] - 1.5).max() < 0.2                # what is left is the error of the stored angle
    assert top[0] <= 0.1 * SI["i_max"] + 1e-9 and top[1] <= 0.1 * SI["omega_nominal"] and seq.k * PERIOD_S <= 10


@pytest.mark.parametrize("change", [{"current_a": 30.0}, {"search_rad_s": 40.0}, {"hold_s": 8.0}])
def test_a_sequence_over_the_bring_up_limits_is_refused(change):
    with pytest.raises(ValueError):
        st.Startup(FOC, SI, 1, np.zeros(1), st.StartupConfig(**change))
