"""Protection limits of the core, derived from the profile, and the safe state after a trip.

The margins are engineering choices of this round (``docs/audit/motor_twin/decision_log.md`` L08), wide
enough for the sensor errors of the pre-registered randomization."""

from __future__ import annotations

import math

#: share of the nominal bring-up limits (round document, section 3.5)
BRINGUP_FRACTION = 0.10
BRINGUP_SECONDS = 10.0


def safe_state(si: dict) -> dict:
    """Coast or active short circuit. Opening the inverter is only safe while the line-to-line back-EMF
    at the highest speed stays under V_dc; otherwise the diodes rectify it into the bus."""
    emf = math.sqrt(3.0) * si["psi_p"] * si["pole_pairs"] * si["omega_max"]
    coast = emf < si["v_dc"]
    # active short circuit: i_d tends to -psi/L_d at high speed; the transient can reach about twice that
    i_sc = si["psi_p"] / si["l_d"]
    return {"state": "coast" if coast else "active_short_circuit", "emf_line_to_line_v": emf, "v_dc_v": si["v_dc"],
            "short_circuit_current_a": i_sc, "short_circuit_transient_a": 2.0 * i_sc, "i_abs_a": si["i_abs"],
            "ok": bool(coast or 2.0 * i_sc <= si["i_abs"])}


def protection_limits(si: dict, foc, current_full_scale_a: float = 500.0) -> dict:
    """Fields of ``spade_limits_t``, in the same order."""
    period = foc.period_s
    return {
        "i_trip": 1.3 * si["i_max"], "v_dc_max": 1.2 * si["v_dc"], "v_dc_min": 0.8 * si["v_dc"], "omega_trip": si["omega_max"],
        "temp_trip": si["temp_limit"], "i_sum_trip": 0.10 * current_full_scale_a, "omega_ref_max": si["omega_nominal"],
        "frozen_omega_min": 5.0, "open_i_min": si["i_max"] / 6.0, "open_ratio": 0.2, "omega_stop": 2.0,
        "ramp_step": 0.25 * foc.accel_max * period, "frozen_periods": round(0.010 / period), "link_periods": round(0.020 / period),
        "safe_state_asc": 0 if safe_state(si)["state"] == "coast" else 1, "bringup_periods": round(BRINGUP_SECONDS / period),
        "bringup_omega_max": BRINGUP_FRACTION * si["omega_nominal"], "bringup_t_max": bringup_torque(foc), "bringup_v_frac": BRINGUP_FRACTION,
    }


def bringup_torque(foc) -> float:
    """MTPA torque at 10 % of the nominal current."""
    from driveflow.twin.control.mtpa import mtpa_id_iq
    from driveflow.twin.plant.pmsm import torque_nm

    p = {"l_d": foc.l_d, "l_q": foc.l_q, "psi_p": foc.psi_p, "pole_pairs": foc.pole_pairs}
    return float(torque_nm(*mtpa_id_iq(BRINGUP_FRACTION * foc.i_max, p), p))
