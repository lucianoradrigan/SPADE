"""One stage cost for MPC and DRL.

    l(k) = w_i·|i* − i|²/I² + w_T·(T* − T)²/T_N² + w_Cu·|i|²/I² + w_u·effort + w_d·max(0, i_d/I)² + w_lim·max(0, |i|/I − 1)²

``effort`` is what the control changes in one period: |u − u_prev|²/V² for a voltage vector, and (legs that switch)/3 for
a switching state. The MPC minimizes the sum of l over its horizon with a model; the agent maximizes the discounted sum
of the reward r = −l that it experiences. I, T_N and V are the largest current, the rated torque and V_dc/√3. The term of
i_d > 0 belongs to the torque cost: without a current reference the same torque also exists at a positive i_d, with more current.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from driveflow.control.ac_drive.plant import Drive

TERMS = ("current", "torque", "copper", "effort", "field", "limit")
#: name -> (label, weights): what the menu of the page offers
PRESETS = {
    "current_effort": ("Current tracking + control effort", {"current": 1.0, "torque": 0.0, "copper": 0.0, "effort": 0.002, "field": 0.0}),
    "current": ("Current tracking", {"current": 1.0, "torque": 0.0, "copper": 0.0, "effort": 0.0, "field": 0.0}),
    "torque_loss": ("Torque tracking + copper loss", {"current": 0.0, "torque": 1.0, "copper": 0.01, "effort": 0.002, "field": 10.0}),
}
LIMIT_WEIGHT = 10.0


@dataclasses.dataclass(frozen=True)
class StageCost:
    current: float = 1.0
    torque: float = 0.0
    copper: float = 0.0
    effort: float = 0.0
    field: float = 0.0
    limit: float = LIMIT_WEIGHT

    def __post_init__(self):
        for f in dataclasses.fields(self):
            v = getattr(self, f.name)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
                raise ValueError(f"the weight {f.name!r} must be a finite number >= 0, got {v!r}")
        if self.current + self.torque <= 0:
            raise ValueError("the cost needs a tracking term: give a weight to the current or to the torque")

    @classmethod
    def preset(cls, name: str) -> "StageCost":
        return cls(**PRESETS[name][1])

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    def terms(self, d: Drive, i, i_ref, t_ref, effort) -> dict:
        """Weighted terms; ``i`` and ``i_ref`` are (…, 2) in A, ``effort`` is dimensionless."""
        e = i_ref - i
        square = i[..., 0] ** 2 + i[..., 1] ** 2
        return {
            "current": self.current * (e[..., 0] ** 2 + e[..., 1] ** 2) / d.i_max**2,
            "torque": self.torque * ((t_ref - d.torque(i[..., 0], i[..., 1])) / d.rated_torque) ** 2,
            "copper": self.copper * square / d.i_max**2,
            "effort": self.effort * effort,
            "field": self.field * np.maximum(0.0, i[..., 0] / d.i_max) ** 2,
            "limit": self.limit * np.maximum(0.0, np.sqrt(square) / d.i_max - 1.0) ** 2,
        }

    def __call__(self, d: Drive, i, i_ref, t_ref, effort):
        return sum(self.terms(d, i, i_ref, t_ref, effort).values())

    def latex(self, kind: str) -> str:
        """The stage cost with its numbers, without the terms whose weight is zero."""
        effort = r"\frac{n_{sw}}{3}" if kind == "finite" else r"\frac{\lVert u_{dq}-u_{dq}^{prev}\rVert^2}{V_{max}^2}"
        parts = ((self.current, r"\frac{\lVert i_{dq}^{*}-i_{dq}\rVert^2}{I_{max}^2}"), (self.torque, r"\frac{(T^{*}-T)^2}{T_N^2}"),
                 (self.copper, r"\frac{\lVert i_{dq}\rVert^2}{I_{max}^2}"), (self.effort, effort), (self.field, r"\max\!\left(0,\tfrac{i_d}{I_{max}}\right)^{2}"),
                 (self.limit, r"\max\!\left(0,\tfrac{\lVert i_{dq}\rVert}{I_{max}}-1\right)^{2}"))
        shown = [(rf"{w:g}\," if w != 1 else "") + x for w, x in parts if w > 0]
        if len(shown) <= 3:
            return r"\ell = " + " + ".join(shown)
        return r"\begin{aligned}\ell ={}& " + " + ".join(shown[:-2]) + r" \\ &+ " + " + ".join(shown[-2:]) + r"\end{aligned}"   # one line does not fit in its box
