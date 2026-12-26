"""Motor profile of the twin: parameters with unit, convention and source, validated and versioned.

A profile is a YAML or JSON file (``configs/motor_twin/profiles/``). Every parameter is
``{value, unit, convention, source, ...}``; ``source`` is one of ``datasheet``, ``measured``,
``derived`` or ``assumed``. Whatever convention the file uses, :meth:`MotorProfile.si` returns per-phase,
peak, SI values, which is what the plant and the controllers use.

``status: TEMPLATE`` marks a profile with empty values (the bench motor nobody has defined yet): it
loads, it cannot be simulated, and gate 4 rejects it.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path

import yaml

SCHEMA = "spade.motor_twin.profile/1"
REPO_ROOT = Path(__file__).resolve().parents[3]
PROFILE_DIR = REPO_ROOT / "configs" / "motor_twin" / "profiles"
SOURCES = ("datasheet", "measured", "derived", "assumed")
STATUSES = ("SIMULATED", "TEMPLATE", "BENCH")

#: name -> (SI unit, allowed conventions, low, high, electrical). The range catches unit mistakes
#: (mH written as H), it is not a design rule.
FIELDS = {
    "pole_pairs": ("1", ("count",), 1, 100, True),
    "r_s": ("ohm", ("per_phase", "line_to_line"), 1e-5, 1e3, True),
    "l_d": ("H", ("per_phase", "line_to_line"), 1e-7, 10.0, True),
    "l_q": ("H", ("per_phase", "line_to_line"), 1e-7, 10.0, True),
    "psi_p": ("Wb", ("phase_peak", "phase_rms", "ke_line_to_line_peak", "ke_line_to_line_rms"), 1e-6, 100.0, True),
    "j_rotor": ("kg*m^2", ("rotor",), 1e-9, 1e4, False),
    "j_load": ("kg*m^2", ("at_shaft",), 0.0, 1e4, False),
    "b_viscous": ("N*m*s/rad", ("at_shaft",), 0.0, 1e3, False),
    "v_dc": ("V", ("bus",), 1.0, 2000.0, True),
    "i_max": ("A", ("phase_peak", "phase_rms"), 1e-3, 1e4, True),
    "i_abs": ("A", ("phase_peak", "phase_rms"), 1e-3, 1e4, True),
    "omega_nominal": ("rad/s", ("mechanical",), 0.1, 1e4, True),
    "omega_max": ("rad/s", ("mechanical",), 0.1, 1e4, True),
    "temp_limit": ("degC", ("winding",), 40.0, 300.0, False),
    "temp_ambient": ("degC", ("ambient",), -50.0, 100.0, False),
    "temp_reference": ("degC", ("winding",), -50.0, 200.0, False),
    "alpha_copper": ("1/K", ("r_s(T)",), 0.0, 0.01, False),
    "alpha_magnet": ("1/K", ("psi_p(T)",), -0.01, 0.0, False),
    "r_th_wh": ("K/W", ("winding_to_housing",), 1e-6, 1e3, False),
    "r_th_ha": ("K/W", ("housing_to_ambient",), 1e-6, 1e3, False),
    "c_th_w": ("J/K", ("winding",), 1e-2, 1e8, False),
    "c_th_h": ("J/K", ("housing",), 1e-2, 1e8, False),
}
#: factor that takes a value from the file's convention to per-phase / peak
_FACTOR = {"line_to_line": 0.5, "phase_rms": math.sqrt(2.0)}


class ProfileError(ValueError):
    """The profile is incomplete or inconsistent; the message names the parameter."""


def to_phase_peak(name: str, value: float, convention: str, pole_pairs: float | None = None) -> float:
    """One value in per-phase, peak units. ``line_to_line`` assumes a star winding: the terminal
    measurement sees two phases in series. A back-EMF constant is per mechanical rad/s."""
    if convention.startswith("ke_line_to_line"):
        if not pole_pairs:
            raise ProfileError(f"{name}: a back-EMF constant needs pole_pairs")
        peak = value * (math.sqrt(2.0) if convention.endswith("rms") else 1.0)
        return peak / (math.sqrt(3.0) * pole_pairs)
    return value * _FACTOR.get(convention, 1.0)


class MotorProfile:
    def __init__(self, data: dict):
        self.data = copy.deepcopy(data)
        self._validate()

    # ---------------------------------------------------------------- loading and saving
    @classmethod
    def load(cls, name_or_path) -> "MotorProfile":
        path = Path(name_or_path)
        if not path.suffix:
            path = PROFILE_DIR / f"{path}.yaml"
        text = path.read_text(encoding="utf-8")
        return cls(json.loads(text) if path.suffix == ".json" else yaml.safe_load(text))

    def dump(self, path) -> Path:
        path = Path(path)
        text = json.dumps(self.data, indent=2, ensure_ascii=False) + "\n" if path.suffix == ".json" else yaml.safe_dump(self.data, sort_keys=False, allow_unicode=True)
        path.write_text(text, encoding="utf-8")
        return path

    @property
    def sha256(self) -> str:
        """Hash of the content, not of the file: the same profile in YAML and JSON gives the same."""
        return hashlib.sha256(json.dumps(self.data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()

    # ---------------------------------------------------------------- content
    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def status(self) -> str:
        return self.data["status"]

    @property
    def is_template(self) -> bool:
        return self.status == "TEMPLATE"

    @property
    def cycle(self) -> dict:
        return self.data.get("declared_cycle") or {}

    def missing(self) -> list[str]:
        params = self.data["parameters"]
        return [n for n in FIELDS if n not in params or params[n].get("value") is None]

    def assumed(self, electrical_only: bool = False) -> list[str]:
        return [n for n, e in self.data["parameters"].items() if e.get("source") == "assumed" and (FIELDS[n][4] or not electrical_only)]

    def si(self) -> dict:
        """Every parameter in SI, per phase, peak. Refuses an incomplete profile."""
        if self.missing():
            raise ProfileError(f"profile {self.id!r} ({self.status}) has no value for: {', '.join(self.missing())}")
        params = self.data["parameters"]
        pp = float(params["pole_pairs"]["value"])
        return {n: float(e["value"]) if n == "pole_pairs" else to_phase_peak(n, float(e["value"]), e["convention"], pp) for n, e in params.items()}

    def _validate(self) -> None:
        d = self.data
        if d.get("schema") != SCHEMA:
            raise ProfileError(f"schema must be {SCHEMA!r}, got {d.get('schema')!r}")
        if not isinstance(d.get("id"), str) or not d["id"]:
            raise ProfileError("the profile needs an id")
        if d.get("status") not in STATUSES:
            raise ProfileError(f"status must be one of {STATUSES}, got {d.get('status')!r}")
        if d.get("motor_type") != "pmsm":
            raise ProfileError(f"motor_type must be 'pmsm', got {d.get('motor_type')!r}")
        params = d.get("parameters")
        if not isinstance(params, dict):
            raise ProfileError("the profile needs a 'parameters' object")
        for name, e in params.items():
            if name not in FIELDS:
                raise ProfileError(f"unknown parameter {name!r}")
            unit, conventions, lo, hi, _ = FIELDS[name]
            if e.get("unit") != unit:
                raise ProfileError(f"{name}: unit must be {unit!r}, got {e.get('unit')!r}")
            value = e.get("value")
            if value is None:
                if not self.is_template:
                    raise ProfileError(f"{name}: empty value in a profile that is not a TEMPLATE")
                continue
            if e.get("convention") not in conventions:
                raise ProfileError(f"{name}: convention must be one of {conventions}, got {e.get('convention')!r}")
            if e.get("source") not in SOURCES:
                raise ProfileError(f"{name}: source must be one of {SOURCES}, got {e.get('source')!r}")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ProfileError(f"{name}: value must be a finite number, got {value!r}")
            if not lo <= value <= hi:
                raise ProfileError(f"{name}: {value:g} {unit} is outside [{lo:g}, {hi:g}]; check the unit")
        if not self.is_template:
            if self.missing():
                raise ProfileError(f"missing parameters: {', '.join(self.missing())}")
            si = self.si()
            if si["i_max"] > si["i_abs"]:
                raise ProfileError("i_max is above i_abs")
            if si["omega_nominal"] > si["omega_max"]:
                raise ProfileError("omega_nominal is above omega_max")
            if si["pole_pairs"] != int(si["pole_pairs"]):
                raise ProfileError("pole_pairs must be an integer")
