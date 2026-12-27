"""The motor twin: PMSM, inverter, sensors, thermal model and faults behind one batched interface.

    plant = TwinPlant()
    out = plant.reset(profile, conditions, seed)
    while ...:
        out = plant.step(controller(out.measured), 1e-4)

``TwinOutput.measured`` is what a firmware sees and is the only thing a controller may receive;
``TwinOutput.true`` is for metrics. Every array has ``n_env`` as its first axis. SIMULATED.

Timing: at instant k the sample is taken and the controller computes; with ``delay`` its voltage acts
from k+1 to k+2, constant in the stator frame."""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.twin.plant import inverter, pmsm, pmsm_abc, sensors, thermal
from driveflow.twin.plant.faults import FaultBank

PERIOD_S = 1e-4
#: an open phase that never crosses zero (standstill) is forced open after this time
OPEN_PHASE_FORCE_S = 0.02
_NOISE_BLOCK = 512
BUSES = ("stiff", "one_quadrant")
#: ``assumed``: no supply is defined. The sweep of criterion B2 uses 1, 5 and 20 mF
BUS_CAPACITANCE_F = 5e-3


@dataclasses.dataclass(frozen=True)
class TwinOptions:
    """Each effect can be switched off; with all of them off the plant is ``pmsm.rk4_step``."""

    hold: str = "ab"
    limit: bool = True       # circular voltage limit and SVPWM
    delay: bool = True       # one period of computation
    dead_time: bool = True
    sensor_errors: bool = True  # gain, offset, noise, quantization
    thermal: bool = True
    substeps: int = pmsm.SUBSTEPS
    #: "stiff": constant voltage, absorbs any braking energy. "one_quadrant": a capacitor and a source that
    #: supplies at the condition's voltage and absorbs nothing
    bus: str = "stiff"
    bus_capacitance_f: float = BUS_CAPACITANCE_F

    def __post_init__(self):
        if self.bus not in BUSES:
            raise ValueError(f"bus must be one of {BUSES}, got {self.bus!r}")
        if not self.bus_capacitance_f > 0:
            raise ValueError("the bus capacitance must be positive")

    @classmethod
    def ideal(cls, hold: str = "ab") -> "TwinOptions":
        return cls(hold=hold, limit=False, delay=False, dead_time=False, sensor_errors=False, thermal=False)


@dataclasses.dataclass
class Conditions:
    """What differs between the motors of a batch. ``plant`` holds arrays for ``pmsm.params_from_si``."""

    n_env: int
    plant: dict = dataclasses.field(default_factory=dict)
    v_dc: np.ndarray | float | None = None
    current_noise_a: np.ndarray | float = 0.0
    current_offset_a: np.ndarray | float = 0.0   # scalar, (n,) or (n, 3)
    current_gain: np.ndarray | float = 0.0
    encoder_offset_rad: np.ndarray | float = 0.0
    dead_time_s: np.ndarray | float = 0.0
    omega0_rad_s: np.ndarray | float = 0.0
    theta0_rad: np.ndarray | float = 0.0
    omega_ref_rad_s: np.ndarray | float = 0.0
    load_nm: np.ndarray | float = 0.0
    t_load_s: np.ndarray | float = 0.0
    duration_s: np.ndarray | float = 0.1
    faults: list | None = None
    seeds: np.ndarray | None = None              # one per motor; else derived from reset(seed)

    def column(self, name: str) -> np.ndarray:
        return np.broadcast_to(np.asarray(getattr(self, name), dtype=float), (self.n_env,)).copy()

    def three(self, name: str) -> np.ndarray:
        v = np.asarray(getattr(self, name), dtype=float)
        return np.broadcast_to(v[:, None] if v.ndim == 1 else v, (self.n_env, 3)).copy()

    def take(self, idx) -> "Conditions":
        """The sub-batch ``idx``; with ``seeds`` set, each motor repeats its own noise."""
        idx = np.asarray(idx)
        pick = lambda v: v if v is None or np.ndim(v) == 0 else np.asarray(v)[idx]
        kw = {f.name: pick(getattr(self, f.name)) for f in dataclasses.fields(self) if f.name not in ("n_env", "plant", "faults")}
        return Conditions(n_env=len(idx), plant={k: pick(v) for k, v in self.plant.items()},
                          faults=None if self.faults is None else [self.faults[i] for i in idx], **kw)


@dataclasses.dataclass
class Measured:
    """What the firmware sees. Nothing here is a true value."""

    t_s: float
    i_abc_a: np.ndarray        # (n, 3)
    theta_e_rad: np.ndarray
    omega_rad_s: np.ndarray
    v_dc_v: np.ndarray
    temp_c: np.ndarray


@dataclasses.dataclass
class TrueState:
    """Only for metrics."""

    t_s: float
    i_d_a: np.ndarray
    i_q_a: np.ndarray
    omega_rad_s: np.ndarray
    theta_e_rad: np.ndarray
    torque_nm: np.ndarray
    i_abc_a: np.ndarray
    temp_winding_c: np.ndarray
    temp_housing_c: np.ndarray
    u_ab_v: np.ndarray         # voltage that acted in the last period, (n, 2)
    v_dc_v: np.ndarray


@dataclasses.dataclass
class TwinOutput:
    measured: Measured
    true: TrueState


class TwinPlant:
    def __init__(self, options: TwinOptions | None = None, sensor: sensors.SensorConfig | None = None):
        self.opt = options or TwinOptions()
        self.sensor = sensor or sensors.SensorConfig()

    # ------------------------------------------------------------------ reset
    def reset(self, profile, conditions: Conditions | None = None, seed: int = 0) -> TwinOutput:
        c = self.cond = conditions or Conditions(1)
        si = self.si = profile.si() if hasattr(profile, "si") else dict(profile)
        n = self.n_env = c.n_env
        self.p = pmsm.params_from_si(si, n, **c.plant)
        self._r0, self._psi0 = self.p["r_s"].copy(), self.p["psi_p"].copy()
        self._r_abc_scale = np.ones((n, 3))
        self.v_dc = c.column("v_dc") if c.v_dc is not None else np.full(n, si["v_dc"])
        self.v_source = self.v_dc
        self.load, self.t_load = c.column("load_nm"), c.column("t_load_s")
        self.gain, self.offset = c.three("current_gain"), c.three("current_offset_a")
        self.noise_a, self.enc_offset, self.dead_time = c.column("current_noise_a"), c.column("encoder_offset_rad"), c.column("dead_time_s")
        self.x = (np.zeros(n), np.zeros(n), c.column("omega0_rad_s"), sensors.wrap(c.column("theta0_rad")))
        self.t_w = np.full(n, si["temp_ambient"])
        self.t_h = self.t_w.copy()
        self.k, self.t_s = 0, 0.0
        self.pending = np.full((n, 3), 0.5)  # zero voltage
        self._raw_pending = (np.zeros(n), np.zeros(n))
        self.enabled = np.ones(n, dtype=bool)
        self.faults = FaultBank(c.faults, n)
        self.nominal_torque = _mtpa_torque(si, si["i_max"])
        self.open_active = np.zeros(n, dtype=bool)
        self.frozen_encoder = np.zeros(n, dtype=bool)
        self._u_applied = np.zeros((n, 2))
        self._i_abc = np.zeros((n, 3))
        seeds = c.seeds if c.seeds is not None else [(seed, i) for i in range(n)]
        self._rng = [np.random.default_rng([*np.atleast_1d(s), 1]) for s in seeds]
        self._noise, self._noise_at = None, _NOISE_BLOCK
        self._thermal = None
        self._gains = None
        self._theta_hat = self._encoder()
        self._omega_e_hat = self.x[2] * self.p["pole_pairs"]
        self._gains_dt = None
        if self.opt.thermal:
            self._apply_temperature()
        return self._output(first=True)

    # ------------------------------------------------------------------ step
    def step(self, u_ab_v, dt_s: float = PERIOD_S) -> TwinOutput:
        """Advance one control period with a stator-frame voltage command ``(u_alpha, u_beta)`` in V.
        With ``hold="dq"`` the command is ``(u_d, u_q)`` and acts without modulator."""
        u = tuple(np.broadcast_to(np.asarray(v, dtype=float), (self.n_env,)) for v in u_ab_v)
        if self.opt.hold == "dq" or not self.opt.limit:
            if self.opt.delay:
                u, self._raw_pending = self._raw_pending, u
            return self._advance(u, dt_s)
        v_dc = self._last.v_dc_v if self.opt.sensor_errors else self.v_dc
        return self.step_duty(np.stack(inverter.svpwm(*inverter.limit_circular(*u, v_dc), v_dc), -1), None, dt_s)

    def step_duty(self, duty, enable=None, dt_s: float = PERIOD_S) -> TwinOutput:
        """The same with the duties a firmware computed, shape (n, 3), and its gate enable. Disabling
        acts at once: a trip does not wait for the next period."""
        duty = np.clip(np.asarray(duty, dtype=float), 0.0, 1.0)
        acting, self.pending = (self.pending, duty) if self.opt.delay else (duty, duty)
        if enable is not None:
            self.enabled = np.asarray(enable).astype(bool)
        return self._advance(inverter.duties_to_ab(tuple(acting.T), self.v_dc), dt_s)

    def _advance(self, u, dt_s):
        p, fb = self.p, self.faults
        p["t_load_nm"] = np.where(self.t_s >= self.t_load - 1e-12, self.load, 0.0)
        if fb.any:
            self._apply_parametric_faults()
        if self.opt.dead_time and self.opt.hold == "ab":
            a, b = pmsm.dq_to_ab(self.x[0], self.x[1], self.x[3])
            e = inverter.dead_time_error_ab(a, b, self.v_dc, self.dead_time, dt_s)
            u = (u[0] + e[0], u[1] + e[1])
        off = ~self.enabled
        if off.any():
            u = self._freewheel(u, off, dt_s)
        x0 = self.x
        x = pmsm.rk4_step(x0, u, p, dt_s, hold=self.opt.hold, substeps=self.opt.substeps)
        if off.any():
            x = self._block(x, off)
        if fb.present["open_phase"] or fb.present["resistance_asymmetry"]:
            x = self._abc_groups(x0, x, u, dt_s)
        self.x = (x[0], x[1], x[2], sensors.wrap(x[3] / p["pole_pairs"]) * p["pole_pairs"])
        self._u_applied = np.stack(u, -1)
        if self.opt.bus == "one_quadrant":
            self._charge_bus(x0, x, u, dt_s)
        self.k += 1
        self.t_s = self.k * dt_s
        if self.opt.thermal:
            if self._thermal is None or self._thermal.dt_s != dt_s:
                self._thermal = thermal.ThermalModel(self.si, dt_s)
            i2 = x[0] ** 2 + x[1] ** 2
            self.t_w, self.t_h = self._thermal.step(self.t_w, self.t_h, 1.5 * p["r_s"] * i2)
            self._apply_temperature()
        return self._output(dt_s=dt_s)

    # ------------------------------------------------------------------ pieces
    def _charge_bus(self, x0, x, u, dt_s):
        """Energy balance of the capacitor over one period. The inverter has no losses, so all the electrical
        energy the motor returns arrives; the source keeps the bus from falling below its own voltage."""
        if self.opt.hold == "ab":
            (a0, b0), (a1, b1) = pmsm.dq_to_ab(*x0[:2], x0[3]), pmsm.dq_to_ab(*x[:2], x[3])
        else:
            (a0, b0), (a1, b1) = x0[:2], x[:2]
        energy = 0.75 * (u[0] * (a0 + a1) + u[1] * (b0 + b1)) * dt_s
        self.v_dc = np.sqrt(np.maximum(self.v_dc**2 - 2.0 * energy / self.opt.bus_capacitance_f, self.v_source**2))

    def _apply_temperature(self):
        demag = np.where(self.faults.on("demagnetization", self.t_s), self.faults.severity, 1.0) if self.faults.present["demagnetization"] else 1.0
        self.p["r_s"] = self._r0 * thermal.r_s_scale(self.t_w, self.si)
        self.p["psi_p"] = self._psi0 * thermal.psi_p_scale(self.t_h, self.si) * demag

    def _apply_parametric_faults(self):
        fb = self.faults
        if fb.present["demagnetization"] and not self.opt.thermal:
            self.p["psi_p"] = self._psi0 * np.where(fb.on("demagnetization", self.t_s), fb.severity, 1.0)
        if fb.present["mechanical_ripple"]:
            self.p["ripple_nm"] = np.where(fb.on("mechanical_ripple", self.t_s), fb.severity * self.nominal_torque, 0.0)

    def _freewheel(self, u, off, dt_s):
        """Gates off: the diodes oppose the phase currents with V_dc/2 (simplified model)."""
        i = np.stack(pmsm.ab_to_abc(*pmsm.dq_to_ab(self.x[0], self.x[1], self.x[3])), -1)
        ua, ub = pmsm.abc_to_ab(*(-0.5 * self.v_dc[:, None] * np.sign(np.where(np.abs(i) > 1e-9, i, 0.0))).T)
        self._i_before = i
        return np.where(off, ua, u[0]), np.where(off, ub, u[1])

    def _block(self, x, off):
        """Once the freewheeling current has reversed, it stays at zero while the back-EMF is under V_dc."""
        i = np.stack(pmsm.ab_to_abc(*pmsm.dq_to_ab(x[0], x[1], x[3])), -1)
        emf_ll = np.sqrt(3.0) * self.p["psi_p"] * self.p["pole_pairs"] * np.abs(x[2])
        largest = np.abs(self._i_before).argmax(1)
        rows = np.arange(self.n_env)
        done = off & (emf_ll < self.v_dc) & ((i[rows, largest] * self._i_before[rows, largest] <= 0) | (np.abs(self._i_before).max(1) < 1.0))
        return np.where(done, 0.0, x[0]), np.where(done, 0.0, x[1]), x[2], x[3]

    def _abc_groups(self, x0, x, u, dt_s):
        fb = self.faults
        x = [v.copy() for v in x]
        waiting = fb.on("open_phase", self.t_s) & ~self.open_active
        if waiting.any():
            rows = np.flatnonzero(waiting)
            before = self._i_abc[rows, fb.phase[rows]]
            after = np.stack(pmsm.ab_to_abc(*pmsm.dq_to_ab(x[0][rows], x[1][rows], x[3][rows])), -1)[np.arange(len(rows)), fb.phase[rows]]
            crossed = (before * after <= 0) | (self.t_s - fb.t_on[rows] >= OPEN_PHASE_FORCE_S)
            self.open_active[rows[crossed]] = True
        r_abc = self.p["r_s"][:, None] * np.ones(3)
        asym = fb.on("resistance_asymmetry", self.t_s)
        r_abc[asym, fb.phase[asym]] *= 1.0 + fb.severity[asym]
        groups = [(k, np.flatnonzero(self.open_active & (fb.phase == k))) for k in range(3)] + [(None, np.flatnonzero(asym))]
        for phase, rows in groups:
            if len(rows):
                y, _ = pmsm_abc.step((x0[0][rows], x0[1][rows]), x0[2][rows], x0[3][rows], (u[0][rows], u[1][rows]),
                                     {k: v[rows] for k, v in self.p.items()}, r_abc[rows], dt_s, phase, self.opt.substeps)
                for a, b in zip(x, y):
                    a[rows] = b
        return tuple(x)

    def _encoder(self):
        """Measured electrical angle: offset, then quantization of the mechanical turn."""
        theta = self.x[3]
        if self.faults.present["encoder_offset"]:
            theta = theta + np.where(self.faults.on("encoder_offset", self.t_s), np.deg2rad(self.faults.severity), 0.0)
        if not self.opt.sensor_errors:
            return sensors.wrap(theta)
        theta = theta + self.enc_offset
        if self.sensor.quantize and self.sensor.encoder_counts is not None:
            theta = sensors.quantize(theta, sensors.TWO_PI * self.p["pole_pairs"] / self.sensor.encoder_counts)
        return sensors.wrap(theta)

    def _noise_sample(self):
        if self._noise_at == _NOISE_BLOCK:
            self._noise = np.stack([g.standard_normal((_NOISE_BLOCK, 3)) for g in self._rng], 1)
            self._noise_at = 0
        self._noise_at += 1
        return self._noise[self._noise_at - 1]

    def _output(self, first: bool = False, dt_s: float = PERIOD_S) -> TwinOutput:
        x, s, fb = self.x, self.sensor, self.faults
        i_true = np.stack(pmsm.ab_to_abc(*pmsm.dq_to_ab(x[0], x[1], x[3])), -1)
        self._i_abc = i_true
        gain, offset = 1.0, 0.0
        if self.opt.sensor_errors:
            gain, offset = 1.0 + self.gain, self.offset
        for kind in ("current_gain", "current_offset"):
            if fb.present[kind]:
                add = np.zeros((self.n_env, 3))
                rows = np.flatnonzero(fb.on(kind, self.t_s))
                add[rows, fb.phase[rows]] = fb.severity[rows] * (1.0 if kind == "current_gain" else s.current_full_scale_a)
                if kind == "current_gain":
                    gain = gain + add
                else:
                    offset = offset + add
        i_meas, v_meas, temp = i_true * gain + offset, self.v_dc, self.t_w
        if self.opt.sensor_errors:
            i_meas = i_meas + self.noise_a[:, None] * self._noise_sample()
            if s.quantize:
                i_meas = sensors.adc(i_meas, s.current_full_scale_a, s.adc_bits)
                v_meas = sensors.quantize(v_meas, s.vdc_full_scale_v / 2**s.adc_bits)
                temp = sensors.quantize(temp, s.temp_resolution_c)
        theta = self._encoder()
        if self.frozen_encoder.any() and not first:
            theta = np.where(self.frozen_encoder, self._last.theta_e_rad, theta)
        if self.opt.sensor_errors:
            if self._gains_dt != dt_s:
                self._gains, self._gains_dt = sensors.observer_gains(s.speed_bandwidth_rad_s, dt_s), dt_s
            if not first:
                self._theta_hat, self._omega_e_hat = sensors.observer_step(self._theta_hat, self._omega_e_hat, theta, self._gains, dt_s)
            omega = self._omega_e_hat / self.p["pole_pairs"]
        else:
            omega = x[2].copy()
        self._last = Measured(self.t_s, i_meas, theta, omega, v_meas, temp)
        true = TrueState(self.t_s, x[0], x[1], x[2], x[3], pmsm.torque_nm(x[0], x[1], self.p), i_true, self.t_w, self.t_h, self._u_applied, self.v_dc)
        return TwinOutput(self._last, true)


def _mtpa_torque(si: dict, i_s: float) -> float:
    from driveflow.twin.control.mtpa import mtpa_id_iq

    i_d, i_q = mtpa_id_iq(i_s, si)
    return float(pmsm.torque_nm(i_d, i_q, si))
