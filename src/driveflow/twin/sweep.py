"""Batched closed-loop episodes and the metrics of gate 1 (criteria E1–E5).

Conditions are grouped by duration, so short episodes do not wait for long ones, and each motor repeats
the same run in any grouping (its noise depends only on its seed)."""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.twin.control.foc import FocController, FocParams
from driveflow.twin.plant import thermal
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinPlant

GROUP = 250


@dataclasses.dataclass
class Gate1Limits:
    i_max_a: float
    omega_nominal: float
    temp_limit_c: float
    peak_factor: float = 1.15
    speed_frac: float = 0.02
    speed_abs: float = 2.0
    ripple_frac: float = 0.05

    @classmethod
    def from_profile(cls, si: dict) -> "Gate1Limits":
        return cls(si["i_max"], si["omega_nominal"], si["temp_limit"])


def groups(duration_s: np.ndarray, size: int = GROUP):
    order = np.argsort(duration_s, kind="stable")
    return [order[k: k + size] for k in range(0, len(order), size)]


def run_group(profile, cond: Conditions, make_controller, window_s: float = 0.05, record_refs: bool = False, i_ref=None, progress=None, sensor=None) -> dict:
    """One group in closed speed loop, or in current control when ``i_ref`` ((steps, n), (steps, n)) is
    given. Per-motor metrics over its own episode; samples after its end are ignored. ``sensor`` is a
    :class:`SensorConfig`; default: that of the twin."""
    n = cond.n_env
    last = np.round(cond.duration_s / PERIOD_S).astype(int)
    steps, win = int(last.max()), int(round(window_s / PERIOD_S))
    plant = TwinPlant(sensor=sensor)
    ctrl = make_controller(n)
    out = plant.reset(profile, cond)
    peak, bad = np.zeros(n), np.zeros(n, dtype=bool)
    s_err, s_iq, s_iq2, s_i2 = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    track, sat, s_dip = np.zeros(n), np.zeros(n), np.zeros(n)
    first_load = np.minimum(np.round(cond.column("t_load_s") / PERIOD_S).astype(int), last - 1)
    refs = np.zeros((2, steps, n), dtype=np.float32) if record_refs else None
    with np.errstate(over="ignore", invalid="ignore"):
        for k in range(steps):
            u = ctrl.step(out.measured, cond.omega_ref_rad_s) if i_ref is None else ctrl.step(out.measured, None, i_ref=(i_ref[0][k].astype(float), i_ref[1][k].astype(float)))
            rd, rq = ctrl.i_d_ref, ctrl.i_q_ref
            if record_refs:
                refs[0, k], refs[1, k] = rd, rq
            live = k < last
            track += live * ((rd - out.true.i_d_a) ** 2 + (rq - out.true.i_q_a) ** 2)
            sat += live * (np.hypot(ctrl.log["u_d_v"], ctrl.log["u_q_v"]) >= 0.999 * ctrl.log["v_max_v"])
            out = plant.step(u)
            t = out.true
            i2 = t.i_d_a**2 + t.i_q_a**2
            bad |= live & ~(np.isfinite(i2) & np.isfinite(t.omega_rad_s))
            peak = np.where(live, np.fmax(peak, i2), peak)
            s_dip += (live & (k >= first_load)) * (cond.omega_ref_rad_s - t.omega_rad_s) ** 2
            steady = live & (k + 1 > last - win)
            if steady.any():
                s_err += steady * np.abs(cond.omega_ref_rad_s - t.omega_rad_s)
                s_iq += steady * t.i_q_a
                s_iq2 += steady * t.i_q_a**2
                s_i2 += steady * i2
            if progress is not None and k % 500 == 0:
                progress(k / steps)
    res = {"peak_a": np.sqrt(peak), "bad": bad | ~np.isfinite(peak), "speed_error_rad_s": s_err / win, "ripple_a": np.sqrt(np.maximum(s_iq2 / win - (s_iq / win) ** 2, 0.0)),
           "i_steady_a": np.sqrt(s_i2 / win), "tracking_rms_a": np.sqrt(track / last), "saturated_frac": sat / last,
           "speed_rms_after_load_rad_s": np.sqrt(s_dip / (last - first_load))}
    si = profile.si()
    res["winding_c"] = thermal.winding_after(si, np.broadcast_to(cond.plant.get("r_s", si["r_s"]), (n,)), res["i_steady_a"], profile.cycle.get("duration_s", 60.0))
    if record_refs:
        res["refs"] = refs
    return res


def run(profile, cond: Conditions, params: FocParams, residual=None, size: int = GROUP, **kw) -> dict:
    """Every condition, in the original order."""
    parts, order = [], []
    for idx in groups(cond.duration_s, size):
        parts.append(run_group(profile, cond.take(idx), lambda n: FocController(params, n, residual), **kw))
        order.append(idx)
    order = np.concatenate(order)
    out = {}
    for key in parts[0]:
        v = np.concatenate([p[key] for p in parts])
        out[key] = np.empty_like(v)
        out[key][order] = v
    return out


def evaluate(res: dict, cond: Conditions, lim: Gate1Limits) -> dict:
    """Criteria E1–E5: value, limit, pass, and how many conditions are beyond each limit."""
    n = cond.n_env
    speed_limit = np.maximum(lim.speed_frac * np.abs(cond.omega_ref_rad_s), lim.speed_abs)
    e3, e4 = res["speed_error_rad_s"] <= speed_limit, res["ripple_a"] <= lim.ripple_frac * lim.i_max_a
    e2, e5 = res["peak_a"] <= lim.peak_factor * lim.i_max_a, res["winding_c"] <= lim.temp_limit_c
    return {
        "E1": {"value": int(res["bad"].sum()), "limit": 0, "beyond": int(res["bad"].sum()), "pass": not res["bad"].any()},
        "E2": {"value": float(res["peak_a"].max()), "limit": lim.peak_factor * lim.i_max_a, "beyond": int((~e2).sum()), "pass": bool(e2.all())},
        "E3": {"value": float(e3.mean()), "limit": 0.99, "beyond": int((~e3).sum()), "worst_ratio_to_limit": float((res["speed_error_rad_s"] / speed_limit).max()), "pass": bool(e3.mean() >= 0.99)},
        "E4": {"value": float(e4.mean()), "limit": 0.99, "beyond": int((~e4).sum()), "worst_a": float(res["ripple_a"].max()), "pass": bool(e4.mean() >= 0.99)},
        "E5": {"value": float(res["winding_c"].max()), "limit": lim.temp_limit_c, "beyond": int((~e5).sum()), "label": "uncalibrated", "pass": bool(e5.all())},
        "conditions": n,
    }
