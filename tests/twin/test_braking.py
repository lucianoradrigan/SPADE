"""T2 (2026-12-26): the one-quadrant bus, the voltage limit of the braking torque and the maximum time of the ramp."""

import numpy as np
import pytest

from driveflow.twin import cbridge
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.control.limits import LinkRamp
from driveflow.twin.gate import braking, evidence
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, Measured, TwinOptions, TwinPlant
from driveflow.twin.profile import MotorProfile

pytestmark = pytest.mark.control
PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()
PARAMS = design(PROFILE)
VALUES = cbridge.params_values(PARAMS, SI)
needs_gcc = pytest.mark.skipif(not cbridge.available()[0], reason=f"C core not built: {cbridge.available()[1]}")


def measured(v_dc, omega=200.0, n=1):
    f = lambda v: np.broadcast_to(np.asarray(v, dtype=float), (n,)).copy()
    return Measured(0.0, np.zeros((n, 3)), f(0.3), f(omega), f(v_dc), f(40.0))


# ------------------------------------------------------------------ bus
def test_the_bus_options_are_checked_and_stiff_is_the_default():
    assert TwinOptions().bus == "stiff"
    with pytest.raises(ValueError, match="bus"):
        TwinOptions(bus="battery")
    with pytest.raises(ValueError, match="capacitance"):
        TwinOptions(bus="one_quadrant", bus_capacitance_f=0.0)


def test_the_capacitor_stores_what_the_motor_returns_and_the_source_never_absorbs():
    """The bus energy against the electrical energy from ``pmsm.f_energy``, and no change while the motor consumes."""
    opt = TwinOptions(delay=False, dead_time=False, sensor_errors=False, thermal=False, bus="one_quadrant", bus_capacitance_f=20e-3)
    plant, c = TwinPlant(opt), Conditions(1, omega0_rad_s=200.0)
    plant.reset(PROFILE, c)
    one = np.ones(1)
    ud, uq = pmsm.steady_voltage_dq(-60.0 * one, -120.0 * one, 200.0 * one, plant.p)
    for k in range(200):                                   # generating: current settles at (-60, -120) A
        out = plant.step(pmsm.dq_to_ab(ud, uq, plant.x[3]))
    e0, v0, back = [float(v[0]) for v in (sum(pmsm.stored_energy_j(plant.x, plant.p)), plant.v_dc)] + [0.0]
    for k in range(200):
        x = tuple(plant.x) + tuple(np.zeros(1) for _ in range(5))
        u = pmsm.dq_to_ab(ud, uq, plant.x[3])
        out = plant.step(u)
        applied = tuple(out.true.u_ab_v.T)
        back -= float(pmsm.rk4_step(x, applied, plant.p, PERIOD_S, rhs=pmsm.f_energy)[4][0])
    assert back > 100 and 0.5 * 20e-3 * (plant.v_dc[0] ** 2 - v0**2) == pytest.approx(back, rel=2e-3)
    motoring = TwinPlant(opt)
    out = motoring.reset(PROFILE, Conditions(1, omega_ref_rad_s=200.0))
    foc = FocController(PARAMS)
    for _ in range(300):
        out = motoring.step(foc.step(out.measured, 200.0))
    assert motoring.v_dc[0] == SI["v_dc"] and out.true.torque_nm[0] > 10


def test_with_a_stiff_bus_the_new_code_does_nothing():
    """Same trajectory, bit by bit, with the voltage limit moved out of reach."""
    import dataclasses

    c = braking.running("tuning", range(6))
    c.omega_ref_rad_s = np.zeros(6)                         # it brakes, at up to +10 % of the nominal voltage
    runs = []
    for par in (PARAMS, dataclasses.replace(PARAMS, v_brake_lo=1e6, v_brake_hi=2e6)):
        plant, foc, rows = TwinPlant(), FocController(par, 6), []
        out = plant.reset(PROFILE, c)
        for _ in range(600):
            out = plant.step(foc.step(out.measured, 0.0))
            rows.append([out.true.i_d_a, out.true.i_q_a, out.true.omega_rad_s])
        runs.append(np.array(rows))
    np.testing.assert_array_equal(*runs)


# ------------------------------------------------------------------ voltage limit
def test_the_braking_torque_falls_linearly_and_only_when_braking():
    foc, lo, hi = FocController(PARAMS, 1), 1.13 * SI["v_dc"], 1.18 * SI["v_dc"]
    t = PARAMS.t_max
    allowed = lambda torque, omega, v: float(foc.braking(np.array([torque]), np.array([omega]), np.array([v]))[0])
    assert (PARAMS.v_brake_lo, PARAMS.v_brake_hi) == pytest.approx((lo, hi)) and hi < VALUES["limits"]["v_dc_max"]
    for v, share in ((lo - 0.1, 1.0), (lo, 1.0), ((lo + hi) / 2, 0.5), (hi, 0.0), (hi + 5, 0.0)):
        assert allowed(-t, 200.0, v) == pytest.approx(-share * t, abs=1e-9) and allowed(t, -200.0, v) == pytest.approx(share * t, abs=1e-9)
        assert allowed(t, 200.0, v) == t and allowed(-t, -200.0, v) == -t
    assert allowed(-0.2 * t, 200.0, (lo + hi) / 2) == -0.2 * t      # a small braking torque is not reduced


@needs_gcc
def test_python_and_c_limit_the_same_references():
    n = 40
    rng = np.random.default_rng(3)
    foc, core = FocController(PARAMS, n), cbridge.CoreBatch(VALUES, n)
    refs = np.float32(rng.uniform(-250, 250, n)).astype(float)
    limited = 0
    for k in range(200):
        m = measured(np.float32(rng.uniform(360, 394, n)), np.float32(rng.uniform(-250, 250, n)), n)
        m.theta_e_rad[:] = np.float32(0.3 + 0.01 * k)
        m.i_abc_a[:] = np.float32((0.1 + 0.1 * (k % 2)) * np.array([1.0, 1.0, -2.0]))   # a constant current is a fault
        foc.step(m, refs)
        assert (core.step(m, refs)[1] & cbridge.OUT_VALID).all()
        limited += int((np.abs(foc.i_q_ref - foc.references(foc.torque_ref)[1]) > 1).sum())
        np.testing.assert_allclose(core.field("i_q_ref"), foc.i_q_ref, atol=2e-2)
        np.testing.assert_allclose(core.field("i_d_ref"), foc.i_d_ref, atol=2e-2)
    assert limited > 500


# ------------------------------------------------------------------ lost link
def test_the_maximum_time_comes_from_the_profile():
    lim = VALUES["limits"]
    slope = 0.25 * PARAMS.accel_max
    assert lim["ramp_periods"] * PERIOD_S == pytest.approx(2 * SI["omega_nominal"] / slope, abs=PERIOD_S) and 0.69 < lim["ramp_periods"] * PERIOD_S < 0.70


@needs_gcc
@pytest.mark.parametrize("stops", [True, False])
def test_the_ramp_ends_in_time_even_if_the_motor_does_not_stop(stops):
    """The C core and its Python reference, on the same speeds: a motor that follows, and one that never slows down."""
    core, ref, lim = cbridge.CoreBatch(VALUES, 1), LinkRamp(VALUES["limits"]), VALUES["limits"]
    omega, last, cut_c, cut_py = 200.0, 300, None, None
    for k in range(last + lim["link_periods"] + lim["ramp_periods"] + 50):
        fresh = k <= last
        m = measured(330.0 + 0.1 * (k % 2), np.float32(omega))
        m.theta_e_rad[:] = np.float32(np.mod(0.08 * k, 2 * np.pi) - np.pi)
        m.i_abc_a[:] = np.float32((0.1 + 0.1 * (k % 2)) * np.array([[1.0, 1.0, -2.0]]))
        _, enable = core.step(m, 200.0, cbridge.FLAG_LINK_USED | (cbridge.FLAG_LINK_FRESH if fresh else 0))
        w = ref.step(np.array([fresh]), m.omega_rad_s, np.array([200.0]))
        if stops and ref.lost[0]:
            omega = float(w[0])
        cut_c = k if cut_c is None and not enable[0] & cbridge.OUT_VALID else cut_c
        cut_py = k if cut_py is None and ref.cut[0] else cut_py
    assert cut_c == cut_py and cbridge.trip_names(core.field("trips")[0]) == ["link_loss"]
    if stops:
        assert cut_c - last < lim["link_periods"] + 0.6 * lim["ramp_periods"]
    else:
        assert cut_c - last == lim["link_periods"] + lim["ramp_periods"]


# ------------------------------------------------------------------ closed loop
@needs_gcc
def test_a_heavy_motor_is_cut_by_time_and_a_normal_one_stops_first():
    limit = braking.maximum_ramp_s(VALUES) + braking.MARGIN_S
    heavy, normal = (braking.link_loss(PROFILE, VALUES, j, False, range(12)) for j in (10.0, 1.0))
    assert heavy["late"] == normal["late"] == 0 and heavy["worst_s"] == pytest.approx(limit) and heavy["cut_by_time"] > 0
    assert normal["worst_s"] < 0.6 * limit and normal["cut_by_time"] == 0


@needs_gcc
def test_a_large_capacitor_never_trips_and_a_small_one_does():
    big, small = (braking.brake(PROFILE, VALUES, c, False, range(8), "tuning", 0.3) for c in (20e-3, 1e-3))
    assert big["overvoltage_trips"] == 0 and 372 < big["peak_v_max"] < 396
    assert small["overvoltage_trips"] > 0


@needs_gcc
def test_c1_holds_where_the_voltage_limit_acts():
    r = evidence.braking_parity(PROFILE, VALUES, range(4), 1500)
    assert r["limited_steps"] > 100 and r["value"] <= 1e-5


@needs_gcc
def test_s27_a_pushing_load_turns_the_stopped_motor_backwards_on_a_charged_bus():
    """S-27, open: it documents the present behaviour. If the rule of the limit changes, this test must change with it."""
    from driveflow.twin.plant.twin_plant import TwinOptions as Opt

    c = Conditions(1, omega0_rad_s=150.0, omega_ref_rad_s=150.0, load_nm=90.0)
    speed = {}
    for name, opt in (("stiff", Opt()), ("capacitor", Opt(bus="one_quadrant", bus_capacitance_f=20e-3))):
        plant, core = TwinPlant(opt), cbridge.CoreBatch(VALUES, 1)
        out = plant.reset(PROFILE, c)
        for k in range(4000):
            duty, enable = core.step(out.measured, 150.0 if k < 500 else 0.0)
            out = plant.step_duty(duty, enable & cbridge.OUT_VALID)
        speed[name] = float(out.true.omega_rad_s[0])
    assert abs(speed["stiff"]) < 1.0 and speed["capacitor"] < -20.0


@needs_gcc
def test_s27_appears_with_a_constant_torque_and_not_with_one_that_only_opposes_the_motion():
    from driveflow.twin.plant.twin_plant import TwinOptions
    from experiments.motor_twin import u3_s27

    trips = {}
    for name, plant in (("constant", u3_s27.TwinPlant), ("opposing", u3_s27.OpposingLoad)):
        r = braking.episode(PROFILE, VALUES, braking.running("validation", range(12), True), TwinOptions(bus="one_quadrant", bus_capacitance_f=20e-3), 1.5, False, plant_class=plant)
        trips[name] = int(((r["trips"] & u3_s27.OVERSPEED) > 0).sum())
    assert trips["constant"] > 0 == trips["opposing"]
