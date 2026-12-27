"""FOC reference controller of the twin, float64 and batched. ``csrc/spade_ctrl.c`` is the same
algorithm in float32: a change here is a change there (criteria C1 and C2).

    speed PI (1 ms) -> torque -> MTPA table -> current PI with decoupling (100 µs) -> circular limit

Every gain comes from the profile. The current loop is designed for T_sigma = 1.5 periods (one period
of computation and half of hold) and the voltage angle is advanced by the same 1.5 periods. There is
no field weakening: the controller works in the constant-torque region (decision L02). Above +13 % of the
nominal bus voltage the torque opposed to the speed is limited, and it is zero at +18 %.
The controller receives ``Measured`` only."""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.twin.control.limits import BRAKE_BAND
from driveflow.twin.control.mtpa import torque_table
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import Measured

SQRT3 = float(np.sqrt(3.0))


@dataclasses.dataclass(frozen=True)
class FocParams:
    """What the firmware is compiled with. ``design`` derives it from a profile."""

    pole_pairs: float
    r_s: float
    l_d: float
    l_q: float
    psi_p: float
    kp_d: float
    kp_q: float
    ki_d: float                 # 1/s-scaled: V/(A·s)
    ki_q: float
    kp_w: float                 # N·m·s/rad
    ki_w: float                 # N·m/rad
    i_max: float
    t_max: float                # torque limit = MTPA torque at i_max
    accel_max: float            # rad/s², slope of the internal speed reference
    comp_periods: float
    speed_divider: int
    period_s: float
    table_d: tuple
    table_q: tuple
    v_brake_lo: float           # above this bus voltage the braking torque starts to fall
    v_brake_hi: float           # and here it is zero

    def scaled(self, x) -> "FocParams":
        """Five multipliers on the gains, the search space of the classical tuning:
        (kp_d, kp_q, ki_d and ki_q, kp_w, ki_w)."""
        return dataclasses.replace(self, kp_d=self.kp_d * x[0], kp_q=self.kp_q * x[1], ki_d=self.ki_d * x[2], ki_q=self.ki_q * x[2], kp_w=self.kp_w * x[3], ki_w=self.ki_w * x[4])


def design(profile, period_s: float = 1e-4, t_sigma_periods: float = 1.5, speed_divider: int = 10, a: float = 4.0) -> FocParams:
    """Magnitude optimum for the currents and symmetrical optimum (spread ``a``) for the speed."""
    si = profile.si() if hasattr(profile, "si") else dict(profile)
    t_sigma = t_sigma_periods * period_s
    t_max, td, tq = torque_table(si, si["i_max"])
    j = si["j_rotor"] + si["j_load"]
    # small delays seen by the speed loop: current loop, half a speed sample plus its hold, speed observer
    t_speed = 2.0 * t_sigma + speed_divider * period_s + 2.0 / 1500.0
    kp_w = j / (a * t_speed)
    return FocParams(
        pole_pairs=si["pole_pairs"], r_s=si["r_s"], l_d=si["l_d"], l_q=si["l_q"], psi_p=si["psi_p"],
        kp_d=si["l_d"] / (2.0 * t_sigma), kp_q=si["l_q"] / (2.0 * t_sigma), ki_d=si["r_s"] / (2.0 * t_sigma), ki_q=si["r_s"] / (2.0 * t_sigma),
        kp_w=kp_w, ki_w=kp_w / (a * a * t_speed), i_max=si["i_max"], t_max=t_max, accel_max=2.0 * t_max / j,
        comp_periods=t_sigma_periods, speed_divider=speed_divider, period_s=period_s, table_d=tuple(td), table_q=tuple(tq),
        v_brake_lo=BRAKE_BAND[0] * si["v_dc"], v_brake_hi=BRAKE_BAND[1] * si["v_dc"])


class FocController:
    """Batched reference. ``step(measured, omega_ref)`` returns ``(u_alpha, u_beta)``; the last signals
    are in ``self.log``. ``residual(features) -> (du_d, du_q)`` in units of V_max is the bounded AI term
    (D8): with ``None`` the controller is exactly the FOC."""

    def __init__(self, params: FocParams, n_env: int = 1, residual=None):
        self.par, self.n, self.residual = params, n_env, residual
        self.table_d, self.table_q = np.asarray(params.table_d), np.asarray(params.table_q)
        self.reset()

    def reset(self):
        z = lambda: np.zeros(self.n)
        self.int_d, self.int_q, self.int_w = z(), z(), z()
        self.i_d_ref, self.i_q_ref, self.torque_ref, self.w_ref = z(), z(), z(), z()
        self._limited = np.zeros(self.n, dtype=bool)
        self.count = 0
        self._started = False
        self.log = {}

    def references(self, torque):
        """MTPA currents for a torque: linear interpolation of the table."""
        p = self.par
        last = len(self.table_d) - 1
        pos = np.minimum(np.abs(torque) / p.t_max, 1.0) * last
        k = np.minimum(pos.astype(np.int64), last - 1)
        frac = pos - k
        i_d = self.table_d[k] + frac * (self.table_d[k + 1] - self.table_d[k])
        i_q = self.table_q[k] + frac * (self.table_q[k + 1] - self.table_q[k])
        return i_d, np.where(torque < 0, -i_q, i_q)

    def braking(self, torque, omega, v_dc):
        """The torque the bus voltage allows: only a torque opposed to the speed is limited."""
        p = self.par
        cap = p.t_max * np.clip((p.v_brake_hi - v_dc) / (p.v_brake_hi - p.v_brake_lo), 0.0, 1.0)
        return np.where((v_dc > p.v_brake_lo) & (torque * omega < 0), np.clip(torque, -cap, cap), torque)

    def _speed(self, omega, omega_ref, v_dc):
        p = self.par
        dt = p.period_s * p.speed_divider
        step = p.accel_max * dt
        self.w_ref = self.w_ref + np.clip(omega_ref - self.w_ref, -step, step)
        e = self.w_ref - omega
        raw = p.kp_w * e + self.int_w
        torque = np.clip(raw, -p.t_max, p.t_max)
        # clamping: integrate only if not pushing further into the limit
        hold = (raw != self.braking(torque, omega, v_dc)) & (raw * e > 0)
        self.int_w = np.clip(np.where(hold, self.int_w, self.int_w + p.ki_w * dt * e), -p.t_max, p.t_max)
        self.torque_ref = torque
        self.i_d_ref, self.i_q_ref = self.references(torque)

    def voltage_dq(self, e_d, e_q, i_d, i_q, omega_e):
        """Current PI with decoupling, before the residual and the limit."""
        p = self.par
        return p.kp_d * e_d + self.int_d - omega_e * p.l_q * i_q, p.kp_q * e_q + self.int_q + omega_e * (p.l_d * i_d + p.psi_p)

    def step(self, m: Measured, omega_ref, i_ref=None):
        if not isinstance(m, Measured):
            raise TypeError("the controller only accepts the measured part of the twin's output")
        p = self.par
        if not self._started:  # bumpless start on a turning motor
            self.w_ref, self._started = np.array(m.omega_rad_s, dtype=float), True
        if i_ref is not None:
            self.i_d_ref, self.i_q_ref = i_ref
        elif self.count == 0:
            self._speed(m.omega_rad_s, omega_ref, m.v_dc_v)
        if i_ref is None:  # every period, not only when the speed loop runs: the bus is faster than 1 ms
            high = m.v_dc_v > p.v_brake_lo
            if high.any() or self._limited.any():
                self.i_d_ref, self.i_q_ref = self.references(self.braking(self.torque_ref, m.omega_rad_s, m.v_dc_v))
            self._limited = high
        self.count = (self.count + 1) % p.speed_divider

        i_a, i_b = pmsm.abc_to_ab(m.i_abc_a[:, 0], m.i_abc_a[:, 1], m.i_abc_a[:, 2])
        i_d, i_q = pmsm.ab_to_dq(i_a, i_b, m.theta_e_rad)
        omega_e = p.pole_pairs * m.omega_rad_s
        e_d, e_q = self.i_d_ref - i_d, self.i_q_ref - i_q
        v_max = m.v_dc_v / SQRT3
        u_d, u_q = self.voltage_dq(e_d, e_q, i_d, i_q, omega_e)
        if self.residual is not None:
            du_d, du_q = self.residual(e_d, e_q, i_d, i_q, omega_e, m.v_dc_v)
            u_d, u_q = u_d + du_d * v_max, u_q + du_q * v_max
        # circular limit, d axis first: the q axis gets what is left
        lim_d = np.clip(u_d, -v_max, v_max)
        room = np.sqrt(np.maximum(v_max * v_max - lim_d * lim_d, 0.0))
        lim_q = np.clip(u_q, -room, room)
        # anti-windup by back-calculation: the integrator absorbs what the limit removed
        k_d, k_q = p.ki_d * p.period_s, p.ki_q * p.period_s
        self.int_d = self.int_d + k_d * (e_d + (lim_d - u_d) / p.kp_d)
        self.int_q = self.int_q + k_q * (e_q + (lim_q - u_q) / p.kp_q)

        theta_v = m.theta_e_rad + p.comp_periods * p.period_s * omega_e
        self.log = {"i_d_ref_a": self.i_d_ref, "i_q_ref_a": self.i_q_ref, "u_d_v": lim_d, "u_q_v": lim_q, "v_max_v": v_max, "torque_ref_nm": self.torque_ref}
        return pmsm.dq_to_ab(lim_d, lim_q, theta_v)
