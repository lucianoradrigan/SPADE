"""The drive as a reinforcement-learning environment, in batches; ``envs/ac_drive.py`` is its Gymnasium form.

One episode: a speed (held by the load machine), a starting current and a torque reference that jumps at random times. The
current reference is the MTPA point of the torque. Reward = −stage cost (``objective``), so an agent and an MPC with the
same weights pursue the same goal. The drive trips above 1.25 times the largest current: the episode ends, with a penalty.

The observation is what a drive measures or knows, scaled to about ±1: no motor parameter is in it.
"""

from __future__ import annotations

import numpy as np

from driveflow.control.ac_drive.objective import StageCost
from driveflow.control.ac_drive.plant import Drive, DriveBatch, load_drive, mtpa

#: reward of an overcurrent trip
TRIP_REWARD = -5.0
OBS = {
    "finite": ("i_d", "i_q", "i_d_error", "i_q_error", "torque_ref", "speed", "speed·i_d", "speed·i_q", "u_d_pending", "u_q_pending",
               "cos_theta", "sin_theta", "s_a", "s_b", "s_c"),
    "continuous": ("i_d", "i_q", "i_d_error", "i_q_error", "torque_ref", "speed", "speed·i_d", "speed·i_q", "u_d_pending", "u_q_pending"),
}


class DriveEnvBatch:
    def __init__(self, n: int, kind: str, cost: StageCost | None = None, seed: int = 0, steps: int = 400, change_every: float = 100.0,
                 drive: Drive | None = None, plant: Drive | None = None):
        """``drive``: nominal values (limits, references). ``plant``: the motor that is simulated, when it differs."""
        self.d = drive or load_drive(kind)
        self.cost, self.kind, self.n, self.steps = cost or StageCost(), kind, n, steps
        self.p_change = 1.0 / change_every
        self.sim = DriveBatch(n, kind, plant or self.d)
        self.rng = np.random.default_rng(seed)
        self.t_ref, self.i_ref, self.k = np.zeros(n), np.zeros((n, 2)), np.zeros(n, dtype=np.int64)
        self.obs_dim = len(OBS[kind])

    # -- references
    def set_reference(self, torque, mask=None) -> None:
        mask = np.ones(self.n, bool) if mask is None else mask
        self.t_ref[mask] = np.broadcast_to(torque, self.n)[mask]
        self.i_ref[mask] = np.stack(mtpa(self.d, self.t_ref[mask]), axis=-1)

    def _draw(self, mask) -> None:
        self.set_reference(self.rng.uniform(-self.d.rated_torque, self.d.rated_torque, self.n), mask)

    def reset(self, mask=None) -> np.ndarray:
        mask = np.ones(self.n, bool) if mask is None else mask
        m = int(mask.sum())
        rpm = self.rng.uniform(self.d.speed_min, self.d.speed_max, m)
        size, angle = 0.8 * self.d.i_max * np.sqrt(self.rng.uniform(size=m)), self.rng.uniform(np.pi / 2, 1.5 * np.pi, m)
        self.sim.reset(self.d.omega_e(rpm), np.stack([size * np.cos(angle), size * np.sin(angle)], axis=-1), self.rng.uniform(0, 2 * np.pi, m), mask)
        self._draw(mask)
        self.k[mask] = 0
        return self.observe()

    def observe(self) -> np.ndarray:
        s, d = self.sim, self.d
        w, i, u = s.w / d.omega_e(d.speed_max), s.i / d.i_max, s.pending_dq() / d.v_max
        cols = [i, self.i_ref / d.i_max - i, (self.t_ref / d.rated_torque)[:, None], w[:, None], w[:, None] * i, u]
        if self.kind == "finite":
            cols += [np.cos(s.theta)[:, None], np.sin(s.theta)[:, None], s.pending - 0.5]
        return np.concatenate(cols, axis=1).astype(np.float32)

    def measurement(self, j: int = 0) -> dict:
        s = self.sim
        return {"i": s.i[j], "theta": float(s.theta[j]), "omega_e": float(s.w[j]), "pending": s.pending[j], "applied": s.applied[j],
                "i_ref": self.i_ref[j], "t_ref": float(self.t_ref[j])}

    def advance(self, action):
        """One period without any new start: (observation, reward, tripped, terms)."""
        s, d, before = self.sim, self.d, self.sim.pending
        s.step(action)
        effort = np.abs(s.pending - before).sum(axis=1) / 3 if self.kind == "finite" else ((s.pending - before) ** 2).sum(axis=1) / d.v_max**2
        terms = self.cost.terms(d, s.i, self.i_ref, self.t_ref, effort)
        trip = ~(np.hypot(s.i[:, 0], s.i[:, 1]) <= d.trip_factor * d.i_max)
        reward = np.where(trip, TRIP_REWARD, -sum(terms.values()))
        change = (self.rng.uniform(size=self.n) < self.p_change) & ~trip
        if change.any():
            self._draw(change)
        return self.observe(), reward, trip, terms

    def step(self, action):
        """(obs, reward, tripped, episode over, info). A drive that ended starts again by itself; ``info["next"]`` is the
        observation before that new start."""
        nxt, reward, trip, terms = self.advance(action)
        self.k += 1
        over = trip | (self.k >= self.steps)
        return self.reset(over) if over.any() else nxt, reward, trip, over, {"next": nxt, "terms": terms}
