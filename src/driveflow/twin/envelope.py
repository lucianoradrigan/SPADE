"""Feasible torque–speed envelope: the constant-torque (MTPA) region under a current and a voltage limit.

There is no field weakening in this round, so the envelope is the torque of the MTPA point of largest
current that still fits in the voltage circle at each speed."""

from __future__ import annotations

import numpy as np

from driveflow.twin.control.mtpa import mtpa_id_iq
from driveflow.twin.plant import pmsm


def mtpa_envelope(p: dict, omega_rad_s, i_max, v_max, iterations: int = 60):
    """(torque, i_s) at each speed; every argument broadcasts, so one motor per element is fine.
    Motoring sign. The voltage modulus of the MTPA locus grows with i_s, so bisection finds the limit;
    a speed whose back-EMF alone exceeds the voltage gives 0."""
    shape = np.broadcast_shapes(np.shape(omega_rad_s), np.shape(i_max), np.shape(v_max), np.shape(p["l_d"]))
    w, v = (np.broadcast_to(np.asarray(a, dtype=float), shape) for a in (np.abs(omega_rad_s), v_max))

    def fits(i_s):
        u = pmsm.steady_voltage_dq(*mtpa_id_iq(i_s, p), w, p)
        return np.hypot(*u) <= v

    lo, hi = np.zeros(shape), np.broadcast_to(np.asarray(i_max, dtype=float), shape).copy()
    full = fits(hi)
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        ok = fits(mid)
        lo, hi = np.where(ok, mid, lo), np.where(ok, hi, mid)
    i_s = np.where(full, np.broadcast_to(np.asarray(i_max, dtype=float), shape), np.where(fits(np.zeros(shape)), lo, 0.0))
    return pmsm.torque_nm(*mtpa_id_iq(i_s, p), p), i_s
