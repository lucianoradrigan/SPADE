"""The same torque steps for every controller, with the same motor, inverter, limits, delay and cost.

A condition is a speed and a motor. ``nominal`` is the motor the MPC's model describes; the other two are the motor that a
model or a training set did not foresee, and nobody is retrained or retuned for them.
"""

from __future__ import annotations

import time

import numpy as np

from driveflow.control.ac_drive.env import DriveEnvBatch
from driveflow.control.ac_drive.objective import StageCost
from driveflow.control.ac_drive.plant import load_drive

#: torque reference (N·m) of each segment of 10 ms
PROFILE = (0.0, 80.0, -50.0, 130.0)
SEGMENT_S = 0.01
SPEEDS_RPM = (500.0, 1000.0, 2000.0)
#: factors on the simulated motor; the inductance of a saturated q axis falls, a hot winding has more resistance
MOTORS = {"nominal": {}, "saturated q axis (L_q × 0.6)": {"l_q": 0.6}, "hot winding (R_s × 1.4)": {"r_s": 1.4}}
GRID = tuple({"motor": m, "speed_rpm": s} for m in MOTORS for s in SPEEDS_RPM)
#: a step has settled when the torque stays within this share of the rated torque; None when it does not before the next step
SETTLE_BAND = 0.10


def episode(kind: str, act, condition: dict, cost: StageCost, theta0: float = 0.3) -> dict:
    """``act(env)`` returns the command of the only drive of ``env``."""
    d = load_drive(kind)
    seg = int(round(SEGMENT_S / d.t_s))
    n = seg * len(PROFILE)
    env = DriveEnvBatch(1, kind, cost, seed=0, steps=n + 1, change_every=np.inf, drive=d, plant=d.scaled(**MOTORS[condition["motor"]]))
    env.sim.reset(d.omega_e(condition["speed_rpm"]), np.zeros((1, 2)), theta0)
    x = {k: np.zeros(n) for k in ("i_d", "i_q", "i_d_ref", "i_q_ref", "torque", "torque_ref", "u_d", "u_q", "cost", "state")}
    changes, spent, trip = 0.0, [], None
    for k in range(n):
        env.set_reference(PROFILE[k // seg])
        i_ref, t_ref = env.i_ref[0].copy(), float(env.t_ref[0])
        t = time.perf_counter()
        a = act(env)
        spent.append(time.perf_counter() - t)
        before = env.sim.pending.copy()
        changes += float(env.sim.step(np.asarray(a)[None])[0])
        now = env.sim.pending
        effort = np.abs(now - before).sum(axis=1) / 3 if kind == "finite" else ((now - before) ** 2).sum(axis=1) / d.v_max**2
        i = env.sim.i[0]
        x["i_d"][k], x["i_q"][k], x["torque"][k] = i[0], i[1], env.sim.torque()[0]
        x["i_d_ref"][k], x["i_q_ref"][k], x["torque_ref"][k] = i_ref[0], i_ref[1], t_ref
        x["u_d"][k], x["u_q"][k] = env.sim.u_dq[0]
        x["cost"][k] = float(cost(d, env.sim.i, i_ref[None], np.array([t_ref]), effort)[0])
        x["state"][k] = float(now[0] @ [4, 2, 1]) if kind == "finite" else np.nan
        if not np.hypot(*i) <= d.trip_factor * d.i_max:
            trip, n = "overcurrent trip", k + 1
            break
    x = {k: v[:n] for k, v in x.items()}
    e_i = np.hypot(x["i_d"] - x["i_d_ref"], x["i_q"] - x["i_q_ref"])
    e_t = x["torque"] - x["torque_ref"]
    last = np.concatenate([np.arange(s * seg + seg // 2, (s + 1) * seg) for s in range(len(PROFILE)) if (s + 1) * seg <= n] or [np.arange(0)]).astype(int)
    settle = []
    for s in range(1, len(PROFILE)):
        if (s + 1) * seg <= n:
            out = np.flatnonzero(np.abs(e_t[s * seg : (s + 1) * seg]) > SETTLE_BAND * d.rated_torque)
            settle.append(0.0 if not len(out) else float((out[-1] + 1) * d.t_s * 1e3) if out[-1] + 1 < seg else None)
    rms = lambda v: float(np.sqrt(np.mean(v**2))) if len(v) else None                             # noqa: E731
    return {"condition": condition, "t_s": d.t_s, "outcome": trip or "completed", "mean_cost": float(x["cost"].mean()),
            "current_error_steady_a": rms(e_i[last]), "torque_error_steady_nm": rms(e_t[last]), "torque_offset_steady_nm": float(np.mean(e_t[last])) if len(last) else None,
            "settling_ms": settle, "copper_loss_w": float(np.mean(1.5 * env.sim.d.r_s * (x["i_d"] ** 2 + x["i_q"] ** 2))), "peak_current_a": float(np.hypot(x["i_d"], x["i_q"]).max()),
            "switching_khz": changes / (6 * n * d.t_s) / 1e3, "decision_us": float(np.median(spent) * 1e6), "signals": x}


def controller(c):
    """An MPC, the FOC or any object with ``act(measurement)`` as the ``act`` of ``episode``."""
    c.reset()
    return lambda env: c.act(env.measurement())


def policy(p):
    return lambda env: p.act(env.observe()[0])


def run(controllers: dict, cost: StageCost, grid=GRID) -> dict:
    """``controllers``: {name: (kind, make)}, where ``make()`` returns a fresh ``act``."""
    return {name: [episode(kind, make(), dict(c), cost) for c in grid] for name, (kind, make) in controllers.items()}


def summary(results: dict) -> dict:
    """Median over the conditions of each motor, and the trips."""
    out = {}
    for name, rows in results.items():
        out[name] = {}
        for motor in MOTORS:
            r = [x for x in rows if x["condition"]["motor"] == motor]
            ok = [x for x in r if x["outcome"] == "completed"]
            med = lambda k: float(np.median([x[k] for x in ok])) if ok else None                  # noqa: E731,B023
            out[name][motor] = {k: med(k) for k in ("mean_cost", "torque_error_steady_nm", "current_error_steady_a", "switching_khz", "copper_loss_w", "decision_us")}
            steps = [s for x in r for s in x["settling_ms"]]
            done = [s for s in steps if s is not None]
            out[name][motor] |= {"settling_ms": float(np.median(done)) if done else None, "steps_settled": len(done), "steps": len(r) * (len(PROFILE) - 1), "trips": len(r) - len(ok), "conditions": len(r)}
    return out
