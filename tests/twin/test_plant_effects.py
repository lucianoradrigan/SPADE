"""Inverter, sensors, thermal model, faults and the TwinPlant contract (MT2)."""

import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest

from driveflow.twin.plant import inverter, pmsm, pmsm_abc, sensors, thermal
from driveflow.twin.plant.faults import KINDS, Fault
from driveflow.twin.plant.twin_plant import Conditions, Measured, TrueState, TwinOptions, TwinPlant
from driveflow.twin.profile import MotorProfile

DT = 1e-4
PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()
AUDIT = Path(__file__).resolve().parents[2] / "docs" / "audit" / "motor_twin"


def open_loop(options=None, n=1, steps=300, u=(20.0, 40.0), seed=0, **cond):
    plant = TwinPlant(options)
    plant.reset(PROFILE, Conditions(n, **cond), seed)
    return [plant.step(u) for _ in range(steps)], plant


def test_with_every_effect_off_it_is_the_plain_plant():
    outs, _ = open_loop(TwinOptions.ideal(), omega0_rad_s=120.0, load_nm=5.0)
    p = pmsm.params_from_si(SI, t_load_nm=5.0)
    x = (np.zeros(1), np.zeros(1), np.array([120.0]), np.zeros(1))
    for o in outs:
        x = pmsm.rk4_step(x, (20.0, 40.0), p, DT)
        np.testing.assert_allclose([o.true.i_d_a, o.true.i_q_a, o.true.omega_rad_s], x[:3], rtol=1e-9)


def test_measured_and_true_are_separate_types():
    """The controller's input has no true value: no shared field names except the clock and V_dc."""
    m, t = ({f.name for f in dataclasses.fields(c)} for c in (Measured, TrueState))
    assert "i_d_a" not in m and "torque_nm" not in m
    outs, plant = open_loop(steps=5, current_offset_a=4.0, omega0_rad_s=50.0)
    assert isinstance(outs[-1].measured, Measured) and isinstance(outs[-1].true, TrueState)
    assert np.abs(outs[-1].measured.i_abc_a - outs[-1].true.i_abc_a).max() > 3.0
    for name in m & t - {"t_s"}:
        assert getattr(outs[-1].measured, name) is not getattr(outs[-1].true, name), name


def test_voltage_limit_is_circular_and_reachable():
    v_dc = np.full(361, 330.0)
    ang = np.deg2rad(np.arange(361))
    a, b = inverter.limit_circular(233.0 * np.cos(ang), 233.0 * np.sin(ang), v_dc)
    np.testing.assert_allclose(np.hypot(a, b), 330.0 / np.sqrt(3))
    duty = inverter.svpwm(a, b, v_dc)
    assert min(d.min() for d in duty) >= 0.0 and max(d.max() for d in duty) <= 1.0
    np.testing.assert_allclose(inverter.duties_to_ab(duty, v_dc), (a, b), atol=1e-9)


def test_delay_is_exactly_one_period():
    off = dict(limit=True, dead_time=False, sensor_errors=False, thermal=False)
    a, b = TwinPlant(TwinOptions(delay=False, **off)), TwinPlant(TwinOptions(delay=True, **off))
    a.reset(PROFILE), b.reset(PROFILE)
    applied = lambda p, u: p.step(u).true.u_ab_v[0]
    assert applied(b, (30.0, 0.0)) == pytest.approx([0.0, 0.0], abs=1e-12)
    assert applied(b, (0.0, 0.0)) == pytest.approx([30.0, 0.0], abs=1e-9)
    assert applied(a, (30.0, 0.0)) == pytest.approx([30.0, 0.0], abs=1e-9)


def test_dead_time_opposes_the_current():
    e = inverter.dead_time_error_ab(np.array([100.0, -100.0, 0.0]), np.zeros(3), 330.0, 2e-6, DT)
    assert e[0][0] < 0 < e[0][1] and e[0][2] == 0
    assert abs(e[0][0]) == pytest.approx(4 / 3 * 330.0 * 0.02)  # six-step fundamental-frame value at i_beta = 0


def test_adc_and_encoder_quantization():
    s = sensors.SensorConfig()
    y = sensors.adc(np.array([0.05, 0.2, 700.0, -700.0]), s.current_full_scale_a, s.adc_bits)
    lsb = 1000.0 / 4096
    np.testing.assert_allclose(y, [0.0, lsb, 500.0 - lsb, -500.0])
    outs, plant = open_loop(steps=50, omega0_rad_s=100.0)
    step = 2 * np.pi * 3 / s.encoder_counts
    assert np.abs(sensors.wrap(outs[-1].measured.theta_e_rad - outs[-1].true.theta_e_rad))[0] <= step / 2 + 1e-12


def test_the_encoder_counts_are_an_option_and_16384_stays_the_default():
    assert sensors.SensorConfig().encoder_counts == 16384
    err = {}
    for counts in (None, 16384, 4000):
        plant = TwinPlant(TwinOptions(), sensors.SensorConfig(encoder_counts=counts))
        out = plant.reset(PROFILE, Conditions(1, omega0_rad_s=100.0))
        e = [abs(float(sensors.wrap(out.measured.theta_e_rad - out.true.theta_e_rad)[0]))]
        for _ in range(200):
            out = plant.step((0.0, 0.0))
            e.append(abs(float(sensors.wrap(out.measured.theta_e_rad - out.true.theta_e_rad)[0])))
        err[counts] = max(e)
    assert err[None] < 1e-12 < err[16384] <= np.pi * 3 / 16384 + 1e-12 < err[4000] <= np.pi * 3 / 4000 + 1e-12
    for wrong in (0, -4, 2.5, True, "4000"):
        with pytest.raises(ValueError):
            sensors.SensorConfig(encoder_counts=wrong)


def test_speed_observer_tracks_a_ramp():
    gains = sensors.observer_gains(1500.0, DT)
    th = w = 0.0
    theta = 0.0
    for k in range(3000):
        true_w = 3 * 1800.0 * k * DT
        theta += true_w * DT
        th, w = sensors.observer_step(th, w, sensors.wrap(theta), gains, DT)
    assert abs(w - true_w) / 3 < 4.0  # mechanical rad/s while accelerating at the motor's maximum


def test_p4_thermal_against_the_analytic_solution():
    m = thermal.ThermalModel(SI, 5.0)
    t_w = t_h = np.array([SI["temp_ambient"]])
    for _ in range(100):
        t_w, t_h = m.step(t_w, t_h, 1500.0)
    ref = m.analytic(500.0, 1500.0)[:, 0]
    assert np.abs(np.array([t_w[0], t_h[0]]) - ref).max() <= 1e-3 * (ref.max() - SI["temp_ambient"])
    # energy: the steady state carries the loss through both resistances
    steady = m.analytic(1e6, 1500.0)[:, 0]
    assert steady[0] == pytest.approx(SI["temp_ambient"] + 1500.0 * (SI["r_th_wh"] + SI["r_th_ha"]))


def test_resistance_grows_and_flux_falls_with_temperature():
    assert thermal.r_s_scale(120.0, SI) == pytest.approx(1.393)
    assert thermal.psi_p_scale(120.0, SI) == pytest.approx(0.89)


def test_p5_healthy_abc_equals_dq_and_the_open_phase_carries_nothing():
    p = pmsm.params_from_si(SI, 3, t_load_nm=10.0)
    a = b = (np.zeros(3), np.zeros(3), np.array([0.0, 150.0, 300.0]), np.array([0.0, 1.0, 2.0]))
    ra, rb = [], []
    for _ in range(200):
        u = pmsm.dq_to_ab(-40.0, 80.0, a[3])
        a = pmsm.rk4_step(a, u, p, DT)
        b, _ = pmsm_abc.step(b[:2], b[2], b[3], u, p, p["r_s"][:, None] * np.ones(3), DT)
        ra.append(a[:2]), rb.append(b[:2])
    ra, rb = np.array(ra), np.array(rb)
    assert np.sqrt(np.mean((ra - rb) ** 2) / np.mean(ra**2)) <= 1e-6
    for k in range(3):
        outs, plant = open_loop(steps=600, omega0_rad_s=150.0, u=(60.0, 60.0), faults=[Fault("open_phase", 0.01, phase=k)])
        i = np.array([o.true.i_abc_a[0] for o in outs[-200:]])
        assert plant.open_active[0]
        assert np.abs(i[:, k]).max() <= 1e-9 and np.abs(i).max() > 1.0
        assert np.abs(i.sum(1)).max() <= 1e-9


def test_abc_inductance_has_the_dq_values():
    th = np.array([0.4])
    l, dl = pmsm_abc._inductance(th, np.array([SI["l_d"]]), np.array([SI["l_q"]]))
    c, s = np.cos(th[0]), np.sin(th[0])
    d = pmsm_abc.W_HEALTHY @ np.array([c, s])
    q = pmsm_abc.W_HEALTHY @ np.array([-s, c])
    assert d @ l[0] @ d == pytest.approx(1.5 * SI["l_d"]) and q @ l[0] @ q == pytest.approx(1.5 * SI["l_q"])
    h = 1e-6
    num = (pmsm_abc._inductance(th + h, np.array([SI["l_d"]]), np.array([SI["l_q"]]))[0] - pmsm_abc._inductance(th - h, np.array([SI["l_d"]]), np.array([SI["l_q"]]))[0]) / (2 * h)
    np.testing.assert_allclose(dl, num, atol=1e-9)


def test_p6_same_seed_same_result_bit_for_bit():
    cond = dict(current_noise_a=1.0, current_offset_a=2.0, dead_time_s=1e-6)
    a, _ = open_loop(n=3, steps=100, seed=4, **cond)
    b, _ = open_loop(n=3, steps=100, seed=4, **cond)
    c, _ = open_loop(n=3, steps=100, seed=5, **cond)
    assert a[-1].measured.i_abc_a.tobytes() == b[-1].measured.i_abc_a.tobytes()
    assert a[-1].measured.i_abc_a.tobytes() != c[-1].measured.i_abc_a.tobytes()


def test_a_motor_repeats_its_own_run_in_any_batch():
    seeds = np.array([11, 12, 13, 14])
    c = Conditions(4, plant={"l_q": np.linspace(0.8e-3, 1.3e-3, 4)}, current_noise_a=np.linspace(0.2, 2, 4), seeds=seeds, omega0_rad_s=np.linspace(0, 200, 4))
    out = {}
    for name, idx in (("all", [0, 1, 2, 3]), ("two", [3, 1])):
        plant = TwinPlant()
        plant.reset(PROFILE, c.take(idx))
        for _ in range(700):
            o = plant.step((15.0, 25.0))
        out[name] = o.measured.i_abc_a
    np.testing.assert_array_equal(out["two"], out["all"][[3, 1]])


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_each_fault_acts_only_after_its_onset(kind):
    severity = {"open_phase": 1.0, "resistance_asymmetry": 0.5, "demagnetization": 0.8, "mechanical_ripple": 0.05, "current_gain": 0.1, "current_offset": 0.02, "encoder_offset": 10.0}[kind]
    kw = dict(steps=400, omega0_rad_s=200.0, u=(60.0, 60.0))
    ok, _ = open_loop(**kw)
    bad, _ = open_loop(faults=[Fault(kind, 0.02, severity, 1)], **kw)
    see = lambda o: np.r_[o.measured.i_abc_a[0], o.measured.theta_e_rad, o.true.omega_rad_s, o.true.torque_nm]
    for k in range(198):
        np.testing.assert_array_equal(see(ok[k]), see(bad[k]))
    assert any(np.abs(see(ok[k]) - see(bad[k])).max() > 1e-3 for k in range(200, 400))


def test_unknown_fault_is_rejected():
    with pytest.raises(ValueError, match="unknown fault"):
        Fault("bearing", 0.1)


def test_disabled_inverter_coasts_and_brakes_no_further():
    plant = TwinPlant(TwinOptions(sensor_errors=False))
    plant.reset(PROFILE, Conditions(1, omega0_rad_s=200.0))
    for _ in range(100):
        o = plant.step((60.0, 60.0))
    assert np.hypot(o.true.i_d_a, o.true.i_q_a)[0] > 50
    for _ in range(100):
        o = plant.step_duty(np.full((1, 3), 0.5), np.zeros(1))
    assert np.hypot(o.true.i_d_a, o.true.i_q_a)[0] == 0.0  # back-EMF 206 V under the 330 V bus
    w = o.true.omega_rad_s[0]
    for _ in range(100):
        o = plant.step_duty(np.full((1, 3), 0.5), np.zeros(1))
    assert 0 < w - o.true.omega_rad_s[0] < 0.1  # only bearing friction


def test_the_evidence_passes():
    d = json.loads((AUDIT / "mt2_effects.json").read_text(encoding="utf-8"))
    assert d["P4"]["pass"] and d["P5"]["pass"] and d["P6"]["pass"]
