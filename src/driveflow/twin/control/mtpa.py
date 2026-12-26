"""MTPA (maximum torque per ampere) of the twin's motor: closed form and the torque table of the core."""

from __future__ import annotations

import numpy as np

from driveflow.twin.plant import pmsm

TABLE_POINTS = 65


def mtpa_id_iq(i_s, p):
    """(i_d, i_q) of largest torque with current amplitude ``i_s`` (peak). Works on arrays; a motor
    without saliency gives i_d = 0. Same locus as ``pmsm_foc.mtpa_id_iq`` (tested)."""
    i_s = np.asarray(i_s, dtype=float)
    dl = np.asarray(p["l_q"], dtype=float) - p["l_d"]
    psi = p["psi_p"]
    # root of 2·dl·i_d² − psi·i_d − dl·i_s² = 0 written without a division by dl
    i_d = -2.0 * dl * i_s**2 / (psi + np.sqrt(psi**2 + 8.0 * dl**2 * i_s**2))
    return i_d, np.sqrt(np.maximum(i_s**2 - i_d**2, 0.0))


def torque_table(p, i_max: float, points: int = TABLE_POINTS):
    """(T_max, i_d[...], i_q[...]) on a uniform grid of |torque| from 0 to the MTPA torque at ``i_max``.
    The core interpolates it: no iteration inside the ISR."""
    i_s = np.linspace(0.0, i_max, 20001)
    i_d, i_q = mtpa_id_iq(i_s, p)
    torque = pmsm.torque_nm(i_d, i_q, p)
    grid = np.linspace(0.0, torque[-1], points)
    amp = np.interp(grid, torque, i_s)
    i_d, i_q = mtpa_id_iq(amp, p)
    return float(torque[-1]), i_d, i_q
