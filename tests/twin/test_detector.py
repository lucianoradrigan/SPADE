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


def test_c_detector_gives_the_scores_of_python(stock):
    """The code of the boards against the one the limits are fitted with, on the same float32 inputs."""
    import numpy as np

    from driveflow.twin import cbridge
    from driveflow.twin.control.foc import FocController, design
    from driveflow.twin.export import artifact
    from driveflow.twin.plant import pmsm
    from driveflow.twin.plant.faults import Fault
    from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, Measured, TwinPlant
    from driveflow.twin.train import detector as det

    si = stock.si()
    limits = np.full(len(det.FEATURES), 4.0)
    values = artifact.detector_values(si, PERIOD_S, limits)
    c = Conditions(1, omega_ref_rad_s=100.0, load_nm=40.0, duration_s=1.2, current_noise_a=1.0, faults=[Fault("current_gain", 0.95, 0.10, 0)])
    plant, foc = TwinPlant(), FocController(design(stock), 1)
    out, res, score_c, py, sums, rms = plant.reset(stock, c, 0), cbridge.ResidualC(values), cbridge.DetectorC(values), det.ResidualAccumulator(si, 1), [], []
    scores = []
    for _ in range(12_000):
        packed = cbridge.pack_measured(out.measured)
        m = Measured(0.0, np.stack([packed[k] for k in ("i_a", "i_b", "i_c")], -1).astype(float), *(packed[k].astype(float) for k in ("theta_e", "omega_m", "v_dc", "temp_c")))
        u = foc.step(m, 100.0)
        w, p = res.step(packed, (u[0][0], u[1][0]), 100.0, (foc.i_d_ref[0], foc.i_q_ref[0])), py.step(m, u, 100.0)
        assert (w is None) == (p is None)
        if w is not None:
            scores.append(score_c.window(w))
            sums.append(p[0])
            rms.append(p[1])
        out = plant.step(u)
    skip = det.SETTLE + det.REFERENCE
    z = det.statistics(np.array(sums[det.SETTLE:]), np.array(rms[det.SETTLE:]))
    want = (z / limits).max(-1)[:, 0]
    assert scores[:skip] == [-1.0] * skip
    np.testing.assert_allclose(scores[skip:], want, rtol=0.02)
    assert want[-1] > 1.0                      # the fault is in the last windows


# ------------------------------------------------------------------------------ T4: the network in C
def _net(seed=0):
    rng, layers, n = np.random.default_rng(seed), [], 33
    for units in (32, 16, 1):
        layers.append((rng.normal(0, 0.3, (n, units)), rng.normal(0, 0.1, units)))
        n = units
    return det.DetectorNet(layers, rng.normal(1.0, 0.2, 33), rng.uniform(0.2, 1.0, 33) / np.r_[np.ones(30), [100, 100, 100]], 0.1)


def _windows(n=40, seed=1):
    """Machines with large means and little noise, the case where float32 subtraction hurts."""
    rng = np.random.default_rng(seed)
    base = np.zeros((n, 1, 30))
    base[..., :24], base[..., 27:] = rng.uniform(-5, 5, (n, 1, 24)), rng.uniform(-300, 300, (n, 1, 3))
    w = base + rng.normal(0, 0.03, (n, 16, 30))
    w[::2, 8:, :12] += rng.uniform(0, 0.3, (len(w[::2]), 1, 12))
    w[..., [12, 16, 20]] = 0.0                                          # a mean has no imaginary part
    w[..., 24:27] = np.sqrt(np.abs(w[..., [0, 4, 8]]) ** 2 + 1.0)       # rms over the mean, noise of 1 A
    return w.astype(np.float32)


def test_the_network_in_c_gives_the_score_of_python():
    pytest.importorskip("ctypes")
    from driveflow.twin import cbridge
    from driveflow.twin.export import artifact, vectors
    from experiments.motor_twin.t4_detector import python_features

    if not cbridge.available()[0]:
        pytest.skip(cbridge.available()[1])
    net, win, skip = _net(), _windows(), det.SETTLE + det.REFERENCE
    c = vectors.answers({"detector": artifact.detector_values(SI, 1e-4, np.full(30, 4.0), net)}, win)
    z, ctx = python_features(win.transpose(1, 0, 2))
    want = net.unit_score(z, ctx).T
    assert (c[:, :skip] == -1.0).all() and np.abs(c[:, skip:, 0] - want).max() <= 1e-5
    assert ((c[:, skip:, 0] > 1.0) == net.alarm(z, ctx).T).all() and 0 < (want > 1.0).mean() < 1
    np.testing.assert_allclose(c[:, skip:, 1], (z / 4.0).max(-1).T, rtol=1e-5)


def test_the_thresholds_answer_without_a_network_or_when_it_gives_no_number():
    from driveflow.twin import cbridge
    from driveflow.twin.export import artifact

    if not cbridge.available()[0]:
        pytest.skip(cbridge.available()[1])
    broken = _net()
    broken.weights[2][1][0] = np.nan
    for net in (None, broken):
        d = cbridge.DetectorC(artifact.detector_values(SI, 1e-4, np.full(30, 4.0), net))
        scores = [d.window(w) for w in _windows(1)[0]]
        assert d.last.network == 0 and scores[-1] == d.last.thresholds > 0
    d = cbridge.DetectorC(artifact.detector_values(SI, 1e-4, np.full(30, 4.0), _net()))
    assert [d.window(w) for w in _windows(1)[0]][-1] <= 2.0 and d.last.network == 1


def test_an_artifact_with_the_network_loads_and_declares_it(tmp_path):
    from driveflow.twin.control.foc import design
    from driveflow.twin.export import artifact

    folder = artifact.create(tmp_path / "a", PROFILE, design(PROFILE), detector_limits=np.full(30, 4.0), detector_net=_net(), name="foc")
    a = artifact.load(folder)
    assert a["manifest"]["detector"]["kind"] == "network" and a["manifest"]["detector"]["macs"] == 1584 and a["detector"]["net"]["enabled"] == 1
    text = (folder / "spade_dnet_table.c").read_text(encoding="utf-8")
    (folder / "spade_dnet_table.c").write_text(text.replace("0.", "1.", 1), encoding="utf-8")
    with pytest.raises(artifact.ArtifactError):
        artifact.load(folder)
    with pytest.raises(ValueError, match="backup"):
        artifact.create(tmp_path / "b", PROFILE, design(PROFILE), detector_net=_net())


def test_the_measured_parity_is_of_the_present_c_sources():
    import json

    from driveflow.twin.export import artifact
    from driveflow.twin.profile import REPO_ROOT

    d = json.loads((REPO_ROOT / "docs" / "audit" / "motor_twin" / "t4_detector_net.json").read_text(encoding="utf-8"))
    assert d["D1"]["pass"] and d["D1"]["windows"] == 16_000 and d["D1"]["different_alarms"] == 0
    assert d["core_sha256"] == artifact.core_sha256(), "the C sources changed: run experiments.motor_twin.t4_detector report"
