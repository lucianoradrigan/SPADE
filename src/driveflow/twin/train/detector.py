"""Residual anomaly detector (MT7): a nominal one-step model of the currents, summarized every 100 ms.

    residual   r(k+1) = i_measured(k+1) - model(i_measured(k), voltage that acts from k to k+1)
    window     mean, RMS and amplitude at 1x and 2x electrical and 1x mechanical of r_d, r_q and of the
               speed error, demodulated with the measured angle
    reference  the first healthy windows of the same machine: everything is a change with respect to it

Two detectors read the same features: deterministic thresholds and a small network. Their output is an
*AI SUGGESTION — REQUIRES VERIFICATION*; it never trips the inverter. A detector that has no healthy
reference of the machine says nothing. SIMULATED."""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.twin.plant import pmsm

WINDOW = 1000                  # control periods: 100 ms
SETTLE, REFERENCE = 3, 5       # windows
HISTORY = 5                    # the slow statistic averages up to this many windows
SIGNALS = ("r_d", "r_q", "r_w")
COMPONENTS = ("mean", "1x_electrical", "2x_electrical", "1x_mechanical")
FEATURES = tuple(f"{s}_{c}_{h}" for h in ("window", "history") for s in SIGNALS for c in (*COMPONENTS, "rms"))
MAX_MACS = 2000


class ResidualAccumulator:
    """Batched. ``step(measured, u_ab, omega_ref)`` once per control period, with the voltage the
    controller has just computed; returns the summary of a window when it closes, else ``None``."""

    def __init__(self, si: dict, n_env: int, period_s: float = 1e-4, window: int = WINDOW):
        self.p, self.n, self.dt, self.window = {k: float(si[k]) for k in ("r_s", "l_d", "l_q", "psi_p", "pole_pairs")}, n_env, period_s, window
        self.u = [(np.zeros(n_env), np.zeros(n_env))] * 2   # commanded at k-1 (acts k..k+1) and at k
        self.pred = None
        self.theta_m = np.zeros(n_env)
        self.theta_prev = None
        self._clear()

    def _clear(self):
        self.count = 0
        self.sums = np.zeros((3, 4, self.n), dtype=complex)
        self.squares = np.zeros((3, self.n))

    def _predict(self, i_d, i_q, theta, omega_e, u):
        """Second-order step of the nominal model; the stator voltage is seen from the mid-angle."""
        p = self.p
        u_d, u_q = pmsm.ab_to_dq(u[0], u[1], theta + 0.5 * self.dt * omega_e)
        rate = lambda d, q: ((u_d - p["r_s"] * d + omega_e * p["l_q"] * q) / p["l_d"], (u_q - p["r_s"] * q - omega_e * (p["l_d"] * d + p["psi_p"])) / p["l_q"])
        a, b = rate(i_d, i_q)
        a, b = rate(i_d + 0.5 * self.dt * a, i_q + 0.5 * self.dt * b)
        return i_d + self.dt * a, i_q + self.dt * b

    def step(self, m, u_ab, omega_ref):
        i_d, i_q = pmsm.ab_to_dq(*pmsm.abc_to_ab(m.i_abc_a[:, 0], m.i_abc_a[:, 1], m.i_abc_a[:, 2]), m.theta_e_rad)
        omega_e = self.p["pole_pairs"] * m.omega_rad_s
        if self.theta_prev is not None:
            d = m.theta_e_rad - self.theta_prev
            self.theta_m = self.theta_m + (d - 2 * np.pi * np.round(d / (2 * np.pi))) / self.p["pole_pairs"]
        self.theta_prev = m.theta_e_rad
        out = None
        if self.pred is not None:
            r = np.stack([i_d - self.pred[0], i_q - self.pred[1], m.omega_rad_s - omega_ref])
            e = np.exp(-1j * m.theta_e_rad)
            for k, w in enumerate((1.0, e, e * e, np.exp(-1j * self.theta_m))):
                self.sums[:, k] += r * w
            self.squares += r * r
            self.count += 1
            if self.count == self.window:
                out = self.sums / self.window, np.sqrt(self.squares / self.window)
                self._clear()
        # the voltage computed at k-1 acts between k and k+1
        self.pred = self._predict(i_d, i_q, m.theta_e_rad, omega_e, self.u[1])
        self.u = [self.u[1], tuple(np.array(v) for v in u_ab)]
        return out


def statistics(sums, rms) -> np.ndarray:
    """(windows after the reference, n, features). ``sums`` (w, 3, 4, n) and ``rms`` (w, 3, n) are the
    windows after settling; the first ``REFERENCE`` ones are the machine's healthy reference.
    Every entry is a change divided by the noise the reference itself shows for that signal."""
    ref_s, ref_r = sums[:REFERENCE].mean(0), rms[:REFERENCE].mean(0)
    sigma = np.sqrt(np.maximum(ref_r**2 - np.abs(ref_s[:, 0]) ** 2, 1e-12)) / np.sqrt(WINDOW)   # of a window's mean
    rows = []
    for w in range(REFERENCE, len(sums)):
        part = []
        for first in (w, max(REFERENCE, w - HISTORY + 1)):
            n_w = np.sqrt(w - first + 1)
            ds, dr = sums[first: w + 1].mean(0) - ref_s, rms[first: w + 1].mean(0) - ref_r
            for s in range(3):
                part += [n_w * np.abs(ds[s, c]) / sigma[s] for c in range(4)] + [n_w * np.abs(dr[s]) / sigma[s]]
        rows.append(np.stack(part, -1))
    return np.stack(rows)


@dataclasses.dataclass
class Thresholds:
    """Deterministic baseline: an alarm if any feature is over its limit."""

    limits: np.ndarray

    def score(self, z, context=None):
        return (z / self.limits).max(-1)

    def alarm(self, z, context=None):
        return self.score(z) > 1.0

    @classmethod
    def fit(cls, z_healthy, target: float) -> "Thresholds":
        """The same per-feature quantile for all, chosen so that the union alarms on ``target`` of the
        healthy windows."""
        flat = z_healthy.reshape(-1, z_healthy.shape[-1])
        lo, hi = 1.0 - target, 1.0
        for _ in range(30):
            q = 0.5 * (lo + hi)
            lim = np.quantile(flat, q, axis=0)
            if (flat > lim).any(-1).mean() > target:
                lo = q
            else:
                hi = q
        return cls(np.quantile(flat, hi, axis=0))


@dataclasses.dataclass
class DetectorNet:
    """Small ReLU network over log features and the operating point (speed, d and q current)."""

    weights: list
    mean: np.ndarray
    scale: np.ndarray
    threshold: float = 0.0

    @property
    def macs(self) -> int:
        return int(sum(w.size for w, _ in self.weights))

    @staticmethod
    def inputs(z, context):
        return np.concatenate([np.log1p(z), np.broadcast_to(context, (*z.shape[:-1], context.shape[-1]))], -1)

    def score(self, z, context):
        a = (self.inputs(z, context) - self.mean) * self.scale
        for k, (w, b) in enumerate(self.weights):
            a = a @ w + b
            if k < len(self.weights) - 1:
                a = np.maximum(a, 0.0)
        return a[..., 0]

    def alarm(self, z, context):
        return self.score(z, context) > self.threshold

    def unit_score(self, z, context):
        """The score the boards and the page give: 0 to 2, above 1 is an alarm, like the thresholds."""
        return 2.0 / (1.0 + np.exp(self.threshold - self.score(z, context)))

    def calibrate(self, z_healthy, context, target: float) -> "DetectorNet":
        self.threshold = float(np.quantile(self.score(z_healthy, context), 1.0 - target))
        return self


def train_net(z, context, faulted, cfg: dict, seed: int) -> DetectorNet:
    """``z`` (w, n, f), ``faulted`` (n,): every scored window of a faulted episode is positive. The
    held-out part for early stopping is made of whole conditions."""
    import tensorflow as tf

    tf.keras.utils.set_random_seed(seed)
    x = DetectorNet.inputs(z, context)
    n = x.shape[1]
    held = np.random.default_rng([seed, 5]).permutation(n) < int(cfg["held_out"] * n)
    flat = lambda mask: (x[:, mask].reshape(-1, x.shape[-1]).astype(np.float32), np.broadcast_to(faulted[mask], (len(x), mask.sum())).reshape(-1).astype(np.float32))
    xt, yt = flat(~held)
    mean, scale = xt.mean(0), 1.0 / np.maximum(xt.std(0), 1e-6)
    norm = lambda a: (a - mean) * scale
    model = tf.keras.Sequential([tf.keras.Input((x.shape[-1],)), *[tf.keras.layers.Dense(h, activation="relu", kernel_regularizer=tf.keras.regularizers.l2(cfg["l2"])) for h in cfg["hidden"]], tf.keras.layers.Dense(1)])
    model.compile(tf.keras.optimizers.Adam(cfg["lr"]), tf.keras.losses.BinaryCrossentropy(from_logits=True))
    xh, yh = flat(held)
    model.fit(norm(xt), yt, validation_data=(norm(xh), yh), epochs=cfg["epochs"], batch_size=cfg["batch"], verbose=0, callbacks=[tf.keras.callbacks.EarlyStopping(patience=cfg["patience"], restore_best_weights=True)])
    v = [np.asarray(a, dtype=float) for a in model.get_weights()]
    net = DetectorNet([(v[k], v[k + 1]) for k in range(0, len(v), 2)], mean.astype(float), scale.astype(float))
    if net.macs > MAX_MACS:
        raise ValueError(f"{net.macs} MAC: the detector allows {MAX_MACS}")
    return net


def evaluate(alarm, kinds, omega, zones=((0, 100), (100, 200), (200, 1e9)), first: int = 5) -> dict:
    """Criterion F1. ``alarm`` (w, n); ``kinds`` (n,) with ``None`` for healthy. Rates with their
    95 % Wilson interval, per fault and per speed zone."""
    kinds = np.array([k or "healthy" for k in kinds])
    healthy = kinds == "healthy"
    hit = alarm[:first].any(0)
    out = {"false_alarm": wilson(alarm[:, healthy].sum(), alarm[:, healthy].size), "healthy_episodes_alarmed": wilson(alarm[:, healthy].any(0).sum(), healthy.sum()), "faults": {}}
    for k in sorted(set(kinds) - {"healthy"}):
        m = kinds == k
        out["faults"][k] = {"detection": wilson(hit[m].sum(), m.sum()), "per_window": float(alarm[:, m].mean()),
                            "by_speed": {f"{lo:g}-{hi:g}" if hi < 1e8 else f">{lo:g}": wilson(hit[m & (omega >= lo) & (omega < hi)].sum(), (m & (omega >= lo) & (omega < hi)).sum()) for lo, hi in zones}}
    out["pass"] = bool(out["false_alarm"]["rate"] <= 0.01 and all(f["detection"]["rate"] >= 0.90 for f in out["faults"].values()))
    return out


def wilson(k, n, z: float = 1.959964) -> dict:
    k, n = int(k), int(n)
    if n == 0:
        return {"k": 0, "n": 0, "rate": None, "low": None, "high": None}
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"k": k, "n": n, "rate": p, "low": float(max(mid - half, 0.0)), "high": float(min(mid + half, 1.0))}
