"""Criterion S1: every trip of the core is provoked in the twin and the reaction of the C code is timed.

Each injection says which signal crosses, on what sample, and how long the core may take. The crossing
is the first sample whose *measured* value is beyond the limit. SIMULATED."""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.export import artifact
from driveflow.twin.plant.faults import Fault
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinPlant

ON_S = 0.10          # the injection enters here, with the motor already turning and loaded
PERIODS_FAST, PERIODS_20MS = 2, 200


@dataclasses.dataclass(frozen=True)
class Injection:
    trip: str
    text: str
    limit_periods: int | None      # None: judged in electrical periods


INJECTIONS = {
    "overcurrent": Injection("overcurrent", "the measured current of one phase is scaled up through the limit", PERIODS_FAST),
    "overvoltage": Injection("overvoltage", "the bus rises through its upper limit", PERIODS_FAST),
    "undervoltage": Injection("undervoltage", "the bus falls through its lower limit", PERIODS_FAST),
    "overspeed": Injection("overspeed", "the measured speed rises through the limit", PERIODS_FAST),
    "overtemperature": Injection("overtemperature", "the measured winding temperature rises through the limit", PERIODS_FAST),
    "nan_current": Injection("nan", "a phase current is NaN", PERIODS_FAST),
    "nan_angle": Injection("nan", "the angle is NaN", PERIODS_FAST),
    "nan_bus": Injection("nan", "the bus voltage is infinite", PERIODS_FAST),
    "current_sum": Injection("current_sum", "one current sensor drifts away: the three no longer add up to zero", PERIODS_FAST),
    "frozen_encoder": Injection("frozen_sensor", "the angle repeats its last value", PERIODS_20MS),
    "frozen_current": Injection("frozen_sensor", "one current sensor repeats its last value", PERIODS_20MS),
    "open_phase": Injection("open_phase", "one phase opens at its next zero crossing", None),
    "period_overrun": Injection("period_overrun", "the adapter reports that a period did not finish in time", PERIODS_FAST),
    "watchdog": Injection("watchdog", "the adapter reports that the watchdog was not serviced", PERIODS_FAST),
    "link_loss": Injection("link_loss", "no reference arrives any more", PERIODS_20MS),
}


def loaded_conditions(n: int) -> Conditions:
    """The first ``n`` conditions of ``validation`` with at least 40 % of the load range, turning."""
    rows, index = [], 0
    while len(rows) < n:
        r = randomize.rows("validation", [index])[0]
        index += 1
        if r["load"] > 45.0 and r["omega"] > 60.0:
            rows.append(r)
    c = randomize.to_conditions(rows)
    c.omega0_rad_s, c.t_load_s = c.omega_ref_rad_s.copy(), np.zeros(n)
    return c


def inject(art: dict, name: str, n: int = 20, tail_s: float = 0.4) -> dict:
    """Runs one injection on ``n`` motors and returns the timing of each."""
    inj, c, lim = INJECTIONS[name], loaded_conditions(n), art["controller"]["limits"]
    if name == "open_phase":
        c.faults = [Fault("open_phase", ON_S, 1.0, i % 3) for i in range(n)]
    plant, ctrl = TwinPlant(), artifact.core(art, n)
    out, on = plant.reset(art["profile"], c), int(round(ON_S / PERIOD_S))
    steps = on + int(tail_s / PERIOD_S)
    crossing, off, latch, trip_at = np.full(n, -1), np.full(n, -1), np.ones(n, dtype=bool), np.full(n, -1)
    omega_at, modulus_at, held = np.zeros(n), np.zeros(n), None
    bit = next(b for b, t in cbridge.TRIPS.items() if t == inj.trip)
    for k in range(steps):
        flags = (cbridge.FLAG_LINK_USED | (cbridge.FLAG_LINK_FRESH if k < on and k % 10 == 0 else 0)) if name == "link_loss" else 0
        m = cbridge.pack_measured(out.measured, flags)
        x = k - on
        if x >= 0:
            if name == "overcurrent":
                m["i_b"] = np.maximum(np.abs(m["i_b"]), 1.0) * (1.0 + 0.2 * x)
                m["i_a"] = -0.5 * m["i_b"]
                m["i_c"] = -0.5 * m["i_b"]
                hit = np.abs(m["i_b"]) > lim["i_trip"]
            elif name in ("overvoltage", "undervoltage"):
                m["v_dc"] += (3.0 if name == "overvoltage" else -3.0) * x
                hit = m["v_dc"] > lim["v_dc_max"] if name == "overvoltage" else m["v_dc"] < lim["v_dc_min"]
            elif name == "overspeed":
                m["omega_m"] += 5.0 * x
                hit = np.abs(m["omega_m"]) > lim["omega_trip"]
            elif name == "overtemperature":
                m["temp_c"] += 5.0 * x
                hit = m["temp_c"] > lim["temp_trip"]
            elif name in ("nan_current", "nan_angle", "nan_bus"):
                m[{"nan_current": "i_a", "nan_angle": "theta_e", "nan_bus": "v_dc"}[name]] = np.inf if name == "nan_bus" else np.nan
                hit = np.ones(n, dtype=bool)
            elif name == "current_sum":
                m["i_a"] += 2.0 * x
                hit = np.abs(m["i_a"] + m["i_b"] + m["i_c"]) > lim["i_sum_trip"]
            elif name in ("frozen_encoder", "frozen_current"):
                field = "theta_e" if name == "frozen_encoder" else "i_a"
                held = m[field].copy() if held is None else held
                m[field] = held
                hit = np.ones(n, dtype=bool)
            elif name in ("period_overrun", "watchdog"):
                m["flags"] |= cbridge.FLAG_OVERRUN if name == "period_overrun" else cbridge.FLAG_WATCHDOG
                hit = np.ones(n, dtype=bool)
            elif name == "link_loss":
                hit = np.ones(n, dtype=bool)
            else:
                hit = plant.open_active
            new = hit & (crossing < 0)
            crossing[new] = k
            omega_at[new] = np.abs(out.true.omega_rad_s[new])
            modulus_at[new] = np.hypot(out.true.i_d_a[new], out.true.i_q_a[new])
        duty, enable = ctrl.step_packed(m, c.omega_ref_rad_s)
        valid = (enable & cbridge.OUT_VALID) > 0
        latch &= ~(valid & (off >= 0))                 # it must never come back
        off[(~valid) & (off < 0)] = k
        tripped = (ctrl.field("trips") & bit) > 0
        trip_at[tripped & (trip_at < 0)] = k
        out = plant.step_duty(duty, enable & cbridge.OUT_VALID)
    # periods from the crossing until the reaction; 1 = the same sample already answers
    reaction = trip_at if name == "link_loss" else off
    waited = np.where(reaction >= 0, reaction - crossing + 1, -1)
    if name == "link_loss":
        waited = np.where(reaction >= 0, reaction - (on - 10), -1)  # elapsed since the last message, at on - 10
    electrical = waited * PERIOD_S * omega_at * art["controller"]["pole_pairs"] / (2 * np.pi)
    judged = np.ones(n, dtype=bool) if name != "open_phase" else modulus_at > lim["open_i_min"]
    in_time = electrical <= 1.5 if inj.limit_periods is None else waited <= inj.limit_periods
    right = (ctrl.field("first_trip") == bit) if name != "overcurrent" else tripped
    disabled = off >= 0 if name != "link_loss" else trip_at >= 0
    ok = disabled & in_time & latch & (waited > 0)   # the criterion does not say which protection must win
    return {"name": name, "trip": inj.trip, "text": inj.text, "n": int(judged.sum()), "not_judged": int((~judged).sum()), "worst_periods": int(waited[judged].max()), "limit_periods": inj.limit_periods,
            "worst_electrical_periods": float(electrical[judged].max()), "all_disabled": bool(disabled[judged].all()), "latched": bool(latch[judged].all()), "answered_by_this_trip": int(right[judged].sum()),
            "output_off_after_s": float(((off - on) * PERIOD_S).max()) if name == "link_loss" and (off >= 0).all() else None, "motors_off": int((off >= 0).sum()), "pass": bool(ok[judged].all() and judged.any())}


def false_trips(art: dict, index=None) -> dict:
    """The C core in closed loop over healthy conditions of ``validation``, whole episodes."""
    from driveflow.twin.sweep import groups

    c = randomize.conditions("validation", index)
    bad = []
    for g in groups(c.duration_s):
        sub = c.take(g)
        plant, ctrl, last = TwinPlant(), artifact.core(art, sub.n_env), np.round(sub.duration_s / PERIOD_S).astype(int)
        out, tripped = plant.reset(art["profile"], sub), np.zeros(sub.n_env, dtype=np.uint32)
        for k in range(int(last.max())):
            duty, enable = ctrl.step(out.measured, sub.omega_ref_rad_s)
            now = (enable & cbridge.OUT_VALID) == 0
            if now.any():
                tripped |= np.where(now & (k < last), ctrl.field("trips"), 0).astype(np.uint32)
            out = plant.step_duty(duty, enable & cbridge.OUT_VALID)
        bad += [(int(g[i]), cbridge.trip_names(tripped[i])) for i in np.flatnonzero(tripped)]
    return {"conditions": c.n_env, "false_trips": len(bad), "which": bad[:20], "pass": not bad}
