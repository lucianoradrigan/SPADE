"""Domain randomization: one seed is one condition, drawn as pre-registered in
``configs/motor_twin/randomization.yaml`` and ``docs/audit/motor_twin/criteria.md``."""

from __future__ import annotations

import functools
from pathlib import Path

import numpy as np
import yaml

from driveflow.twin.control.mtpa import mtpa_id_iq
from driveflow.twin.envelope import mtpa_envelope
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.faults import KINDS, Fault
from driveflow.twin.plant.twin_plant import Conditions
from driveflow.twin.profile import REPO_ROOT, MotorProfile

CONFIG = REPO_ROOT / "configs" / "motor_twin" / "randomization.yaml"
#: the fault enters at this time, after the machine has settled; the episode lasts twice as long
FAULT_ONSET_S = 0.8
MAX_DRAWS = 1000


@functools.lru_cache(maxsize=4)
def config(path: str | None = None) -> dict:
    return yaml.safe_load(Path(path or CONFIG).read_text(encoding="utf-8"))


def partition_seeds(partition: str, cfg: dict | None = None) -> range:
    p = (cfg or config())["partitions"][partition]
    lo, hi = p["seeds"]
    return range(lo, hi + 1) if "conditions" not in p else range(lo, lo + p["conditions"])


def _draw(rng, cfg, si) -> dict:
    r = cfg["ranges"]
    scale = lambda k: rng.uniform(*r[k]["scale"])
    value = lambda k, size=None: rng.uniform(*r[k]["value"], size=size)
    j_nominal = r["inertia"]["nominal_rotor_kg_m2"] + r["inertia"]["nominal_load_kg_m2"]
    d = {"l_d": si["l_d"] * scale("l_d"), "l_q": si["l_q"] * scale("l_q"), "r_s": si["r_s"] * scale("r_s"), "psi_p": si["psi_p"] * scale("psi_p"),
         "j": j_nominal * scale("inertia"), "v_dc": si["v_dc"] * scale("v_dc"), "noise": value("current_noise_a_rms"),
         "offset": value("current_offset_frac_fs", 3) * r["current_offset_frac_fs"]["full_scale_a"], "gain": value("current_gain_error", 3),
         "enc": np.deg2rad(value("encoder_offset_deg_e")), "dead": value("dead_time_us") * 1e-6, "omega": value("omega_ref_rad_s"),
         "load": value("load_frac_of_mtpa_torque") * float(pmsm.torque_nm(*mtpa_id_iq(cfg["controller"]["i_max_a"], si), si))}
    return d


def _envelope(d, si, cfg):
    p = {"l_d": d["l_d"], "l_q": d["l_q"], "r_s": d["r_s"], "psi_p": d["psi_p"], "pole_pairs": si["pole_pairs"]}
    t, _ = mtpa_envelope(p, d["omega"], cfg["controller"]["i_max_a"], cfg["feasibility"]["voltage_margin"] * d["v_dc"] / np.sqrt(3.0))
    return float(t)


def sample(seed: int, si: dict, cfg: dict) -> dict:
    """One feasible condition. ``discarded`` counts the infeasible draws before it."""
    rng = np.random.default_rng([seed, 0])
    for discarded in range(MAX_DRAWS):
        d = _draw(rng, cfg, si)
        d["t_env"] = _envelope(d, si, cfg)
        friction = si["b_viscous"] * d["omega"]
        if d["load"] + friction <= cfg["feasibility"]["torque_margin"] * d["t_env"]:
            break
    else:
        raise RuntimeError(f"seed {seed}: no feasible condition in {MAX_DRAWS} draws")
    e = cfg["episode"]
    d["t_load"] = e["accel_factor"] * d["j"] * d["omega"] / d["t_env"] + e["accel_extra_s"]
    d["duration"] = d["t_load"] + e["after_load_s"] + e["after_load_factor"] * d["j"] * d["omega"] / (d["t_env"] - d["load"])
    d.update(seed=seed, discarded=discarded, theta0=rng.uniform(-np.pi, np.pi))
    return d


def to_conditions(rows: list[dict], faults=None) -> Conditions:
    col = lambda k: np.array([r[k] for r in rows])
    return Conditions(n_env=len(rows), plant={k: col(k) for k in ("l_d", "l_q", "r_s", "psi_p", "j")}, v_dc=col("v_dc"), current_noise_a=col("noise"), current_offset_a=col("offset"),
                      current_gain=col("gain"), encoder_offset_rad=col("enc"), dead_time_s=col("dead"), theta0_rad=col("theta0"), omega_ref_rad_s=col("omega"), load_nm=col("load"),
                      t_load_s=col("t_load"), duration_s=col("duration"), seeds=col("seed"), faults=faults)


def rows(partition: str, index=None, profile: MotorProfile | None = None, cfg: dict | None = None) -> list[dict]:
    cfg = cfg or config()
    si = (profile or MotorProfile.load(cfg["profile"])).si()
    seeds = partition_seeds(partition, cfg)
    return [sample(seeds[i], si, cfg) for i in (index if index is not None else range(len(seeds)))]


def conditions(partition: str, index=None, profile: MotorProfile | None = None, cfg: dict | None = None) -> Conditions:
    """The conditions ``index`` (default: all) of a partition."""
    return to_conditions(rows(partition, index, profile, cfg))


def fault_conditions(partition: str, index=None, profile: MotorProfile | None = None, cfg: dict | None = None) -> Conditions:
    """Fault episodes: constant operating point; every even condition is healthy, the odd ones cycle
    through the seven faults of the criteria. The load acts from the start of the settling phase."""
    cfg = cfg or config()
    si = (profile or MotorProfile.load(cfg["profile"])).si()
    seeds = partition_seeds(partition, cfg)
    kinds = sorted(KINDS)
    out, faults = [], []
    for i in index if index is not None else range(len(seeds)):
        d = sample(seeds[i], si, cfg)
        d.update(t_load=0.0, duration=2 * FAULT_ONSET_S)
        rng = np.random.default_rng([seeds[i], 2])
        kind = kinds[(i // 2) % len(kinds)] if i % 2 else None
        faults.append(Fault(kind, FAULT_ONSET_S, cfg["fault_severity"][kind]["severity"], int(rng.integers(3))) if kind else None)
        out.append(d)
    c = to_conditions(out, faults)
    c.omega0_rad_s = c.omega_ref_rad_s.copy()  # already turning: the detector is not about start-up
    return c
