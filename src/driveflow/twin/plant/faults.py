"""Declarative fault injection: kind, onset time, severity and phase or sensor.

Severities are relative to that same machine (docs/audit/motor_twin/criteria.md section 4). The
amplitudes of ``demagnetization`` and ``mechanical_ripple`` are **synthetic-only, uncalibrated
amplitude**: no reference data exists for them in SPADE."""

from __future__ import annotations

import dataclasses

import numpy as np

SYNTHETIC_LABEL = "synthetic-only, uncalibrated amplitude"
#: kind -> (what the severity means, needs a phase or sensor index, synthetic-only)
KINDS = {
    "open_phase": ("total; the severity is not used", True, False),
    "resistance_asymmetry": ("fraction added to the resistance of one phase", True, False),
    "demagnetization": ("scale of psi_p", False, True),
    "mechanical_ripple": ("torque amplitude at 1x mechanical, fraction of the nominal torque", False, True),
    "current_gain": ("fraction added to the gain of one current sensor", True, False),
    "current_offset": ("offset of one current sensor, fraction of full scale", True, False),
    "encoder_offset": ("electrical degrees added to the measured angle", False, False),
}


@dataclasses.dataclass(frozen=True)
class Fault:
    kind: str
    t_on_s: float
    severity: float = 1.0
    phase: int = 0

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"unknown fault {self.kind!r}; one of {sorted(KINDS)}")
        if self.phase not in (0, 1, 2):
            raise ValueError(f"phase must be 0, 1 or 2, got {self.phase!r}")
        if not np.isfinite(self.t_on_s) or not np.isfinite(self.severity):
            raise ValueError("onset and severity must be finite")


class FaultBank:
    """The faults of a batch as arrays; ``active(t)`` is evaluated once per control period."""

    def __init__(self, faults, n_env: int):
        faults = list(faults) if faults is not None else [None] * n_env
        if len(faults) != n_env:
            raise ValueError(f"{len(faults)} faults for {n_env} motors")
        self.faults = faults
        self.any = any(f is not None for f in faults)
        self.t_on = np.array([f.t_on_s if f else np.inf for f in faults])
        self.severity = np.array([f.severity if f else 0.0 for f in faults])
        self.phase = np.array([f.phase if f else 0 for f in faults])
        self.masks = {k: np.array([bool(f) and f.kind == k for f in faults]) for k in KINDS}
        self.present = {k: bool(m.any()) for k, m in self.masks.items()}

    def on(self, kind: str, t_s: float):
        return self.masks[kind] & (t_s >= self.t_on - 1e-12)
