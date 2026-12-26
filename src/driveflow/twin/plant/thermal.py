"""Two-node thermal network: winding and housing (with the magnets), to a fixed ambient.

``r_s`` grows and ``psi_p`` falls with temperature. No parameter has a source: every result of this
module is **uncalibrated** (docs/MOTOR_TWIN.md)."""

from __future__ import annotations

import numpy as np


def matrices(th):
    """dT/dt = A·T + b for T = (winding, housing) - ambient, with p_loss in the winding."""
    a = np.array([[-1.0 / (th["r_th_wh"] * th["c_th_w"]), 1.0 / (th["r_th_wh"] * th["c_th_w"])],
                  [1.0 / (th["r_th_wh"] * th["c_th_h"]), -(1.0 / th["r_th_wh"] + 1.0 / th["r_th_ha"]) / th["c_th_h"]]])
    return a, np.array([1.0 / th["c_th_w"], 0.0])


class ThermalModel:
    """Exact discretization for a loss held during ``dt_s``: any step size gives the same answer."""

    def __init__(self, si: dict, dt_s: float):
        from scipy.linalg import expm

        self.si, self.dt_s = si, dt_s
        a, b = matrices(si)
        self.a, self.b = a, b
        self.ad = expm(a * dt_s)
        self.bd = np.linalg.solve(a, (self.ad - np.eye(2)) @ b)

    def step(self, t_w, t_h, p_loss_w):
        """Temperatures in °C after ``dt_s`` with a constant winding loss."""
        amb = self.si["temp_ambient"]
        w, h = t_w - amb, t_h - amb
        return (amb + self.ad[0, 0] * w + self.ad[0, 1] * h + self.bd[0] * p_loss_w,
                amb + self.ad[1, 0] * w + self.ad[1, 1] * h + self.bd[1] * p_loss_w)

    def analytic(self, t_s, p_loss_w):
        """Closed-form response from ambient to a constant loss, by eigenvalues. Independent of ``step``."""
        lam, v = (np.real(m) for m in np.linalg.eig(self.a))  # a passive RC network has real modes
        steady = -np.linalg.solve(self.a, self.b) * p_loss_w
        c = np.linalg.solve(v, -steady)
        t = np.atleast_1d(np.asarray(t_s, dtype=float))
        return self.si["temp_ambient"] + steady[:, None] + (v * c) @ np.exp(np.outer(lam, t))


def r_s_scale(t_w, si):
    return 1.0 + si["alpha_copper"] * (t_w - si["temp_reference"])


def psi_p_scale(t_h, si):
    return 1.0 + si["alpha_magnet"] * (t_h - si["temp_reference"])


def winding_after(si: dict, r_s, i_s, duration_s: float, dt_s: float = 0.25):
    """Winding temperature after ``duration_s`` at a constant current amplitude, from ambient, with the
    resistance following the temperature. The highest value of the cycle is the last one."""
    model = ThermalModel(si, dt_s)
    t_w = t_h = np.full(np.shape(i_s), si["temp_ambient"], dtype=float)
    for _ in range(int(round(duration_s / dt_s))):
        t_w, t_h = model.step(t_w, t_h, 1.5 * r_s * r_s_scale(t_w, si) * np.square(i_s))
    return t_w
