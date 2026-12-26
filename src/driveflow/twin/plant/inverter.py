"""Averaged two-level inverter: SVPWM with zero-sequence injection, circular voltage limit, dead time
and one period of computation delay. Batched; peak per-phase volts. There is no switching ripple."""

from __future__ import annotations

import numpy as np

from driveflow.twin.plant import pmsm

SQRT3 = float(np.sqrt(3.0))
#: below this phase current the dead-time error fades to zero (the current crosses zero inside the
#: dead time); ``assumed``, there is no switching model to derive it from
DEAD_TIME_FADE_A = 2.0


def limit_circular(u_a, u_b, v_dc):
    """Scale the vector into the circle V_dc/√3, the largest one inside the SVPWM hexagon."""
    v_max = v_dc / SQRT3
    k = np.minimum(1.0, v_max / np.maximum(np.hypot(u_a, u_b), 1e-12))
    return u_a * k, u_b * k


def svpwm(u_a, u_b, v_dc):
    """Duties (0..1) of the three legs: min-max zero-sequence injection."""
    a, b, c = pmsm.ab_to_abc(u_a, u_b)
    zero = -0.5 * (np.maximum(np.maximum(a, b), c) + np.minimum(np.minimum(a, b), c))
    return tuple(np.clip(0.5 + (v + zero) / v_dc, 0.0, 1.0) for v in (a, b, c))


def duties_to_ab(duties, v_dc):
    """Voltage vector the legs apply; the common mode does not reach a star-connected motor."""
    return pmsm.abc_to_ab(*(d * v_dc for d in duties))


def dead_time_error_ab(i_a, i_b, v_dc, dead_time_s, period_s):
    """Mean voltage lost to dead time in a PWM period: each leg loses V_dc·t_d/T against its current."""
    k = -v_dc * dead_time_s / period_s
    phases = pmsm.ab_to_abc(i_a, i_b)
    return pmsm.abc_to_ab(*(k * np.clip(i / DEAD_TIME_FADE_A, -1.0, 1.0) for i in phases))
