"""``SPADE/PmsmDrive-v0``: torque control of a commercial PMSM drive (``control.ac_drive``) as a Gymnasium environment.

One drive of ``DriveEnvBatch``, so the numbers are those of the batch the agents of RL Lab train on. ``action_set``:

- ``"continuous"`` (default): dq voltage as a share of V_dc/√3, limited to that circle.
- ``"finite"``: one of the eight switching states of the inverter, ``Discrete(8)``.

The reward is minus the stage cost of ``control.ac_drive.objective``, whose weights are ``cost``.
"""

from __future__ import annotations

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from driveflow.control.ac_drive.env import OBS, TRIP_REWARD, DriveEnvBatch
from driveflow.control.ac_drive.objective import StageCost
from driveflow.control.ac_drive.plant import load_drive

#: term -> what the user reads
TERM_FORMULAS = {
    "current": "w · |i* − i|² / I²", "torque": "w · (T* − T)² / T_N²", "copper": "w · |i|² / I²",
    "effort": "w · |Δu|² / V² (voltage) or w · legs that switch / 3 (switching state)", "field": "w · max(0, i_d / I)²", "limit": "w · max(0, |i|/I − 1)²",
}


class PmsmDriveEnv(gym.Env):
    metadata = {"render_modes": [], "plant_profile_id": "native:pmsm_drive_v1"}

    def __init__(self, action_set: str = "continuous", cost: dict | None = None, duration_s: float = 0.02, render_mode: str | None = None):
        if render_mode is not None:
            raise ValueError("PmsmDriveEnv has no render modes; plot info signals instead.")
        self.d = load_drive(action_set)
        self.tau, self.n_steps = self.d.t_s, int(round(duration_s / self.d.t_s))
        if self.n_steps < 1:
            raise ValueError(f"duration_s must be at least one control period ({self.d.t_s:g} s), got {duration_s!r}")
        self.cost = StageCost(**cost) if cost else StageCost()
        self.batch = DriveEnvBatch(1, action_set, self.cost, steps=self.n_steps)
        names = OBS[action_set]
        self.metadata = {**self.metadata, "tau_s": self.tau, "observation_names": names, "observation_units": ("1",) * len(names), "observation_scales": (1.0,) * len(names),
                         "action_names": ("switching_state",) if action_set == "finite" else ("u_d_share", "u_q_share"), "action_units": ("1",) * (1 if action_set == "finite" else 2),
                         "limits": {"current_a": self.d.i_max, "trip_current_a": self.d.trip_factor * self.d.i_max, "voltage_v": self.d.v_max, "torque_nm": self.d.rated_torque}}
        self.action_space = spaces.Discrete(8) if action_set == "finite" else spaces.Box(-1.0, 1.0, shape=(2,), dtype=np.float64)
        self.observation_space = spaces.Box(-np.inf, np.inf, shape=(len(names),), dtype=np.float32)
        self._ready = False

    def describe_reward(self) -> list[dict]:
        return [{"kind": k, "weight": w, "enabled": w > 0, "formula": TERM_FORMULAS[k]} for k, w in self.cost.to_dict().items()]

    def _info(self) -> dict:
        b, s = self.batch, self.batch.sim
        return {"i_d_a": float(s.i[0, 0]), "i_q_a": float(s.i[0, 1]), "i_d_ref_a": float(b.i_ref[0, 0]), "i_q_ref_a": float(b.i_ref[0, 1]), "torque_nm": float(s.torque()[0]),
                "torque_ref_nm": float(b.t_ref[0]), "speed_rpm": float(s.w[0] / self.d.pole_pairs * 30 / np.pi), "u_d_v": float(s.u_dq[0, 0]), "u_q_v": float(s.u_dq[0, 1]),
                "step": self._k, "t_s": self._k * self.tau}

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        """``options``: ``speed_rpm`` and ``torque_ref_nm`` fix what is drawn otherwise."""
        super().reset(seed=seed)
        self.batch.rng, self._k = self.np_random, 0
        self.batch.reset()
        options = options or {}
        if options.get("speed_rpm") is not None:
            self.batch.sim.reset(self.d.omega_e(float(options["speed_rpm"])), self.batch.sim.i.copy(), self.batch.sim.theta.copy())
        if options.get("torque_ref_nm") is not None:
            self.batch.set_reference(float(options["torque_ref_nm"]))
        self._ready = True
        return self.batch.observe()[0], self._info()

    def step(self, action):
        if not self._ready:
            raise RuntimeError("Call reset() before step().")
        if self.batch.kind == "finite":
            if not self.action_space.contains(action):
                raise ValueError(f"Action must be an integer from 0 to 7, got {action!r}")
            command = np.array([int(action)])
        else:
            a = np.asarray(action, dtype=np.float64).reshape(1, 2)
            if not np.all(np.isfinite(a)):
                raise ValueError(f"Action must be finite, got {action!r}")
            command = self.d.v_max * a
        obs, reward, tripped, terms = self.batch.advance(command)
        self._k += 1
        info = {**self._info(), "reward_terms": {k: float(v[0]) for k, v in terms.items()}}
        trip, over = bool(tripped[0]), self._k >= self.n_steps
        if trip:
            info["termination"] = "limit_violation:stator_current"
        elif over:
            info["truncation"] = "horizon"
        return obs[0], float(reward[0]), trip, over and not trip, info


__all__ = ["PmsmDriveEnv", "TERM_FORMULAS", "TRIP_REWARD"]
