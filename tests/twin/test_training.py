"""Training of the residual (MT6): the TensorFlow loop is the NumPy loop, and training starts at the FOC."""

import numpy as np
import pytest

from driveflow.twin import randomize
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.plant.twin_plant import TwinOptions, TwinPlant
from driveflow.twin.profile import MotorProfile
from driveflow.twin.train import diff_policy as dp

pytestmark = pytest.mark.ai
PROFILE = MotorProfile.load("spade_pmsm_stock")
PARAMS = design(PROFILE)
LOSS = {"effort": 0.0, "over_current": 0.0, "i_margin": 1.05, "over_voltage": 0.0}
STEPS = 40


@pytest.fixture(scope="module")
def setup():
    c = randomize.conditions("tuning", range(4))
    c.duration_s = np.full(4, 0.02)
    refs = np.zeros((2, 200, 4))
    refs[0, 20:], refs[1, 20:] = -40.0, 90.0
    return c, refs, dp.record_windows(PROFILE, c, PARAMS, refs, STEPS, 3, 0)


def test_the_tensorflow_loop_is_the_numpy_loop(setup):
    """Same windows with a zero network: the TF loop's tracking error is the one of the NumPy twin with
    its thermal model, quantization, noise and observer off."""
    c, refs, _ = setup
    c = c.take(range(4))
    c.current_noise_a = 0.0
    w = dp.record_windows(PROFILE, c, PARAMS, refs, STEPS, 1, 0)  # one window per motor, from t = 0
    plant, foc = TwinPlant(TwinOptions(sensor_errors=False, thermal=False)), FocController(PARAMS, 4)
    out, sq = plant.reset(PROFILE, c), np.zeros(4)
    for k in range(STEPS):
        t = out.true
        sq += (refs[0][k] - t.i_d_a) ** 2 + (refs[1][k] - t.i_q_a) ** 2
        out = plant.step(foc.step(out.measured, None, i_ref=(refs[0][k], refs[1][k])))
    b = w.take(np.arange(4))
    b["gain"], b["offset"], b["enc"] = 0 * b["gain"], 0 * b["offset"], 0 * b["enc"]
    # the recorded parameters carry the thermal state at t = 0, the nominal ones do not
    for k in ("r_s", "psi_p"):
        b["plant"][k] = np.asarray(c.plant[k], np.float32)
    order = np.argsort(np.argsort(b["dead"]))  # windows are in motor order: check it
    assert (order == np.argsort(np.argsort(c.dead_time_s))).all()
    import tensorflow as tf

    dt = dp.DiffTwin(PROFILE.si(), PARAMS, LOSS)
    var = [tf.constant(v, tf.float32) for layer in dp.init_weights([8], 0) for v in layer]
    _, track = dt.loss(var, b, np.zeros((STEPS, 4, 3), np.float32))
    assert float(track) == pytest.approx(float(np.mean(b["weight"] * sq) / STEPS), rel=2e-3)


def test_training_starts_at_the_foc():
    pol = dp.policy(dp.init_weights([6, 6], 3), PROFILE)
    d, q = pol(10.0, -5.0, 1.0, 2.0, 300.0, 330.0)
    assert float(d) == float(q) == 0.0 and pol.macs == 84


def test_a_short_training_reduces_the_loss_and_respects_the_limits(setup):
    """Judged on the same fixed windows and noise before and after, not on the random batches."""
    import tensorflow as tf

    _, _, w = setup
    cfg = {"loss": {**LOSS, "effort": 1e-4}, "updates": 150, "lr": 1e-3, "batch": 32}
    dt = dp.DiffTwin(PROFILE.si(), PARAMS, cfg["loss"])
    b, eps = w.take(np.arange(len(w))), np.random.default_rng(1).standard_normal((STEPS, len(w), 3), dtype=np.float32)
    score = lambda layers: float(dt.loss([tf.constant(v, tf.float32) for layer in layers for v in layer], b, eps)[1])
    r = dp.train(PROFILE, PARAMS, w, cfg, [8], 0)
    assert not r["diverged"] and score(r["weights"]) < score(dp.init_weights([8], 0))
    out = dp.policy(r["weights"], PROFILE)(np.linspace(-500, 500, 50), 300.0, 0.0, 0.0, 900.0, 330.0)
    assert np.abs(out).max() <= 0.10
