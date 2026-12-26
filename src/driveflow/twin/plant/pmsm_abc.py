"""PMSM written with the three phase windings: for the faults the dq model cannot represent, an open
phase and a phase with another resistance.

    v - v_n = R_abc·i + d/dt( L_abc(theta)·i + psi_abc(theta) ),   i = W·x

``W`` is a basis of the currents the connections allow. Healthy: ia + ib + ic = 0, two unknowns. One
phase open: that current is 0 as well, one unknown. Projecting the equations on ``W`` removes the
neutral voltage and the open terminal's voltage, so both cases are the same code. The inductances are
the standard phase expressions L_xy(theta), not the rotation of the dq matrix, so criterion P5 compares
two separate formulations."""

from __future__ import annotations

import numpy as np

SHIFT = np.array([0.0, -2.0 * np.pi / 3.0, 2.0 * np.pi / 3.0])
#: columns: current pattern of i_alpha and of i_beta (inverse Clarke, amplitude invariant)
W_HEALTHY = np.array([[1.0, 0.0], [-0.5, np.sqrt(3.0) / 2.0], [-0.5, -np.sqrt(3.0) / 2.0]])
#: with phase k open the other two carry +x and -x
W_OPEN = np.array([[[0.0], [1.0], [-1.0]], [[1.0], [0.0], [-1.0]], [[1.0], [-1.0], [0.0]]])


def _inductance(theta, l_d, l_q):
    """L_abc and dL_abc/dtheta, shape (n, 3, 3), with no leakage term (it is inside l_d and l_q)."""
    mean, ripple = (l_d + l_q) / 3.0, (l_d - l_q) / 3.0
    s = SHIFT[:, None] + SHIFT[None, :]
    arg = 2.0 * theta[:, None, None] + s
    const = np.where(np.eye(3, dtype=bool), 1.0, -0.5)
    l = mean[:, None, None] * const + ripple[:, None, None] * np.cos(arg)
    return l, -2.0 * ripple[:, None, None] * np.sin(arg)


def currents(x, w):
    return np.einsum("ij,nj->ni", w, x)


def rhs(x, theta, omega, v_abc, r_abc, p, w):
    """dx/dt and the electromagnetic torque. ``x`` is (n, 1 or 2)."""
    omega_e = p["pole_pairs"] * omega
    l, dl = _inductance(theta, p["l_d"], p["l_q"])
    dpsi = -p["psi_p"][:, None] * np.sin(theta[:, None] + SHIFT)
    i = currents(x, w)
    emf = omega_e[:, None] * (np.einsum("nij,nj->ni", dl, i) + dpsi)
    b = np.einsum("ij,ni->nj", w, v_abc - r_abc * i - emf)
    m = np.einsum("ij,nik,kl->njl", w, l, w)
    if w.shape[1] == 1:
        dx = b / m[:, :, 0]
    else:
        det = m[:, 0, 0] * m[:, 1, 1] - m[:, 0, 1] * m[:, 1, 0]
        dx = np.stack([(m[:, 1, 1] * b[:, 0] - m[:, 0, 1] * b[:, 1]) / det, (m[:, 0, 0] * b[:, 1] - m[:, 1, 0] * b[:, 0]) / det], -1)
    torque = p["pole_pairs"] * (0.5 * np.einsum("ni,nij,nj->n", i, dl, i) + np.einsum("ni,ni->n", i, dpsi))
    return dx, torque


def step(i_dq, omega, theta, u_ab, p, r_abc, dt_s, open_phase: int | None = None, substeps: int = 4):
    """One period with the stator-frame voltage held, from and to the (i_d, i_q, omega, theta_e) state.

    ``r_abc`` is (n, 3). ``open_phase`` 0, 1 or 2 applies to the whole call: group the motors by fault."""
    w = W_HEALTHY if open_phase is None else W_OPEN[open_phase]
    v_abc = np.stack(u_ab, -1) @ W_HEALTHY.T
    c, s = np.cos(theta), np.sin(theta)
    i_abc = np.stack([c * i_dq[0] - s * i_dq[1], s * i_dq[0] + c * i_dq[1]], -1) @ W_HEALTHY.T
    x = i_abc @ np.linalg.pinv(w).T
    h = dt_s / substeps

    def deriv(x, om, th):
        dx, torque = rhs(x, th, om, v_abc, r_abc, p, w)
        t_net = torque - p["b"] * om - p["t_load_nm"] + p["ripple_nm"] * np.sin(th / p["pole_pairs"] + p["ripple_phase_rad"])
        return dx, t_net / p["j"], p["pole_pairs"] * om

    for _ in range(substeps):
        k1 = deriv(x, omega, theta)
        k2 = deriv(x + 0.5 * h * k1[0], omega + 0.5 * h * k1[1], theta + 0.5 * h * k1[2])
        k3 = deriv(x + 0.5 * h * k2[0], omega + 0.5 * h * k2[1], theta + 0.5 * h * k2[2])
        k4 = deriv(x + h * k3[0], omega + h * k3[1], theta + h * k3[2])
        x, omega, theta = (a + h / 6.0 * (b1 + 2 * b2 + 2 * b3 + b4) for a, b1, b2, b3, b4 in zip((x, omega, theta), k1, k2, k3, k4))
    i_abc = currents(x, w)
    a, b = i_abc[:, 0], (i_abc[:, 1] - i_abc[:, 2]) / np.sqrt(3.0)
    c, s = np.cos(theta), np.sin(theta)
    return (c * a + s * b, c * b - s * a, omega, theta), i_abc
