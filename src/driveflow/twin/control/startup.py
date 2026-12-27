"""How a drive with an incremental encoder finds its electrical angle: Python only, a study. The firmware does not have it.

    gates off, measure the current offsets -> align on two field angles 90° apart -> check that the rotor followed
      method "align": the angle is that of the field
      method "index": turn slowly until the index, whose angle was written down at commissioning

The sequence sees what a firmware would see: ``Measured`` without its angle, the angle turned since power-on and the
index. Every limit of ``SAFE_BRINGUP`` applies: 10 % of the current, of the speed and of the voltage, and 10 s."""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.twin.control.foc import FocController, FocParams
from driveflow.twin.control.limits import BRINGUP_FRACTION, BRINGUP_SECONDS
from driveflow.twin.control.mtpa import torque_table
from driveflow.twin.plant.sensors import wrap
from driveflow.twin.plant.twin_plant import Measured

CALIBRATE, ALIGN, SEARCH, FOUND, DONE, FAULT = range(6)
NOT_FOLLOWED, NOT_STILL, NO_INDEX, TOO_LONG, RUNAWAY = range(1, 6)
REASONS = ("", "the rotor did not follow the field", "the rotor did not settle", "no index in the travel allowed", "the search took too long", "the rotor ran away")


@dataclasses.dataclass(frozen=True)
class StartupConfig:
    current_a: float = 20.0             # of the field; under the 24 A of SAFE_BRINGUP to leave room for errors and overshoot
    calibrate_s: float = 0.05           # gates off: average of the current sensors
    ramp_s: float = 0.3                 # of the current
    hold_s: float = 1.7                 # first field angle, ramp included in the time before it
    move_s: float = 0.3                 # the field turns 90° forwards
    settle_s: float = 1.7
    window_s: float = 0.05              # where the angle is averaged and the rotor must be still
    damping_a_s: float = 5.0            # A of quadrature current per rad/s of the shaft
    damping_share: float = 0.7          # of the current at most
    follow_tol_rad: float = np.deg2rad(10.0)        # method "align": how far from 90° the rotor may have turned
    follow_tol_index_rad: float = np.deg2rad(60.0)  # method "index": it only needs torque to turn
    still_rad: float = np.deg2rad(1.0)
    search_rad_s: float = 5.0           # of the shaft
    search_accel_rad_s2: float = 20.0
    search_turns: float = 1.1           # without the index in this travel, the sequence stops
    search_s: float = 2.5               # and after this time, if the shaft does not turn
    runaway_rad_s: float = 15.0         # while aligning: the load is stronger than the field
    runaway_turns: float = 1.0          # electrical
    after_s: float = 0.1                # with the angle of the index, before calling it done
    kp_w_scale: float = 0.25
    current_gain_scale: float = 0.5     # of the gains of the d axis: the noise of the sensors moves the true current less
    calibrate: bool = True


def startup_params(foc: FocParams, si: dict, cfg: StartupConfig) -> FocParams:
    """The controller of the sequence. Both axes use the gains of the d axis: until the angle is known, either axis of the
    controller may be on the rotor's low inductance, where the gain of the q axis is unstable."""
    t_max, td, tq = torque_table(si, cfg.current_a)
    g = cfg.current_gain_scale
    return dataclasses.replace(foc, kp_d=g * foc.kp_d, kp_q=g * foc.kp_d, ki_d=g * foc.ki_d, ki_q=g * foc.ki_d, i_max=cfg.current_a, t_max=t_max, table_d=tuple(td), table_q=tuple(tq),
                               kp_w=foc.kp_w * cfg.kp_w_scale, ki_w=foc.ki_w * cfg.kp_w_scale**2, accel_max=cfg.search_accel_rad_s2)


class Startup:
    """``align_reason`` is the outcome of the method "align", whose sequence ends with the alignment. The sequence goes on
    with the method "index", whose outcome is ``reason``: one run answers for both."""

    def __init__(self, foc: FocParams, si: dict, n: int, index_angle_rad, cfg: StartupConfig | None = None):
        c = self.cfg = cfg or StartupConfig()
        self.n, self.pp, self.period, self.index_angle = n, foc.pole_pairs, foc.period_s, np.asarray(index_angle_rad, dtype=float)
        self.omega_max = BRINGUP_FRACTION * si["omega_nominal"]
        self.ctrl = FocController(startup_params(foc, si, c), n)
        t = np.cumsum([c.calibrate_s, c.ramp_s, c.hold_s, c.move_s, c.settle_s])
        self.k_cal, self.k_ramp, self.k_first, self.k_move, self.k_align = (int(round(x / self.period)) for x in t)
        self.k_window, self.k_search = int(round(c.window_s / self.period)), int(round((t[-1] + c.search_s) / self.period))
        if (t[-1] + c.search_s + c.after_s) > BRINGUP_SECONDS:
            raise ValueError(f"the sequence must fit in the {BRINGUP_SECONDS:g} s of one SAFE_BRINGUP attempt")
        if c.current_a > BRINGUP_FRACTION * si["i_max"] or c.search_rad_s > self.omega_max:
            raise ValueError("over 10 % of the nominal current or speed")
        self.k, self.phase, self.reason = 0, np.full(n, CALIBRATE), np.zeros(n, dtype=int)
        self.align_reason, self.followed = np.zeros(n, dtype=int), np.zeros(n)
        self.offset, self.zero = np.zeros((n, 3)), np.zeros(n)
        self._sum, self._lo, self._hi = np.zeros(n), np.full(n, np.inf), np.full(n, -np.inf)
        self.first, self.start, self.found_at, self.jump = np.zeros(n), np.zeros(n), np.full(n, -1), np.full(n, np.nan)

    def _window(self, end: int, turned):
        """Mean of the angle turned over the last periods before ``end``; None until then."""
        if end - self.k_window <= self.k < end:
            self._sum, self._lo, self._hi = self._sum + turned, np.minimum(self._lo, turned), np.maximum(self._hi, turned)
        if self.k != end - 1:
            return None
        mean, still = self._sum / self.k_window, self._hi - self._lo <= self.cfg.still_rad
        self._sum, self._lo, self._hi = np.zeros(self.n), np.full(self.n, np.inf), np.full(self.n, -np.inf)
        return mean, still

    def _fail(self, rows, reason: int):
        rows = rows & (self.phase != FAULT)
        self.reason = np.where(rows, reason, self.reason)
        self.phase = np.where(rows, FAULT, self.phase)

    def angle(self, turned):
        """The electrical angle the controller believes in, once it is aligned."""
        return wrap(turned + self.zero)

    def step(self, m: Measured, turned, index_seen, turned_at_index):
        """(u_alpha, u_beta, enable) for one period."""
        c, k = self.cfg, self.k
        off = (np.zeros(self.n), np.zeros(self.n), np.zeros(self.n, dtype=bool))
        if k < self.k_cal:
            self.offset += m.i_abc_a / self.k_cal
            self.k += 1
            return off
        if k == self.k_cal:
            self.offset *= float(c.calibrate)
            self.phase[:] = ALIGN
        seen = Measured(m.t_s, m.i_abc_a - self.offset, None, None, m.v_dc_v * BRINGUP_FRACTION, m.temp_c)
        if k < self.k_align:
            field = 0.5 * np.pi * np.clip((k - self.k_first) / (self.k_move - self.k_first), 0.0, 1.0)
            amp = c.current_a * min((k - self.k_cal) / (self.k_ramp - self.k_cal), 1.0)
            i_q = np.clip(-c.damping_a_s * m.omega_rad_s, -c.damping_share * amp, c.damping_share * amp)
            seen.theta_e_rad, seen.omega_rad_s = np.full(self.n, field), np.zeros(self.n)
            u = self.ctrl.step(seen, None, i_ref=(np.sqrt(amp**2 - i_q**2), i_q))
            self._fail((np.abs(m.omega_rad_s) > c.runaway_rad_s) | (np.abs(turned) > c.runaway_turns * 2 * np.pi), RUNAWAY)
            w = self._window(self.k_first, turned)
            if w:
                self.first = w[0]
                self._fail(~w[1], NOT_STILL)
            w = self._window(self.k_align, turned)
            if w:
                self.zero = 0.5 * np.pi - w[0]
                self._fail(~w[1], NOT_STILL)
                self.followed = w[0] - self.first
                miss = np.abs(self.followed - 0.5 * np.pi)
                self.align_reason = np.where((self.reason == 0) & (miss > c.follow_tol_rad), NOT_FOLLOWED, self.reason)
                self._fail(miss > c.follow_tol_index_rad, NOT_FOLLOWED)
                self.phase = np.where(self.phase == ALIGN, SEARCH, self.phase)
                self.start = turned.copy()
        else:
            new = index_seen & (self.phase == SEARCH)
            zero = self.index_angle - turned_at_index
            self.jump = np.where(new, wrap(zero - self.zero), self.jump)
            self.zero, self.found_at = np.where(new, zero, self.zero), np.where(new, k, self.found_at)
            self.phase = np.where(new, FOUND, self.phase)
            self.phase = np.where((self.phase == FOUND) & (k - self.found_at >= round(c.after_s / self.period)), DONE, self.phase)
            self._fail((self.phase == SEARCH) & (np.abs(turned - self.start) > c.search_turns * 2 * np.pi * self.pp), NO_INDEX)
            self._fail((self.phase == SEARCH) & (k >= self.k_search - 1), TOO_LONG)
            seen.theta_e_rad, seen.omega_rad_s = self.angle(turned), m.omega_rad_s
            u = self.ctrl.step(seen, np.full(self.n, c.search_rad_s))
        self.k += 1
        return (*u, self.phase != FAULT)
