"""B. Residual policy trained through the differentiable twin; C. its imitation start (MT6).

The current loop of the tuned FOC runs in TensorFlow on the same ``pmsm.f`` as the NumPy twin, with one
period of delay, dead time, sensor errors and noise. Training sees short windows cut from recorded
episodes of the partition ``tuning``; the choice between runs is made on ``validation`` with the NumPy
twin, never with this one. Not modelled here: quantization and the speed observer's lag."""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.twin.control.foc import SQRT3, FocController, FocParams
from driveflow.twin.control.residual import LIMIT, ResidualPolicy, default_in_scale
from driveflow.twin.plant import inverter, pmsm
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinPlant

PLANT_KEYS = ("r_s", "l_d", "l_q", "psi_p", "pole_pairs", "j", "b")
SUBSTEPS = 2  # training only; the evaluation twin keeps its four


@dataclasses.dataclass
class Windows:
    """Starting states and references of the training windows, one row per window (float32)."""

    x: np.ndarray            # (m, 4)
    u_prev: np.ndarray       # (m, 2) voltage already committed, stator frame
    integ: np.ndarray        # (m, 2)
    refs: np.ndarray         # (steps, m, 2)
    load: np.ndarray         # (steps, m)
    plant: dict              # name -> (m,)
    v_dc: np.ndarray
    gain: np.ndarray         # (m, 3)
    offset: np.ndarray       # (m, 3)
    noise: np.ndarray
    enc: np.ndarray
    dead: np.ndarray
    weight: np.ndarray       # 1 / (episode mean square tracking error of the tuned FOC)

    def take(self, idx) -> dict:
        d = {f.name: getattr(self, f.name) for f in dataclasses.fields(self)}
        cut = lambda k, v: v[:, idx] if k in ("refs", "load") else v[idx]
        out = {k: cut(k, v) for k, v in d.items() if k != "plant"}
        out["plant"] = {k: v[idx] for k, v in self.plant.items()}
        return out

    def __len__(self):
        return len(self.weight)


def record_windows(profile, cond: Conditions, params: FocParams, refs, steps: int, per_condition: int, seed: int) -> Windows:
    """Replay ``refs`` (2, steps, n) with ``params`` and cut windows at random times."""
    rng = np.random.default_rng([seed, 7])
    n = cond.n_env
    last = np.round(cond.duration_s / PERIOD_S).astype(int)
    starts = (rng.uniform(size=(per_condition, n)) * (last - steps - 1)).astype(int)
    starts[0] = 0  # the start-up transient carries a large part of the error
    plant, foc = TwinPlant(), FocController(params, n)
    out = plant.reset(profile, cond)
    sq, rows = np.zeros(n), []
    for k in range(int(last.max())):
        for w, i in zip(*np.nonzero(starts == k)):
            p = plant.p
            rows.append((k, i, [v[i] for v in plant.x], np.array(pmsm.abc_to_ab(*plant.pending[i])) * plant.v_dc[i], (foc.int_d[i], foc.int_q[i]), [p[q][i] for q in PLANT_KEYS]))
        u = foc.step(out.measured, None, i_ref=(refs[0][k].astype(float), refs[1][k].astype(float)))
        sq += (k < last) * ((foc.i_d_ref - out.true.i_d_a) ** 2 + (foc.i_q_ref - out.true.i_q_a) ** 2)
        out = plant.step(u)
    k0, i0 = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])
    f32 = lambda a: np.asarray(a, dtype=np.float32)
    t = k0[None, :] + np.arange(steps)[:, None]
    load = np.where(t * PERIOD_S >= cond.column("t_load_s")[i0] - 1e-12, cond.column("load_nm")[i0], 0.0)
    pl = f32([r[5] for r in rows])
    return Windows(f32([r[2] for r in rows]), f32([r[3] for r in rows]), f32([r[4] for r in rows]), f32(np.stack([refs[0][t, i0], refs[1][t, i0]], -1)), f32(load),
                   {q: pl[:, j] for j, q in enumerate(PLANT_KEYS)}, f32(plant.v_dc[i0]), f32(plant.gain[i0]), f32(plant.offset[i0]), f32(plant.noise_a[i0]), f32(plant.enc_offset[i0]),
                   f32(plant.dead_time[i0]), f32(1.0 / (sq / last)[i0]))


def concat(parts: list) -> Windows:
    join = lambda k: np.concatenate([getattr(p, k) for p in parts], 1 if k in ("refs", "load") else 0)
    kw = {f.name: join(f.name) for f in dataclasses.fields(Windows) if f.name != "plant"}
    return Windows(plant={k: np.concatenate([p.plant[k] for p in parts]) for k in PLANT_KEYS}, **kw)


def init_weights(hidden, seed: int) -> list:
    """He-uniform hidden layers and a zero output layer: training starts exactly at the FOC."""
    rng, n, out = np.random.default_rng([seed, 11]), 6, []
    for h in hidden:
        lim = np.sqrt(6.0 / n)
        out.append((rng.uniform(-lim, lim, (n, h)), np.zeros(h)))
        n = h
    return [*out, (np.zeros((n, 2)), np.zeros(2))]


class DiffTwin:
    """Differentiable closed current loop over a batch of windows."""

    def __init__(self, si: dict, params: FocParams, loss_cfg: dict):
        import tensorflow as tf

        self.tf, self.par, self.cfg = tf, params, loss_cfg
        self.in_scale = tf.constant(default_in_scale(si), tf.float32)
        self.i_max = float(si["i_max"])

    def net(self, var, feats, bounded=True):
        tf = self.tf
        a = tf.stack(feats, -1) * self.in_scale
        for k in range(0, len(var), 2):
            a = a @ var[k] + var[k + 1]
            if k < len(var) - 2:
                a = tf.nn.relu(a)
        return a, (tf.clip_by_value(a, -LIMIT, LIMIT) if bounded else a)

    def _measure(self, x, b, eps):
        tf = self.tf
        abc = tf.stack(pmsm.ab_to_abc(*pmsm.dq_to_ab(x[0], x[1], x[3], tf)), -1)
        abc = abc * (1.0 + b["gain"]) + b["offset"] + b["noise"][:, None] * eps
        theta = x[3] + b["enc"]
        i_d, i_q = pmsm.ab_to_dq(*pmsm.abc_to_ab(abc[:, 0], abc[:, 1], abc[:, 2]), theta, tf)
        return i_d, i_q, theta

    def control(self, var, x, integ, ref, b, eps):
        """One FOC period with the residual. Returns (u_ab, integrators, raw output, |u| before the limit)."""
        tf, p = self.tf, self.par
        i_d, i_q, theta = self._measure(x, b, eps)
        we = b["plant"]["pole_pairs"] * x[2]
        e_d, e_q = ref[:, 0] - i_d, ref[:, 1] - i_q
        v_max = b["v_dc"] / SQRT3
        raw, du = self.net(var, (e_d, e_q, i_d, i_q, we, b["v_dc"]))
        u_d = p.kp_d * e_d + integ[0] - we * p.l_q * i_q + du[:, 0] * v_max
        u_q = p.kp_q * e_q + integ[1] + we * (p.l_d * i_d + p.psi_p) + du[:, 1] * v_max
        lim_d = tf.clip_by_value(u_d, -v_max, v_max)
        room = tf.sqrt(tf.maximum(v_max * v_max - lim_d * lim_d, 1.0))
        lim_q = tf.clip_by_value(u_q, -room, room)
        ts = p.period_s
        integ = (integ[0] + p.ki_d * ts * (e_d + (lim_d - u_d) / p.kp_d), integ[1] + p.ki_q * ts * (e_q + (lim_q - u_q) / p.kp_q))
        u = pmsm.dq_to_ab(lim_d, lim_q, theta + p.comp_periods * ts * we, tf)
        return u, integ, raw, tf.sqrt(u_d**2 + u_q**2 + 1.0) / v_max

    def plant_step(self, x, u, load, b):
        tf = self.tf
        ia, ib = pmsm.dq_to_ab(x[0], x[1], x[3], tf)
        k = -b["v_dc"] * b["dead"] / PERIOD_S
        e = pmsm.abc_to_ab(*(k * tf.clip_by_value(i / inverter.DEAD_TIME_FADE_A, -1.0, 1.0) for i in pmsm.ab_to_abc(ia, ib)))
        p = {**b["plant"], "t_load_nm": load, "ripple_nm": 0.0, "ripple_phase_rad": 0.0}
        return pmsm.rk4_step(x, (u[0] + e[0], u[1] + e[1]), p, PERIOD_S, tf, substeps=SUBSTEPS)

    def loss(self, var, b, eps):
        """Weighted tracking error over the window (1.0 = the tuned FOC's own episode), plus effort and
        the penalties for exceeding current and voltage."""
        tf, c = self.tf, self.cfg
        steps = b["refs"].shape[0]

        def body(k, x, u_prev, integ, acc):
            ref = b["refs"][k]
            u, integ, raw, vu = self.control(var, x, integ, ref, b, eps[k])
            track = b["weight"] * ((ref[:, 0] - x[0]) ** 2 + (ref[:, 1] - x[1]) ** 2)
            i_s = tf.sqrt(x[0] ** 2 + x[1] ** 2 + 1e-3) / self.i_max
            extra = c["effort"] * tf.reduce_sum((raw / LIMIT) ** 2, -1) + c["over_current"] * tf.nn.relu(i_s - c["i_margin"]) ** 2 + c["over_voltage"] * tf.nn.relu(vu - 1.0) ** 2
            x = self.plant_step(x, u_prev, b["load"][k], b)
            return k + 1, x, u, integ, (acc[0] + track, acc[1] + extra)

        z = tf.zeros_like(b["v_dc"])
        x0 = tuple(tf.unstack(b["x"], axis=-1))
        *_, acc = tf.while_loop(lambda k, *_: k < steps, body, (tf.constant(0), x0, tuple(tf.unstack(b["u_prev"], axis=-1)), tuple(tf.unstack(b["integ"], axis=-1)), (z, z)), maximum_iterations=steps)
        track = tf.reduce_mean(acc[0]) / steps
        return track + tf.reduce_mean(acc[1]) / steps, track


def train(profile, params: FocParams, windows: Windows, cfg: dict, hidden, seed: int, start: list | None = None, deadline_s: float | None = None) -> dict:
    """Adam on the differentiable twin. ``start`` is an alternative initialization (method C)."""
    import time

    import tensorflow as tf

    si = profile.si()
    dt = DiffTwin(si, params, cfg["loss"])
    var = [tf.Variable(np.asarray(v, np.float32)) for layer in (start or init_weights(hidden, seed)) for v in layer]
    opt = tf.keras.optimizers.Adam(tf.keras.optimizers.schedules.CosineDecay(cfg["lr"], cfg["updates"]), global_clipnorm=1.0)
    steps = windows.refs.shape[0]

    @tf.function(jit_compile=True)
    def grad(b, eps):
        with tf.GradientTape() as tape:
            total, track = dt.loss(var, b, eps)
        return tape.gradient(total, var), total, track

    rng, hist, t0 = np.random.default_rng([seed, 13]), [], time.time()
    for it in range(cfg["updates"]):
        b = windows.take(rng.integers(0, len(windows), cfg["batch"]))
        eps = rng.standard_normal((steps, cfg["batch"], 3), dtype=np.float32)
        g, total, track = grad(b, eps)
        if not np.isfinite(float(total)):
            return {"diverged": True, "history": hist, "seconds": time.time() - t0}
        opt.apply_gradients(zip(g, var))
        if it % 50 == 0 or it == cfg["updates"] - 1:
            hist.append((it, float(total), float(track)))
        if deadline_s and time.time() - t0 > deadline_s:
            break
    return {"diverged": False, "weights": to_layers(var), "history": hist, "updates": it + 1, "seconds": time.time() - t0}


def to_layers(var) -> list:
    v = [np.asarray(a, dtype=np.float64) for a in var]
    return [(v[k], v[k + 1]) for k in range(0, len(v), 2)]


def policy(weights, profile, limit: float = LIMIT) -> ResidualPolicy:
    return ResidualPolicy(weights, default_in_scale(profile.si()), limit)
