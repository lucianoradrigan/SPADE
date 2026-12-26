"""PMSM in the rotor frame with its mechanics: one right-hand side for NumPy and TensorFlow.

States ``(i_d, i_q, omega, theta_e)``: A, A, mechanical rad/s, electrical rad. Every state, input and
parameter is an array of shape ``(n_env,)`` (or a TensorFlow tensor), so a batch costs little more than
one motor. Peak, per-phase values; torque constant 1.5·p.

``hold`` says in which frame the voltage is constant during a control period:

- ``"ab"`` (default): the stator frame, what an inverter does. The rotor turns under the voltage.
- ``"dq"``: the rotor frame, what ``pmsm_v1`` does. Only for the comparison of criterion P1.

The parameters are a dict (see :func:`params_from_si`); ``t_load_nm`` and the ripple are part of it.
"""

from __future__ import annotations

import numpy as np

#: RK4 substeps per control period of 100 µs (criterion P2)
SUBSTEPS = 4
STATE_NAMES = ("i_d_a", "i_q_a", "omega_rad_s", "theta_e_rad")


def params_from_si(si: dict, n_env: int = 1, **overrides) -> dict:
    """Plant parameters for a batch from ``MotorProfile.si()``; an override is a scalar or ``(n_env,)``."""
    base = {
        "r_s": si["r_s"], "l_d": si["l_d"], "l_q": si["l_q"], "psi_p": si["psi_p"], "pole_pairs": si["pole_pairs"],
        "j": si["j_rotor"] + si["j_load"], "b": si["b_viscous"], "t_load_nm": 0.0,
        "ripple_nm": 0.0, "ripple_phase_rad": 0.0,
    }
    unknown = set(overrides) - set(base)
    if unknown:
        raise KeyError(f"unknown plant parameters: {sorted(unknown)}")
    base.update(overrides)
    return {k: np.broadcast_to(np.asarray(v, dtype=np.float64), (n_env,)).copy() for k, v in base.items()}


def torque_nm(i_d, i_q, p):
    return 1.5 * p["pole_pairs"] * (p["psi_p"] + (p["l_d"] - p["l_q"]) * i_d) * i_q


def f(x, u, p, xp, hold: str = "ab"):
    """dx/dt. ``u`` is ``(u_alpha, u_beta)`` or, with ``hold="dq"``, ``(u_d, u_q)``, in V."""
    i_d, i_q, omega, theta = x
    if hold == "ab":
        c, s = xp.cos(theta), xp.sin(theta)
        u_d, u_q = c * u[0] + s * u[1], c * u[1] - s * u[0]
    else:
        u_d, u_q = u
    omega_e = p["pole_pairs"] * omega
    di_d = (u_d - p["r_s"] * i_d + omega_e * p["l_q"] * i_q) / p["l_d"]
    di_q = (u_q - p["r_s"] * i_q - omega_e * (p["l_d"] * i_d + p["psi_p"])) / p["l_q"]
    t_net = torque_nm(i_d, i_q, p) - p["b"] * omega - p["t_load_nm"] + p["ripple_nm"] * xp.sin(theta / p["pole_pairs"] + p["ripple_phase_rad"])
    return di_d, di_q, t_net / p["j"], omega_e


def f_energy(x, u, p, xp, hold: str = "ab"):
    """The same right-hand side with five energies appended, integrated with the same scheme: input,
    copper loss, friction, load work and |input power|. Used by the energy balance (criterion P3)."""
    dx = f(x[:4], u, p, xp, hold)
    i_d, i_q, omega, theta = x[:4]
    if hold == "ab":
        c, s = xp.cos(theta), xp.sin(theta)
        u_d, u_q = c * u[0] + s * u[1], c * u[1] - s * u[0]
    else:
        u_d, u_q = u
    p_in = 1.5 * (u_d * i_d + u_q * i_q)
    return dx + (p_in, 1.5 * p["r_s"] * (i_d * i_d + i_q * i_q), p["b"] * omega * omega,
                 (p["t_load_nm"] - p["ripple_nm"] * xp.sin(theta / p["pole_pairs"] + p["ripple_phase_rad"])) * omega, xp.abs(p_in))


def stored_energy_j(x, p):
    """(magnetic, kinetic) energy of a state. The magnet's own energy is constant and left out."""
    return 0.75 * (p["l_d"] * x[0] ** 2 + p["l_q"] * x[1] ** 2), 0.5 * p["j"] * x[2] ** 2


def rk4_step(x, u, p, dt_s: float, xp=np, hold: str = "ab", substeps: int = SUBSTEPS, rhs=f):
    """One control period with the input held: classic RK4 with ``substeps`` equal steps."""
    h = dt_s / substeps
    for _ in range(substeps):
        k1 = rhs(x, u, p, xp, hold)
        k2 = rhs(tuple(a + 0.5 * h * b for a, b in zip(x, k1)), u, p, xp, hold)
        k3 = rhs(tuple(a + 0.5 * h * b for a, b in zip(x, k2)), u, p, xp, hold)
        k4 = rhs(tuple(a + h * b for a, b in zip(x, k3)), u, p, xp, hold)
        x = tuple(a + h / 6.0 * (b1 + 2.0 * b2 + 2.0 * b3 + b4) for a, b1, b2, b3, b4 in zip(x, k1, k2, k3, k4))
    return x


def steady_voltage_dq(i_d, i_q, omega, p):
    omega_e = p["pole_pairs"] * omega
    return p["r_s"] * i_d - omega_e * p["l_q"] * i_q, p["r_s"] * i_q + omega_e * (p["l_d"] * i_d + p["psi_p"])


def dq_to_ab(d, q, theta, xp=np):
    c, s = xp.cos(theta), xp.sin(theta)
    return c * d - s * q, s * d + c * q


def ab_to_dq(a, b, theta, xp=np):
    c, s = xp.cos(theta), xp.sin(theta)
    return c * a + s * b, c * b - s * a


SQRT3_2 = float(np.sqrt(3.0) / 2.0)


def ab_to_abc(a, b):
    return a, -0.5 * a + SQRT3_2 * b, -0.5 * a - SQRT3_2 * b


def abc_to_ab(a, b, c):
    """Amplitude-invariant Clarke; the common mode (a + b + c) drops out."""
    return (2.0 * a - b - c) / 3.0, (b - c) / (2.0 * SQRT3_2)
