"""What the firmware sees: phase currents and bus voltage through a 12-bit ADC, the angle through a
quantized encoder, and the speed through a tracking observer on that angle.

The observer is the one the C core runs (``spade_speed_est_step``): a type-2 loop on the electrical
angle error. A real encoder gives an angle, not a speed."""

from __future__ import annotations

import dataclasses

import numpy as np

TWO_PI = 2.0 * np.pi


@dataclasses.dataclass(frozen=True)
class SensorConfig:
    """``assumed``: the bench has no sensors yet. The current full scale is the round's (500 A)."""

    adc_bits: int = 12
    current_full_scale_a: float = 500.0
    vdc_full_scale_v: float = 500.0
    #: per mechanical turn, after quadrature (4096 lines). ``None``: the angle is not quantized
    encoder_counts: int | None = 16384
    speed_bandwidth_rad_s: float = 1500.0  # natural frequency of the tracking observer
    temp_resolution_c: float = 0.5
    quantize: bool = True

    def __post_init__(self):
        if self.encoder_counts is not None and (isinstance(self.encoder_counts, bool) or not isinstance(self.encoder_counts, int) or self.encoder_counts < 4):
            raise ValueError(f"the encoder counts per turn must be a whole number of at least 4, or None, got {self.encoder_counts!r}")


def quantize(x, step):
    return np.round(x / step) * step


def wrap(theta):
    """To [-pi, pi)."""
    return theta - TWO_PI * np.floor((theta + np.pi) / TWO_PI)


def adc(x, full_scale, bits):
    """Bipolar ADC: ±full_scale over 2^bits codes, saturating."""
    step = 2.0 * full_scale / 2**bits
    return np.clip(quantize(x, step), -full_scale, full_scale - step)


def observer_gains(bandwidth_rad_s: float, period_s: float):
    """Critically damped type-2 loop: (kp·T, ki·T)."""
    return 2.0 * bandwidth_rad_s * period_s, bandwidth_rad_s**2 * period_s


def observer_step(theta_hat, omega_e_hat, theta_meas, gains, period_s):
    """Returns the updated (angle, electrical speed). The angle estimate only feeds the observer."""
    err = wrap(theta_meas - theta_hat)
    omega_e = omega_e_hat + gains[1] * err
    theta = wrap(theta_hat + gains[0] * err + omega_e * period_s)
    return theta, omega_e
