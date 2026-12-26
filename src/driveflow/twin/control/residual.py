"""Bounded residual policy (decision D8): u = u_FOC + clip(net(x), ±limit)·V_max.

A small ReLU network over measured, normalized signals: e_d, e_q, i_d, i_q, omega_e, V_dc. With the
policy off the controller is exactly the FOC, and no policy can command the inverter alone."""

from __future__ import annotations

import dataclasses

import numpy as np

INPUTS = ("e_d_a", "e_q_a", "i_d_a", "i_q_a", "omega_e_rad_s", "v_dc_v")
LIMIT = 0.10
MAX_MACS = 100
MAX_LAYERS, MAX_WIDTH, MAX_BIASES = 3, 12, 26


@dataclasses.dataclass
class ResidualPolicy:
    weights: list                 # [(kernel (inputs, units), bias (units,)), ...], Keras order
    in_scale: np.ndarray
    limit: float = LIMIT
    enabled: bool = True

    def __post_init__(self):
        self.weights = [(np.asarray(w, dtype=np.float64), np.asarray(b, dtype=np.float64)) for w, b in self.weights]
        self.in_scale = np.asarray(self.in_scale, dtype=np.float64)
        n = len(INPUTS)
        for w, b in self.weights:
            if w.shape != (n, len(b)) or not (np.isfinite(w).all() and np.isfinite(b).all()):
                raise ValueError(f"bad layer: kernel {w.shape}, bias {b.shape}, {n} inputs")
            n = len(b)
        if n != 2:
            raise ValueError("the residual has two outputs (d, q)")
        if self.macs > MAX_MACS:
            raise ValueError(f"{self.macs} MAC: the ISR allows {MAX_MACS} (criterion M2)")
        if len(self.weights) > MAX_LAYERS or max(self.widths) > MAX_WIDTH or sum(self.widths) > MAX_BIASES:
            raise ValueError("the network does not fit in spade_params_t")
        if not 0.0 < self.limit <= LIMIT:
            raise ValueError(f"the residual limit must be in (0, {LIMIT}] of V_max (decision D8)")

    @property
    def widths(self) -> list[int]:
        return [len(b) for _, b in self.weights]

    @property
    def macs(self) -> int:
        return int(sum(w.size for w, _ in self.weights))

    def __call__(self, e_d, e_q, i_d, i_q, omega_e, v_dc):
        if not self.enabled:
            z = np.zeros(np.shape(e_d))
            return z, z
        a = np.stack(np.broadcast_arrays(e_d, e_q, i_d, i_q, omega_e, v_dc), -1) * self.in_scale
        for k, (w, b) in enumerate(self.weights):
            a = a @ w + b
            if k < len(self.weights) - 1:
                a = np.maximum(a, 0.0)
        a = np.clip(a, -self.limit, self.limit)
        return a[..., 0], a[..., 1]


def default_in_scale(si: dict) -> np.ndarray:
    """Fixed physical scales from the profile, not statistics of the data."""
    return 1.0 / np.array([si["i_max"] / 4, si["i_max"] / 4, si["i_max"], si["i_max"], si["pole_pairs"] * si["omega_nominal"], si["v_dc"]])
