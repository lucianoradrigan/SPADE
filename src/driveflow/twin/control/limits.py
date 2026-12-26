"""Protection limits of the core, derived from the profile, and the safe state after a trip.

The margins are engineering choices of this round (``docs/audit/motor_twin/decision_log.md`` L08), wide
enough for the sensor errors of the pre-registered randomization."""

from __future__ import annotations

import math

import numpy as np

#: share of the nominal bring-up limits (round document, section 3.5)
BRINGUP_FRACTION = 0.10
BRINGUP_SECONDS = 10.0
#: the braking torque falls linearly to zero between these multiples of the nominal V_dc (criteria.md, 5.2);
#: the overvoltage trip is at 1.2
BRAKE_BAND = (1.13, 1.18)
#: slope of the ramp after a lost link, as a share of the internal slope of the speed reference
LINK_RAMP_SHARE = 0.25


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


def link_ramp_periods(omega_ref_max: float, ramp_step: float) -> int:
    """Maximum time of the ramp after a lost link, in control periods: twice what the ramp needs from the
    highest reference. Then the output is cut, whatever the speed."""
    return math.floor(2.0 * omega_ref_max / ramp_step + 1e-6)


def protection_limits(si: dict, foc, current_full_scale_a: float = 500.0) -> dict:
    """Fields of ``spade_limits_t``, in the same order."""
    period, ramp_step = foc.period_s, LINK_RAMP_SHARE * foc.accel_max * foc.period_s
    return {
        "i_trip": 1.3 * si["i_max"], "v_dc_max": 1.2 * si["v_dc"], "v_dc_min": 0.8 * si["v_dc"], "omega_trip": si["omega_max"],
        "temp_trip": si["temp_limit"], "i_sum_trip": 0.10 * current_full_scale_a, "omega_ref_max": si["omega_nominal"],
        "frozen_omega_min": 5.0, "open_i_min": si["i_max"] / 6.0, "open_ratio": 0.2, "omega_stop": 2.0,
        "ramp_step": ramp_step, "v_brake_lo": foc.v_brake_lo, "v_brake_hi": foc.v_brake_hi, "frozen_periods": round(0.010 / period), "link_periods": round(0.020 / period), "ramp_periods": link_ramp_periods(si["omega_nominal"], ramp_step),
        "safe_state_asc": 0 if safe_state(si)["state"] == "coast" else 1, "bringup_periods": round(BRINGUP_SECONDS / period),
        "bringup_omega_max": BRINGUP_FRACTION * si["omega_nominal"], "bringup_t_max": bringup_torque(foc), "bringup_v_frac": BRINGUP_FRACTION,
    }


class LinkRamp:
    """Float64 reference of ``check_link`` in ``csrc/spade_safety.c``: without a new reference for
    ``link_periods`` the reference falls to zero with a fixed slope, and the output is cut when the motor
    stops or when ``ramp_periods`` have passed."""

    def __init__(self, limits: dict, n: int = 1):
        self.lim, self.age, self.count = limits, np.zeros(n, dtype=int), np.zeros(n, dtype=int)
        self.ref, self.lost, self.cut = np.zeros(n), np.zeros(n, dtype=bool), np.zeros(n, dtype=bool)

    def step(self, fresh, omega, omega_ref):
        """The reference the speed loop must follow in this period."""
        lim = self.lim
        self.age = np.where(fresh, 0, self.age + 1)
        new = ~self.lost & (self.age >= lim["link_periods"])
        self.ref = np.where(new, omega, np.where(self.lost, self.ref, omega_ref))
        self.lost = self.lost | new
        self.ref = np.where(self.lost, np.sign(self.ref) * np.maximum(np.abs(self.ref) - lim["ramp_step"], 0.0), self.ref)
        self.count = self.count + self.lost
        self.cut = self.cut | (self.lost & (((self.ref == 0) & (np.abs(omega) < lim["omega_stop"])) | (self.count > lim["ramp_periods"])))
        return self.ref


def bringup_torque(foc) -> float:
    """MTPA torque at 10 % of the nominal current."""
    from driveflow.twin.control.mtpa import mtpa_id_iq
    from driveflow.twin.plant.pmsm import torque_nm

    p = {"l_d": foc.l_d, "l_q": foc.l_q, "psi_p": foc.psi_p, "pole_pairs": foc.pole_pairs}
    return float(torque_nm(*mtpa_id_iq(BRINGUP_FRACTION * foc.i_max, p), p))
