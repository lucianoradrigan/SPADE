"""An incremental encoder with index, and a load with dry friction, for the study of the initial angle.

An incremental encoder counts from the angle it had when it was powered, which nobody knows. Its index marks one angle
of the mechanical turn. ``TwinPlant`` gives an absolute angle, which no such encoder has: ``IncrementalEncoder`` takes
that knowledge away. SIMULATED."""

from __future__ import annotations

import numpy as np

from driveflow.twin.plant import pmsm, sensors
from driveflow.twin.plant.twin_plant import TwinPlant


class IncrementalEncoder:
    """``read`` gives the electrical angle turned since power-on, whether the index was crossed forwards during the last
    period, and the angle turned at that instant (the counter latched by the hardware, exact to one count)."""

    def __init__(self, plant: TwinPlant, index_rad, present=True):
        n = plant.n_env
        self.plant, self.pp = plant, plant.p["pole_pairs"]
        self.index = np.broadcast_to(np.asarray(index_rad, dtype=float), (n,))        # mechanical angle of the index
        self.present = np.broadcast_to(np.asarray(present, dtype=bool), (n,))
        self._last, self._mech, self.turned = plant._last.theta_e_rad.copy(), plant.x[3] / self.pp, np.zeros(n)

    def stored_angle(self) -> np.ndarray:
        """Electrical angle of the index as the commissioning wrote it down: with the encoder offset of the condition,
        which here is the error of that calibration."""
        return sensors.wrap(self.index * self.pp + self.plant.enc_offset)

    def read(self):
        theta, mech = self.plant._last.theta_e_rad, self.plant.x[3] / self.pp
        self.turned = self.turned + sensors.wrap(theta - self._last)
        before, now = sensors.wrap(self._mech - self.index), sensors.wrap(mech - self.index)
        seen = self.present & (before < 0) & (now >= 0) & (now - before < np.pi)
        self._last, self._mech = theta.copy(), mech
        latched, counts = self.stored_angle(), self.plant.sensor.encoder_counts
        if counts is not None:
            latched = sensors.quantize(latched, sensors.TWO_PI * self.pp / counts)
        return self.turned, seen, self.turned - sensors.wrap(theta - latched)


class DryFrictionPlant(TwinPlant):
    """The load's magnitude is a dry friction: against the speed when the shaft turns, and holding it still while the
    motor's torque is smaller."""

    def reset(self, *a, **kw):
        out = super().reset(*a, **kw)
        self._friction, self._before = np.abs(self.load), self.x[2].copy()
        return out

    def _advance(self, u, dt_s):
        i_d, i_q, omega, theta = self.x
        torque = pmsm.torque_nm(i_d, i_q, self.p)
        stopped = (omega * self._before <= 0) & (self._friction > 0)                  # crossed zero in the last period
        stuck = stopped & (np.abs(torque) <= self._friction)
        omega = np.where(stuck, 0.0, omega)
        self._before = np.where(stopped, np.where(stuck, 0.0, np.sign(torque)), omega)
        self.load = np.where(stuck, torque, self._friction * np.where(stopped, np.sign(torque), np.sign(omega)))
        self.x = (i_d, i_q, omega, theta)
        return super()._advance(u, dt_s)
