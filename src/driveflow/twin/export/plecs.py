"""PLECS side of a profile: a manifest template and a parameter file. **Not executed in PLECS.**

The experiment is an open-loop voltage step in the rotor frame, because a continuous-time tool and a
sampled one describe it the same way: no controller, no modulator, no hold to agree on."""

from __future__ import annotations

import dataclasses

import numpy as np
import yaml

from driveflow.twin.plant import pmsm

NOT_EXECUTED = "not executed in PLECS"
SAMPLE_S = 1e-4


@dataclasses.dataclass(frozen=True)
class VoltageStep:
    """Constant (u_d, u_q) from rest or from ``omega0``, with a constant load."""

    u_d_v: float = -4.0
    u_q_v: float = 12.0
    omega0_rad_s: float = 0.0
    load_nm: float = 0.0
    duration_s: float = 0.05


def manifest_yaml(profile) -> str:
    """Template for ``integrations/plecs`` with this motor's values as defaults."""
    si = profile.si()
    step = VoltageStep()
    var = lambda name, unit, d, lo, hi, text: {"name": name, "unit": unit, "default": float(d), "minimum": float(lo), "maximum": float(hi), "description": text}
    scaled = lambda name, unit, d, text: var(name, unit, d, 0.5 * d, 2.0 * d, text)
    data = {
        "manifest": {
            "model_vars": [scaled("Rs", "Ohm", si["r_s"], "stator resistance, per phase"), scaled("Ld", "H", si["l_d"], "d-axis inductance, per phase"), scaled("Lq", "H", si["l_q"], "q-axis inductance, per phase"),
                           scaled("PsiP", "Wb", si["psi_p"], "magnet flux linkage, phase peak"), scaled("J", "kg*m^2", si["j_rotor"] + si["j_load"], "total inertia at the shaft"),
                           var("B", "N*m*s/rad", si["b_viscous"], 0.0, 1.0, "viscous friction"), var("Ud", "V", step.u_d_v, -si["v_dc"], si["v_dc"], "d voltage, constant"),
                           var("Uq", "V", step.u_q_v, -si["v_dc"], si["v_dc"], "q voltage, constant"), var("W0", "rad/s", step.omega0_rad_s, 0.0, si["omega_max"], "initial mechanical speed"),
                           var("TL", "N*m", step.load_nm, -500.0, 500.0, "constant load torque")],
            "outputs": [{"name": "i_d_a", "unit": "A", "description": "outport 1: d current, amplitude-invariant transform"}, {"name": "i_q_a", "unit": "A", "description": "outport 2: q current"},
                        {"name": "omega_rad_s", "unit": "rad/s", "description": "outport 3: mechanical speed"}],
        },
        "kit": {"sweep": {"Uq": [6.0, 12.0, 2], "TL": [0.0, 10.0, 2]}, "fixed": {}, "derived": {}, "time_span_s": step.duration_s, "sample_s": SAMPLE_S, "time_limit_s": 120.0, "fit_surrogate": False},
    }
    head = (f"# EXAMPLE CONFIGURATION - NOT EXECUTED ({NOT_EXECUTED})\n# Written by driveflow.twin.export.plecs from the profile {profile.id!r} (sha256 {profile.sha256[:12]}). SPADE does not read the\n"
            "# blocks of a .plecs file: every name, unit and range is a declaration.\n#\n# Circuit expected: a PMSM (salient, sinusoidal back-EMF) fed OPEN LOOP by controlled voltage sources whose dq\n"
            "# voltage is constant (Ud, Uq rotated with the electrical angle), with three top-level outports in the order below.\n# Compare its result with the twin: python -m driveflow.twin compare-csv <file.csv>\n\n")
    return head + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=160)


def parameters_m(profile) -> str:
    """Initialization commands (Octave syntax) with the profile's per-phase, peak SI values."""
    si = profile.si()
    rows = [("Rs", si["r_s"], "Ohm, per phase"), ("Ld", si["l_d"], "H, per phase"), ("Lq", si["l_q"], "H, per phase"), ("PsiP", si["psi_p"], "Wb, phase peak"), ("p", si["pole_pairs"], "pole pairs"),
            ("J", si["j_rotor"] + si["j_load"], "kg*m^2, rotor + load"), ("B", si["b_viscous"], "N*m*s/rad"), ("Vdc", si["v_dc"], "V"), ("Imax", si["i_max"], "A, phase peak")]
    return (f"% Motor parameters for PLECS or Octave, written by SPADE from the profile '{profile.id}'.\n% STATUS: {NOT_EXECUTED}. SIMULATED motor. sha256 {profile.sha256}\n"
            + "".join(f"{n} = {v!r};  % {u}\n" for n, v, u in rows))


def twin_response(profile, step: VoltageStep, t_s) -> np.ndarray:
    """(i_d, i_q, omega) of the twin at the times ``t_s``, integrated finely (10 µs) with the dq hold."""
    t_s = np.asarray(t_s, dtype=float)
    dt = 1e-5
    n = int(np.ceil(t_s.max() / dt - 1e-9))
    p = pmsm.params_from_si(profile.si(), 1, t_load_nm=step.load_nm)
    x = (np.zeros(1), np.zeros(1), np.array([step.omega0_rad_s]), np.zeros(1))
    rows = [[0.0, 0.0, step.omega0_rad_s]]
    for _ in range(n):
        x = pmsm.rk4_step(x, (step.u_d_v, step.u_q_v), p, dt, hold="dq", substeps=1)
        rows.append([x[0][0], x[1][0], x[2][0]])
    grid = dt * np.arange(n + 1)
    return np.stack([np.interp(t_s, grid, c) for c in np.array(rows).T], -1)


COLUMNS = ("time_s", "i_d_a", "i_q_a", "omega_rad_s")


def compare_csv(path, profile, step: VoltageStep) -> dict:
    """NRMS of an external simulation against the twin. The file says nothing about where it comes from:
    the report repeats the ``# source:`` comment lines of the CSV, if any."""
    import pandas as pd

    text = open(path, encoding="utf-8").read()
    source = [ln[1:].strip() for ln in text.splitlines() if ln.startswith("#")]
    df = pd.read_csv(path, comment="#")
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"the CSV needs the columns {', '.join(COLUMNS)}; missing: {', '.join(missing)}")
    data = df[list(COLUMNS)].to_numpy(dtype=float)
    if len(data) < 2 or not np.isfinite(data).all() or (np.diff(data[:, 0]) <= 0).any() or data[0, 0] < 0:
        raise ValueError("the CSV needs at least two rows, finite numbers and an increasing time from 0")
    twin = twin_response(profile, step, data[:, 0])
    nrms = lambda e, r: float(np.sqrt(np.mean(np.sum(e**2, 1)) / max(np.mean(np.sum(r**2, 1)), 1e-300)))
    ext = data[:, 1:]
    return {"rows": len(data), "duration_s": float(data[-1, 0]), "nrms_current": nrms(ext[:, :2] - twin[:, :2], twin[:, :2]), "nrms_omega": nrms(ext[:, 2:] - twin[:, 2:], twin[:, 2:]),
            "declared_source": source or ["not declared in the file"], "experiment": dataclasses.asdict(step), "profile": profile.id, "profile_sha256": profile.sha256, "twin": "SIMULATED"}


def write_csv(path, profile, step: VoltageStep, source: str) -> None:
    """A CSV in the same format from the twin itself, always marked as simulated."""
    t = SAMPLE_S * np.arange(int(round(step.duration_s / SAMPLE_S)) + 1)
    rows = np.column_stack([t, twin_response(profile, step, t)])
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# source: {source} (SIMULATED)\n" + ",".join(COLUMNS) + "\n")
        f.writelines(",".join(repr(float(v)) for v in r) + "\n" for r in rows)
