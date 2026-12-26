"""C. Imitation of a privileged expert, an alternative start for B (MT6).

The expert knows the motor's true parameters and state. It drives the twin with the tuned FOC plus the
bounded residual that a one-step prediction asks for, and the network learns that residual from the
measured signals alone. SIMULATED."""

from __future__ import annotations

import numpy as np

from driveflow.twin.control.foc import SQRT3, FocController, FocParams
from driveflow.twin.control.residual import LIMIT, default_in_scale
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinPlant

GAIN = 0.5  # fraction of the predicted error the expert removes per period


class PrivilegedExpert(FocController):
    """Reads the plant's true parameters and state on purpose: only for training labels, never exported."""

    def __init__(self, params: FocParams, plant: TwinPlant, n_env: int, gain: float = GAIN):
        self.plant, self.gain = plant, gain
        self.rows = []
        super().__init__(params, n_env, residual=self._residual)

    def _residual(self, e_d, e_q, i_d, i_q, omega_e, v_dc):
        """What the bounded voltage must add so that the true current two periods ahead meets the reference."""
        pl, p = self.plant, self.plant.p
        v_max = v_dc / SQRT3
        base = FocController.voltage_dq(self, e_d, e_q, i_d, i_q, omega_e)
        u_prev = tuple(v * 1.0 for v in pmsm.abc_to_ab(*(pl.pending.T * pl.v_dc)))
        x1 = pmsm.rk4_step(pl.x, u_prev, p, PERIOD_S, substeps=1)
        we = p["pole_pairs"] * pl.x[2]
        u_ab = pmsm.dq_to_ab(*base, pl.x[3] + self.par.comp_periods * PERIOD_S * we)
        x2 = pmsm.rk4_step(x1, u_ab, p, PERIOD_S, substeps=1)
        du_d = self.gain * p["l_d"] / PERIOD_S * (self.i_d_ref - x2[0]) / v_max
        du_q = self.gain * p["l_q"] / PERIOD_S * (self.i_q_ref - x2[1]) / v_max
        du = np.clip(du_d, -LIMIT, LIMIT), np.clip(du_q, -LIMIT, LIMIT)
        if self.rows is not None:
            self.rows.append(np.stack([e_d, e_q, i_d, i_q, omega_e, v_dc, *du]).astype(np.float32))
        return du


def record_expert(profile, cond: Conditions, params: FocParams, refs, samples: int, seed: int, gain: float = GAIN):
    """(samples of (inputs, residual), tracking rms per condition) with the expert in the loop."""
    n, last = cond.n_env, np.round(cond.duration_s / PERIOD_S).astype(int)
    plant = TwinPlant()
    out = plant.reset(profile, cond)
    exp, sq = PrivilegedExpert(params, plant, n, gain), np.zeros(n)
    for k in range(int(last.max())):
        u = exp.step(out.measured, None, i_ref=(refs[0][k].astype(float), refs[1][k].astype(float)))
        sq += (k < last) * ((exp.i_d_ref - out.true.i_d_a) ** 2 + (exp.i_q_ref - out.true.i_q_a) ** 2)
        out = plant.step(u)
    data = np.stack(exp.rows)                       # (steps, 8, n)
    live = np.arange(len(data))[:, None] < last
    flat = data.transpose(0, 2, 1)[live]
    rng = np.random.default_rng([seed, 17])
    return flat[rng.choice(len(flat), min(samples, len(flat)), replace=False)], np.sqrt(sq / last)


def imitate(profile, data, cfg: dict, start: list, seed: int) -> list:
    """Mean-square regression of the expert's residual, from the zero-output start."""
    import tensorflow as tf

    from driveflow.twin.train.diff_policy import to_layers

    x, y = (data[:, :6] * default_in_scale(profile.si())).astype(np.float32), (data[:, 6:] / LIMIT).astype(np.float32)
    var = [tf.Variable(np.asarray(v, np.float32)) for layer in start for v in layer]
    opt = tf.keras.optimizers.Adam(tf.keras.optimizers.schedules.CosineDecay(cfg["lr"], cfg["updates"]))

    @tf.function(jit_compile=True)
    def grad(a, t):
        with tf.GradientTape() as tape:
            for k in range(0, len(var), 2):
                a = a @ var[k] + var[k + 1]
                if k < len(var) - 2:
                    a = tf.nn.relu(a)
            loss = tf.reduce_mean((a / LIMIT - t) ** 2)
        return tape.gradient(loss, var), loss

    rng = np.random.default_rng([seed, 19])
    for _ in range(cfg["updates"]):
        i = rng.integers(0, len(x), cfg["batch"])
        g, _loss = grad(x[i], y[i])
        opt.apply_gradients(zip(g, var))
    return to_layers(var)
