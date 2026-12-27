"""Criteria B1 and B2: a lost link, and braking on a bus that absorbs nothing (criteria.md, section 5.2).

Every motor starts at its requested speed; the event is at 0.1 s. The C core runs in closed loop. The bus
capacitance is ``assumed``: no supply is defined. SIMULATED."""

from __future__ import annotations

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinOptions, TwinPlant

EVENT_S, OBSERVE_S, MESSAGE_PERIODS = 0.1, 1.5, 10
CAPACITANCES_F = (1e-3, 5e-3, 20e-3)
MARGIN_S = 0.020
LOADS = ("load of the condition", "no load")
OVERVOLTAGE = next(b for b, t in cbridge.TRIPS.items() if t == "overvoltage")


def running(partition: str = "validation", index=None, load: bool = True, inertia: float = 1.0) -> Conditions:
    """The conditions of a partition, already at their speed."""
    c = randomize.conditions(partition, index)
    c.omega0_rad_s, c.t_load_s = c.omega_ref_rad_s.copy(), np.zeros(c.n_env)
    c.plant["j"] = c.plant["j"] * inertia
    if not load:
        c.load_nm = np.zeros(c.n_env)
    return c


def episode(profile, values: dict, c: Conditions, options: TwinOptions, observe_s: float, link: bool, coast: bool = False, plant_class=TwinPlant) -> dict:
    """``link``: the messages stop at 0.1 s. Otherwise the reference goes to zero there. ``coast``: the
    output is cut at once, as a comparison. Ends early when every output is off. ``plant_class`` may be
    a :class:`TwinPlant` with another load."""
    n, on = c.n_env, int(round(EVENT_S / PERIOD_S))
    plant, core = plant_class(options), cbridge.CoreBatch(values, n)
    out = plant.reset(profile, c)
    off, stop, energy, back = np.full(n, -1), np.full(n, -1), np.zeros(n), np.zeros(n)
    peak_v, peak_i, omega_off, reverse = np.zeros(n), np.zeros(n), np.full(n, np.nan), np.zeros(n)
    way = np.sign(c.omega_ref_rad_s)
    last_message = on - MESSAGE_PERIODS
    for k in range(on + int(round(observe_s / PERIOD_S))):
        flags = (cbridge.FLAG_LINK_USED | (cbridge.FLAG_LINK_FRESH if k <= last_message and k % MESSAGE_PERIODS == 0 else 0)) if link else 0
        duty, enable = core.step(out.measured, c.omega_ref_rad_s if link or k < on else 0.0, flags)
        valid = (enable & cbridge.OUT_VALID) > 0
        if coast and k >= last_message + round(MARGIN_S / PERIOD_S):
            valid = np.zeros(n, dtype=bool)
        now = ~valid & (off < 0)
        off[now], omega_off[now] = k, np.abs(out.true.omega_rad_s[now])
        before = out.true
        out = plant.step_duty(duty, valid)
        t = out.true
        if k >= last_message:
            # electrical power into the motor; the energy it returned is the largest net amount
            energy += 1.5 * PERIOD_S * (t.u_ab_v * 0.5 * (_ab(before) + _ab(t))).sum(1)
            back = np.maximum(back, -energy)
            reverse = np.maximum(reverse, -way * t.omega_rad_s)
            peak_v, peak_i = np.maximum(peak_v, t.v_dc_v), np.maximum(peak_i, np.hypot(t.i_d_a, t.i_q_a))
        stop[(np.abs(t.omega_rad_s) < values["limits"]["omega_stop"]) & (stop < 0) & (k >= last_message)] = k
        if link and not coast and (off >= 0).all():
            break
    trips = core.field("trips")
    seconds = lambda v: np.where(v >= 0, (v - last_message) * PERIOD_S, np.nan)
    return {"off_s": seconds(off), "stop_s": seconds(stop), "returned_j": back, "peak_v": peak_v, "peak_a": peak_i, "omega_at_cut": omega_off, "reverse_rad_s": reverse, "trips": trips}


def _ab(t):
    c, s = np.cos(t.theta_e_rad), np.sin(t.theta_e_rad)
    return np.stack([c * t.i_d_a - s * t.i_q_a, s * t.i_d_a + c * t.i_q_a], -1)


def maximum_ramp_s(values: dict) -> float:
    return values["limits"]["ramp_periods"] * PERIOD_S


def link_loss(profile, values: dict, inertia: float, load: bool, index=None) -> dict:
    """B1, one of its four cells."""
    limit = maximum_ramp_s(values) + MARGIN_S
    r = episode(profile, values, running("validation", index, load, inertia), TwinOptions(), limit + 0.05, True)
    late = ~(r["off_s"] <= limit + 1e-9)
    by_time = r["off_s"] >= limit - 1.5 * PERIOD_S          # the others were cut because the motor had stopped
    return {"inertia": inertia, "load": LOADS[not load], "runs": len(late), "limit_s": limit, "worst_s": float(np.nan_to_num(r["off_s"], nan=np.inf).max()), "late": int(late.sum()), "cut_by_time": int(by_time.sum()),
            "speed_at_cut_max_rad_s": float(np.nanmax(r["omega_at_cut"])), "returned_j_max": float(r["returned_j"].max()), "other_trips": _others(r["trips"], "link_loss")}


def _others(trips, expected: str) -> dict:
    names = [t for m in trips for t in cbridge.trip_names(m) if t != expected]
    return {k: names.count(k) for k in sorted(set(names))}


def brake(profile, values: dict, capacitance_f: float, load: bool, index=None, partition: str = "validation", observe_s: float = OBSERVE_S) -> dict:
    """B2, one of its six cells."""
    r = episode(profile, values, running(partition, index, load), TwinOptions(bus="one_quadrant", bus_capacitance_f=capacitance_f), observe_s, False)
    over, still = (r["trips"] & OVERVOLTAGE) > 0, np.isfinite(r["stop_s"])
    return {"capacitance_f": capacitance_f, "load": LOADS[not load], "runs": len(over), "overvoltage_trips": int(over.sum()), "peak_v_max": float(r["peak_v"].max()), "stopped": int(still.sum()),
            "stop_s_median": float(np.median(r["stop_s"][still])) if still.any() else None, "stop_s_max": float(r["stop_s"][still].max()) if still.any() else None, "peak_a": float(r["peak_a"].max()), "other_trips": _others(r["trips"], "overvoltage")}


def _cell(job):
    kind, profile, values, *rest = job
    return (link_loss if kind == "B1" else brake)(profile, values, *rest)


def measure(profile, values: dict, index=None, workers: int = 2) -> dict:
    """The four cells of B1 and the six of B2."""
    import concurrent.futures as cf

    jobs = [("B1", profile, values, j, load, index) for j in (10.0, 1.0) for load in (True, False)] + [("B2", profile, values, c, load, index) for c in CAPACITANCES_F for load in (True, False)]
    with cf.ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(_cell, jobs))
    b1, b2 = rows[:4], rows[4:]
    return {"B1": {"cells": b1, "limit_s": b1[0]["limit_s"], "worst_s": max(r["worst_s"] for r in b1), "runs": sum(r["runs"] for r in b1), "late": sum(r["late"] for r in b1)},
            "B2": {f"{1e3 * c:g} mF": {"cells": [r for r in b2 if r["capacitance_f"] == c], "runs": sum(r["runs"] for r in b2 if r["capacitance_f"] == c), "overvoltage_trips": sum(r["overvoltage_trips"] for r in b2 if r["capacitance_f"] == c)} for c in CAPACITANCES_F},
            "bus": "B1 stiff; B2 one_quadrant, capacitance assumed"}
