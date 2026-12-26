"""Residual detector (MT7)."""

import numpy as np
import pytest

from driveflow.twin import randomize
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import Conditions, TwinOptions, TwinPlant
from driveflow.twin.profile import MotorProfile
from driveflow.twin.train import detector as det

PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()


def test_the_nominal_model_predicts_the_nominal_motor():
    """Ideal sensors, nominal motor: the one-step residual is a small fraction of the current step."""
    c = Conditions(1, omega_ref_rad_s=150.0, load_nm=40.0)
    plant, foc, acc = TwinPlant(TwinOptions(sensor_errors=False, dead_time=False, thermal=False)), FocController(design(PROFILE)), det.ResidualAccumulator(SI, 1)
    out, r = plant.reset(PROFILE, c), []
    for _ in range(600):
        m = out.measured
        if acc.pred is not None:
            i = pmsm.ab_to_dq(*pmsm.abc_to_ab(*m.i_abc_a.T), m.theta_e_rad)
            r.append([i[0] - acc.pred[0], i[1] - acc.pred[1]])
        u = foc.step(m, 150.0)
        acc.step(m, u, 150.0)
        out = plant.step(u)
    assert np.abs(np.array(r)).max() < 0.35 and np.abs(np.array(r[-100:])).max() < 0.05


def test_a_window_closes_every_100_ms_and_demodulates():
    acc = det.ResidualAccumulator(SI, 2)
    acc.pred = (np.zeros(2), np.zeros(2))
    acc._predict = lambda *a: (np.zeros(2), np.zeros(2))
    out, th = None, 0.0
    for k in range(det.WINDOW):
        th = 2 * np.pi * 30 * k / det.WINDOW                     # 30 electrical turns, 10 mechanical
        i_ab = pmsm.dq_to_ab(np.full(2, 3.0 + 2.0 * np.cos(th)), np.full(2, 0.5 * np.cos(th / 3)), th)
        m = type("M", (), {"i_abc_a": np.stack(pmsm.ab_to_abc(*i_ab), -1), "theta_e_rad": np.full(2, pmsm.np.angle(np.exp(1j * th))), "omega_rad_s": np.full(2, 5.0)})
        w = acc.step(m, (np.zeros(2), np.zeros(2)), 5.0)
        out = w or out
    s, rms = out
    assert np.abs(s[0, :, 0]) == pytest.approx([3.0, 1.0, 0.0, 0.0], abs=1e-6) and np.abs(s[1, 3, 0]) == pytest.approx(0.25, abs=1e-6)
    assert rms[0, 0] == pytest.approx(np.sqrt(9 + 2), abs=1e-6) and rms[2, 0] == 0.0 and acc.count == 0


def test_statistics_are_relative_to_the_machines_own_reference():
    rng = np.random.default_rng(0)
    sums, rms = rng.normal(5.0, 0.01, (13, 3, 4, 6)).astype(complex), np.full((13, 3, 6), 6.0)
    sums[det.REFERENCE:, 0, 0, 3] += 1.0
    z = det.statistics(sums, rms)
    assert z.shape == (8, 6, len(det.FEATURES)) and z[..., 0][:, 3].min() > 5 * z[..., 0][:, :3].max()


def test_threshold_fit_hits_the_target_and_reads_no_fault():
    z = np.abs(np.random.default_rng(1).normal(size=(8, 5000, 30)))  # coarser samples cannot resolve 0.6 % over 30 features
    t = det.Thresholds.fit(z, 0.006)
    assert 0.003 <= t.alarm(z).mean() <= 0.006 and t.limits.shape == (30,)


def test_wilson_and_f1_verdict():
    assert det.wilson(0, 0)["rate"] is None and det.wilson(5, 10)["low"] < 0.5 < det.wilson(5, 10)["high"]
    kinds, alarm = [None] * 100 + ["open_phase"] * 10, np.zeros((8, 110), bool)
    alarm[4, 100:] = True
    ev = det.evaluate(alarm, kinds, np.full(110, 50.0))
    assert ev["pass"] and ev["faults"]["open_phase"]["by_speed"]["100-200"]["n"] == 0
    alarm[4, 100:] = False
    alarm[5, 100:] = True  # too late
    assert not det.evaluate(alarm, kinds, np.full(110, 50.0))["pass"]
    alarm[4, 100:] = True
    alarm[0, :9] = True    # 9 of 800 healthy windows is 1.1 %
    assert not det.evaluate(alarm, kinds, np.full(110, 50.0))["pass"]


def test_network_budget():
    z, c, y = np.abs(np.random.default_rng(2).normal(size=(4, 40, 30))), np.zeros((40, 3)), np.arange(40) % 2 == 1
    cfg = {"hidden": [32, 16], "lr": 1e-2, "l2": 0.0, "epochs": 2, "batch": 32, "patience": 2, "held_out": 0.2}
    net = det.train_net(z, c, y, cfg, 0)
    assert net.macs == 33 * 32 + 32 * 16 + 16 <= det.MAX_MACS and net.alarm(z, c).shape == (4, 40)
    with pytest.raises(ValueError, match="MAC"):
        det.train_net(z, c, y, {**cfg, "hidden": [64, 32]}, 0)


def test_healthy_and_faulted_partitions_are_whole_conditions():
    c = randomize.fault_conditions("tuning", range(2000, 2004))
    assert [f is None for f in c.faults] == [True, False, True, False] and (c.duration_s == 1.6).all()
