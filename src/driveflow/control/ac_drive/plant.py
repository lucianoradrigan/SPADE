"""The simulated AC drive: PMSM currents at a speed the load machine holds, two-level inverter, one period of delay.

Between two control instants the inverter holds a stator-frame voltage and the speed does not change, so the dq equations
are linear and the step is exact (a matrix exponential, no integration error). A batch of drives advances together.

- ``finite``: the action is one of the eight switching states. A leg that changes state follows its diode during the
  interlocking time, as in Brosch et al. (arXiv:1911.12065, eq. 12-13).
- ``continuous``: the action is a dq voltage vector for the modulator, limited to the circle V_dc/√3. The interlocking
  time takes V_dc·T_i·f_sw from each leg against its current.

A command computed from the measurement at k is applied from k+1 to k+2: the observation carries the pending command.
"""

from __future__ import annotations

import dataclasses
import functools
from pathlib import Path

import numpy as np
import yaml
from scipy.linalg import expm

from driveflow.twin.plant import inverter
from driveflow.twin.plant.pmsm import ab_to_abc

CONFIG = Path(__file__).resolve().parents[4] / "configs" / "ac_drive" / "brusa_hsm16_skiip.yaml"
#: s_abc of every action of the finite set
STATES = np.array([[(k >> 2) & 1, (k >> 1) & 1, k & 1] for k in range(8)], dtype=np.float64)
#: Clarke transform (amplitude invariant) of three leg values
CLARKE = np.array([[2 / 3, -1 / 3, -1 / 3], [0.0, 1 / np.sqrt(3.0), -1 / np.sqrt(3.0)]])
KINDS = ("finite", "continuous")


@functools.lru_cache(maxsize=4)
def config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


@dataclasses.dataclass(frozen=True)
class Drive:
    """SI values of the motor and the inverter."""

    pole_pairs: float
    r_s: float
    l_d: float
    l_q: float
    psi_p: float
    i_max: float
    rated_torque: float
    v_dc: float
    t_s: float
    f_sw: float
    t_interlock: float
    speed_min: float
    speed_max: float
    trip_factor: float

    @property
    def v_max(self) -> float:
        return self.v_dc / np.sqrt(3.0)

    def omega_e(self, rpm):
        return np.asarray(rpm, dtype=np.float64) * np.pi / 30.0 * self.pole_pairs

    def torque(self, i_d, i_q):
        return 1.5 * self.pole_pairs * (self.psi_p + (self.l_d - self.l_q) * i_d) * i_q

    def scaled(self, **factors) -> "Drive":
        """The same drive with some values multiplied, for the tests of a wrong model."""
        return dataclasses.replace(self, **{k: getattr(self, k) * f for k, f in factors.items()})


def load_drive(kind: str = "finite", path: Path = CONFIG) -> Drive:
    """The drive with the control period of ``kind``: a switching state is chosen more often than a modulator is updated.
    Everything but ``t_s`` is the same for both."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
    flat = {k: float(v["value"]) for part in ("motor", "inverter", "operation") for k, v in config(path)[part].items()}
    flat["t_s"] = flat["t_s_finite" if kind == "finite" else "t_s_modulated"]
    return Drive(**{f.name: flat[f.name] for f in dataclasses.fields(Drive)})


def rotate(v, angle):
    """v (…, 2) turned by ``angle``."""
    c, s = np.cos(angle), np.sin(angle)
    return np.stack([c * v[..., 0] - s * v[..., 1], s * v[..., 0] + c * v[..., 1]], axis=-1)


def step_matrices(d: Drive, omega_e, dt: float | None = None):
    """(Phi, G, e) of i+ = Phi·i + G·u + e, with u the dq voltage at the start of the period, held in the stator frame."""
    w = np.atleast_1d(np.asarray(omega_e, dtype=np.float64))
    m = np.zeros((len(w), 5, 5))
    m[:, 0, 0], m[:, 0, 1], m[:, 0, 2] = -d.r_s / d.l_d, w * d.l_q / d.l_d, 1 / d.l_d
    m[:, 1, 1], m[:, 1, 0], m[:, 1, 3], m[:, 1, 4] = -d.r_s / d.l_q, -w * d.l_d / d.l_q, 1 / d.l_q, -w * d.psi_p / d.l_q
    m[:, 2, 3], m[:, 3, 2] = w, -w                              # a vector fixed to the stator turns backwards in dq
    z = expm(m * (d.t_s if dt is None else dt))
    return z[:, :2, :2], z[:, :2, 2:4], z[:, :2, 4]


@functools.lru_cache(maxsize=4)
def _mtpa_table(d: Drive, n: int = 601):
    i = np.linspace(0.0, 1.2 * d.i_max, n)
    a = d.psi_p / (4 * (d.l_q - d.l_d))
    i_d = a - np.sqrt(a * a + i * i / 2)
    i_q = np.sqrt(np.maximum(i * i - i_d * i_d, 0.0))
    return d.torque(i_d, i_q), i_d, i_q


def mtpa(d: Drive, torque):
    """(i_d, i_q) with the least current that gives ``torque`` (a machine with L_q > L_d)."""
    t, i_d, i_q = _mtpa_table(d)
    x = np.abs(np.asarray(torque, dtype=np.float64))
    return np.interp(x, t, i_d), np.sign(torque) * np.interp(x, t, i_q)


def interlock_average(new, old, i_abc, share: float):
    """Mean leg state over the period: a leg that changes follows its diode during the interlocking time."""
    diode = (i_abc <= 0).astype(np.float64)
    return np.where(new != old, (1 - share) * new + share * diode, new)


class DriveBatch:
    """``n`` drives in step. Units: A, V, electrical rad/s, rad."""

    def __init__(self, n: int, kind: str, drive: Drive | None = None):
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        self.n, self.kind, self.d = n, kind, drive or load_drive(kind)
        self.i, self.theta, self.w = np.zeros((n, 2)), np.zeros(n), np.zeros(n)
        self.phi, self.g, self.e = np.zeros((n, 2, 2)), np.zeros((n, 2, 2)), np.zeros((n, 2))
        self.pending = np.zeros((n, 3 if kind == "finite" else 2))      # switching state, or dq voltage of the next period
        self.applied = np.zeros_like(self.pending)
        self.u_dq = np.zeros((n, 2))                                     # mean voltage that reached the motor

    def reset(self, omega_e, i=None, theta=0.0, mask=None) -> None:
        k = np.arange(self.n) if mask is None else np.flatnonzero(mask)
        if not len(k):
            return
        w = np.broadcast_to(np.asarray(omega_e, dtype=np.float64), len(k))
        self.w[k], self.theta[k], self.i[k] = w, theta, 0.0 if i is None else i
        self.phi[k], self.g[k], self.e[k] = step_matrices(self.d, w)
        self.pending[k] = self.applied[k] = self.u_dq[k] = 0.0

    def _voltage(self) -> np.ndarray:
        """Mean dq voltage of this period, with the interlocking time."""
        d, i_ab = self.d, rotate(self.i, self.theta)
        i_abc = np.stack(ab_to_abc(i_ab[:, 0], i_ab[:, 1]), axis=-1)
        if self.kind == "finite":
            legs = interlock_average(self.pending, self.applied, i_abc, d.t_interlock / d.t_s)
            return rotate(d.v_dc * legs @ CLARKE.T, -self.theta)
        err = inverter.dead_time_error_ab(i_ab[:, 0], i_ab[:, 1], d.v_dc, d.t_interlock, 1 / d.f_sw)
        return self.pending + rotate(np.stack(err, axis=-1), -self.theta)

    def step(self, command) -> np.ndarray:
        """Advance one period with the pending command and store the new one. Returns the leg changes of the period."""
        u = self._voltage()
        changes = np.abs(self.pending - self.applied).sum(axis=1) if self.kind == "finite" else np.full(self.n, 3.0)
        self.i = np.einsum("nij,nj->ni", self.phi, self.i) + np.einsum("nij,nj->ni", self.g, u) + self.e
        self.theta = np.mod(self.theta + self.w * self.d.t_s, 2 * np.pi)
        self.applied, self.u_dq = self.pending, u
        if self.kind == "finite":
            self.pending = STATES[np.asarray(command, dtype=np.int64).reshape(self.n)]
        else:
            v = np.asarray(command, dtype=np.float64).reshape(self.n, 2)
            self.pending = v * np.minimum(1.0, self.d.v_max / np.maximum(np.hypot(v[:, 0], v[:, 1]), 1e-9))[:, None]
        return changes

    def pending_dq(self) -> np.ndarray:
        return rotate(self.d.v_dc * self.pending @ CLARKE.T, -self.theta) if self.kind == "finite" else self.pending

    def torque(self) -> np.ndarray:
        return self.d.torque(self.i[:, 0], self.i[:, 1])
