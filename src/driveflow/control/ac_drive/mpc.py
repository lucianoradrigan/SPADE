"""MPC and FOC for the AC drive. None of them is trained; all of them know the motor's nominal parameters.

Every controller has ``reset()`` and ``act(m)``, where ``m`` is the measurement of ``env.measurement()``: currents, angle,
speed, references and the command that is still pending. The MPCs first predict the state at which their command will
start to act (the delay compensation of arXiv:1911.12065) and then minimize the sum of the stage cost over N periods.
"""

from __future__ import annotations

import numpy as np

from driveflow.control.ac_drive.objective import StageCost
from driveflow.control.ac_drive.plant import CLARKE, STATES, Drive, interlock_average, rotate, step_matrices
from driveflow.twin.plant import inverter
from driveflow.twin.plant.pmsm import ab_to_abc

FCS_HORIZONS = (1, 3)
CCS_HORIZONS = (1, 10)


def _abc(i_dq, theta):
    i = rotate(i_dq, theta)
    return np.stack(ab_to_abc(i[..., 0], i[..., 1]), axis=-1)


class _Model:
    """The nominal drive at the measured speed."""

    def __init__(self, drive: Drive):
        self.d, self.w = drive, None

    def at(self, omega_e: float):
        if self.w != omega_e:
            self.w = omega_e
            self.phi, self.g, self.e = (x[0] for x in step_matrices(self.d, omega_e))
        return self

    def next(self, i, u):
        return i @ self.phi.T + u @ self.g.T + self.e


class FcsMpc:
    """Finite control set: evaluates every sequence of switching states and applies the first state of the best one."""

    kind = "finite"

    def __init__(self, drive: Drive, cost: StageCost, horizon: int = 1):
        if not FCS_HORIZONS[0] <= horizon <= FCS_HORIZONS[1]:
            raise ValueError(f"the FCS-MPC evaluates 8^N sequences: N must be in {FCS_HORIZONS}, got {horizon}")
        self.d, self.cost, self.n, self.model = drive, cost, horizon, _Model(drive)
        self.last = None

    def reset(self) -> None:
        self.last = None

    def _advance(self, i, new, old, theta):
        legs = interlock_average(new, old, _abc(i, theta), self.d.t_interlock / self.d.t_s)
        return self.model.next(i, rotate(self.d.v_dc * legs @ CLARKE.T, -theta))

    def act(self, m: dict) -> int:
        d, dt = self.d, self.d.t_s
        self.model.at(m["omega_e"])
        i = self._advance(m["i"][None], m["pending"][None], m["applied"][None], m["theta"])      # when the command starts to act
        old, theta, total = m["pending"][None], m["theta"] + m["omega_e"] * dt, np.zeros(1)
        for _ in range(self.n):                                                                   # the tree of sequences, one level per period
            k = len(i)
            i, old, new = np.repeat(i, 8, axis=0), np.repeat(old, 8, axis=0), np.tile(STATES, (k, 1))
            i = self._advance(i, new, old, theta)
            total = np.repeat(total, 8) + self.cost(d, i, m["i_ref"], m["t_ref"], np.abs(new - old).sum(axis=1) / 3)
            old, theta = new, theta + m["omega_e"] * dt
        best = total.reshape(8, -1).min(axis=1)                                                  # best sequence that starts with each state
        self.last = best
        return int(np.argmin(best))


class CcsMpc:
    """Continuous control set: the voltage vectors of N periods, each one inside the circle V_dc/√3.

    Gauss-Newton on the residuals of the stage cost (the torque is not linear in the currents), and an accelerated
    projected gradient for each step. The projection onto the circle is exact, so the limit always holds.
    """

    kind = "continuous"

    def __init__(self, drive: Drive, cost: StageCost, horizon: int = 5, passes: int = 2, iterations: int = 40):
        if not CCS_HORIZONS[0] <= horizon <= CCS_HORIZONS[1]:
            raise ValueError(f"the horizon must be in {CCS_HORIZONS}, got {horizon}")
        self.d, self.cost, self.n, self.model = drive, cost, horizon, _Model(drive)
        self.passes, self.iterations = passes, iterations
        self._w = None
        self.reset()

    def reset(self) -> None:
        self.plan, self.last = None, None

    def _condense(self, omega_e: float) -> None:
        """Stacked currents X = P·i + S·U + c, with every u in its own dq frame."""
        if self._w == omega_e:
            return
        self._w, m, n = omega_e, self.model.at(omega_e), self.n
        self.P, self.S, self.c = np.zeros((2 * n, 2)), np.zeros((2 * n, 2 * n)), np.zeros(2 * n)
        P, S, c = np.eye(2), np.zeros((2, 2 * n)), np.zeros(2)
        for k in range(n):
            S = m.phi @ S
            S[:, 2 * k : 2 * k + 2] += m.g
            P, c = m.phi @ P, m.phi @ c + m.e
            self.P[2 * k : 2 * k + 2], self.S[2 * k : 2 * k + 2], self.c[2 * k : 2 * k + 2] = P, S, c

    def _dead_time(self, i, theta) -> np.ndarray:
        i_ab = rotate(i, theta)
        return rotate(np.array(inverter.dead_time_error_ab(i_ab[0], i_ab[1], self.d.v_dc, self.d.t_interlock, 1 / self.d.f_sw_max)), -theta)

    def _residuals(self, x, u, u_prev, m):
        """Residuals and their Jacobian with respect to U (volts); the cost is their sum of squares."""
        d, w, n = self.d, self.cost, self.n
        i = x.reshape(n, 2)
        r, J = [], []
        if w.current:
            k = np.sqrt(w.current) / d.i_max
            r.append(k * (x - np.tile(m["i_ref"], n)))
            J.append(k * self.S)
        if w.copper:
            k = np.sqrt(w.copper) / d.i_max
            r.append(k * x)
            J.append(k * self.S)
        if w.torque:
            k, kt, dl = np.sqrt(w.torque) / d.rated_torque, 1.5 * d.pole_pairs, d.l_d - d.l_q
            r.append(k * (d.torque(i[:, 0], i[:, 1]) - m["t_ref"]))
            J.append(k * kt * (dl * i[:, 1:] * self.S[0::2] + (d.psi_p + dl * i[:, :1]) * self.S[1::2]))
        size = np.maximum(np.hypot(i[:, 0], i[:, 1]), 1e-9)
        if w.limit and np.any(size > d.i_max):
            k, over = np.sqrt(w.limit), size > d.i_max
            r.append(k * np.where(over, size / d.i_max - 1, 0.0))
            J.append(k * (over / size / d.i_max)[:, None] * (i[:, :1] * self.S[0::2] + i[:, 1:] * self.S[1::2]))
        if w.field and np.any(i[:, 0] > 0):
            k, over = np.sqrt(w.field) / d.i_max, i[:, 0] > 0
            r.append(k * np.where(over, i[:, 0], 0.0))
            J.append(k * over[:, None] * self.S[0::2])
        if w.effort:
            k = np.sqrt(w.effort) / d.v_max
            D = np.eye(2 * n) - np.eye(2 * n, k=-2)
            r.append(k * (D @ u - np.concatenate([u_prev, np.zeros(2 * n - 2)])))
            J.append(k * D)
        return np.concatenate(r), np.concatenate(J)

    def _project(self, u):
        v = u.reshape(-1, 2)
        return (v * np.minimum(1.0, self.d.v_max / np.maximum(np.hypot(v[:, 0], v[:, 1]), 1e-9))[:, None]).ravel()

    def act(self, m: dict) -> np.ndarray:
        self._condense(m["omega_e"])
        theta = m["theta"] + m["omega_e"] * self.d.t_s
        i0 = self.model.next(m["i"], m["pending"] + self._dead_time(m["i"], m["theta"]))          # when the command starts to act
        loss = self._dead_time(i0, theta)                                                         # what the interlocking time will take
        base = self.P @ i0 + self.c
        u = np.zeros(2 * self.n) if self.plan is None else np.concatenate([self.plan[2:], self.plan[-2:]])
        for _ in range(self.passes):
            r, J = self._residuals(base + self.S @ u, u, m["pending"], m)
            H, g = J.T @ J, J.T @ r
            L = np.linalg.eigvalsh(H)[-1]
            free = u - np.linalg.lstsq(H, g, rcond=1e-10)[0]
            if np.all(np.hypot(free[0::2], free[1::2]) <= self.d.v_max):
                u = free                                                                          # no limit is active: closed form
                continue
            v = z = self._project(free)
            t = 1.0
            for _ in range(self.iterations):
                new = self._project(z - (H @ (z - u) + g) / L)
                t2 = (1 + np.sqrt(1 + 4 * t * t)) / 2
                v, z, t = new, new + (t - 1) / t2 * (new - v), t2
            u = v
        self.plan = u
        r, _ = self._residuals(base + self.S @ u, u, m["pending"], m)
        self.last = {"cost": float(r @ r), "currents": (base + self.S @ u).reshape(-1, 2), "voltages": u.reshape(-1, 2)}
        return u[:2] - loss


class Foc:
    """Field-oriented control: a PI per axis with decoupling and anti-windup, as a reference for the other four."""

    kind = "continuous"

    def __init__(self, drive: Drive):
        self.d = drive
        self.kp = np.array([drive.l_d, drive.l_q]) / (3 * drive.t_s)                             # magnitude optimum: 1.5 periods of delay
        self.ki = self.kp / (10 * 1.5 * drive.t_s)
        self.reset()

    def reset(self) -> None:
        self.x = np.zeros(2)

    def act(self, m: dict) -> np.ndarray:
        d, i, e = self.d, m["i"], m["i_ref"] - m["i"]
        feed = np.array([-m["omega_e"] * d.l_q * i[1], m["omega_e"] * (d.l_d * i[0] + d.psi_p)])
        u = self.kp * e + self.x + feed
        k = min(1.0, d.v_max / max(np.hypot(*u), 1e-9))
        self.x = self.x + self.ki * d.t_s * e + (k - 1) * u * 0.2                                # back-calculation when the voltage is at its limit
        return u * k
