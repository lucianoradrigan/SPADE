"""Measurements of one artifact that the gate reads: parity (C1, C2), static review (M1), trips (S1).

Every result is written to ``<artifact>/evidence/<name>.json`` with the artifact's id and the hash of
the C sources. Evidence of another artifact, or of other sources, does not count. SIMULATED."""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.control.foc import FocController, FocParams
from driveflow.twin.control.residual import ResidualPolicy
from driveflow.twin.export import artifact as art_mod
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.sensors import SensorConfig
from driveflow.twin.plant.twin_plant import PERIOD_S, Measured, TwinOptions, TwinPlant

BANNED = {"malloc", "calloc", "realloc", "free", "printf", "puts", "sprintf", "fprintf"}
class CoreTripped(RuntimeError):
    """The protections of the core acted on a machine that is healthy: this controller has no parity to report."""


C_CONDITIONS = 20          # criteria.md, section 5: seeds 20000-20019
#: C2 since 2026-12-27 (criteria.md, section 5.5): RMSE of i_q in % of I_max and of the speed in % of nominal, with an
#: encoder that is not quantized
C2_LIMITS_PCT = (0.1, 0.1)
C2_ENCODER = "not quantized"


def controller_sha256(values: dict) -> str:
    """Identity of a controller: every number of ``spade_params_t`` except the protection limits."""
    v = {k: x for k, x in values.items() if k != "limits"}
    return art_mod.sha256(json.dumps(v, sort_keys=True).encode())


def reference(values: dict) -> tuple[FocParams, ResidualPolicy | None]:
    """The float64 Python controller of an artifact's numbers."""
    ts, div = values["period_s"], values["speed_divider"]
    i_max = float(np.hypot(values["table_d"][-1], values["table_q"][-1]))
    foc = FocParams(pole_pairs=values["pole_pairs"], r_s=float("nan"), l_d=values["l_d"], l_q=values["l_q"], psi_p=values["psi_p"], kp_d=values["kp_d"], kp_q=values["kp_q"], ki_d=values["ki_d_ts"] / ts, ki_q=values["ki_q_ts"] / ts,
                    kp_w=values["kp_w"], ki_w=values["ki_w_ts"] / (ts * div), i_max=i_max, t_max=values["t_max"], accel_max=values["w_ref_step"] / (ts * div), comp_periods=values["comp_s"] / ts,
                    speed_divider=div, period_s=ts, table_d=tuple(values["table_d"]), table_q=tuple(values["table_q"]),
                    v_brake_lo=values["limits"]["v_brake_lo"], v_brake_hi=values["limits"]["v_brake_hi"])
    if not values["net_layers"]:
        return foc, None
    layers, n, w, b = [], 6, 0, 0
    for units in values["net_width"][: values["net_layers"]]:
        layers.append((np.reshape(values["net_w"][w: w + n * units], (n, units)), np.array(values["net_b"][b: b + units])))
        w, b, n = w + n * units, b + units, units
    return foc, ResidualPolicy(layers, np.array(values["net_in_scale"]), values["net_limit"])


# ------------------------------------------------------------------------------ parity
def record(profile, conditions, steps: int, foc: FocParams, residual=None) -> np.ndarray:
    """Measured sequence (steps, n) of a Python closed loop, already rounded to float32."""
    plant, ctrl = TwinPlant(), FocController(foc, conditions.n_env, residual)
    out, rows = plant.reset(profile, conditions), []
    for _ in range(steps):
        rows.append(cbridge.pack_measured(out.measured))
        out = plant.step(ctrl.step(out.measured, conditions.omega_ref_rad_s))
    return np.array(rows)


def open_loop_error(meas, omega_ref, values: dict, foc: FocParams, residual=None) -> np.ndarray:
    """C1: both controllers over the same float32 inputs; worst voltage error of each motor in units of
    V_dc/sqrt(3)."""
    steps, n = meas.shape
    ctrl, core = FocController(foc, n, residual), cbridge.CoreBatch(values, n)
    refs, worst = np.float32(omega_ref).astype(np.float64), np.zeros(n)
    for k in range(steps):
        r = meas[k]
        m = Measured(k * PERIOD_S, np.stack([r["i_a"], r["i_b"], r["i_c"]], -1).astype(np.float64), *(r[f].astype(np.float64) for f in ("theta_e", "omega_m", "v_dc", "temp_c")))
        ua, ub = ctrl.step(m, refs)
        duty, enable = core.step_packed(r, refs)
        ca, cb = pmsm.abc_to_ab(*(duty.T * m.v_dc_v))
        if not (enable & cbridge.OUT_VALID).all():
            raise CoreTripped(f"the core tripped during a healthy replay: {[cbridge.trip_names(t) for t in core.field('trips')]}")
        worst = np.maximum(worst, np.hypot(ca - ua, cb - ub) / (m.v_dc_v / np.sqrt(3.0)))
    return worst


def closed_loop(profile, conditions, steps: int, ctrl, sensor: SensorConfig | None = None) -> np.ndarray:
    """(steps, n, (i_q, omega)) with a ``FocController`` or a ``CoreBatch``."""
    plant = TwinPlant(sensor=sensor)
    out, rows = plant.reset(profile, conditions), []
    for _ in range(steps):
        if isinstance(ctrl, cbridge.CoreBatch):
            duty, enable = ctrl.step(out.measured, conditions.omega_ref_rad_s)
            out = plant.step_duty(duty, (enable & cbridge.OUT_VALID) > 0)
        else:
            out = plant.step(ctrl.step(out.measured, conditions.omega_ref_rad_s))
        rows.append(np.stack([out.true.i_q_a, out.true.omega_rad_s], -1))
    return np.array(rows)


def parity(profile, values: dict, index=range(C_CONDITIONS), max_steps: int | None = None, partition: str = "validation") -> dict:
    """Criteria C1 and C2. ``C2_quantized`` is the same comparison with the quantized encoder: it has no limit."""
    foc, residual = reference(values)
    c = randomize.conditions(partition, index)
    steps = int(np.ceil(c.duration_s / PERIOD_S).max()) if max_steps is None else max_steps
    per = open_loop_error(record(profile, c, steps, foc, residual), c.omega_ref_rad_s, values, foc, residual)
    return {"C1": {"value": float(per.max()), "per_condition": per.tolist(), "steps": int(steps * c.n_env)},
            "C2": loop_difference(profile, values, c, steps, None), "C2_quantized": loop_difference(profile, values, c, steps, SensorConfig().encoder_counts), "conditions": c.n_env}


def loop_difference(profile, values: dict, c, steps: int, encoder_counts: int | None, core_values: dict | None = None) -> dict:
    """Largest RMSE over the conditions between the closed loop of the Python controller and that of the C core, each
    with its own twin. ``core_values`` gives the core other numbers, to see what a defect does to the result."""
    si, (foc, residual) = profile.si(), reference(values)
    sensor, last = SensorConfig(encoder_counts=encoder_counts), np.minimum(np.ceil(c.duration_s / PERIOD_S).astype(int), steps)
    a = closed_loop(profile, c, steps, FocController(foc, c.n_env, residual), sensor)
    b = closed_loop(profile, c, steps, cbridge.CoreBatch(core_values or values, c.n_env), sensor)
    rmse = np.array([np.sqrt(np.mean((a[: last[k], k] - b[: last[k], k]) ** 2, axis=0)) for k in range(c.n_env)])
    return {"i_q_rmse_pct_of_i_max": float(100 * rmse[:, 0].max() / si["i_max"]), "omega_rmse_pct_of_nominal": float(100 * rmse[:, 1].max() / si["omega_nominal"]),
            "encoder": C2_ENCODER if encoder_counts is None else f"{encoder_counts} counts per turn"}


def braking_parity(profile, values: dict, index=range(C_CONDITIONS), steps: int = 6000, capacitance_f: float = 5e-3) -> dict:
    """C1 where the voltage limit acts (B3): motors that brake to zero on a one-quadrant bus, recorded with the
    Python controller. The recorded bus is held under the trip limit: here the protections are not judged."""
    from driveflow.twin.gate import braking

    foc, residual = reference(values)
    c = braking.running("validation", index, load=False)
    plant, ctrl = TwinPlant(TwinOptions(bus="one_quadrant", bus_capacitance_f=capacitance_f)), FocController(foc, c.n_env, residual)
    out, rows, limited = plant.reset(profile, c), [], 0
    for _ in range(steps):
        rows.append(cbridge.pack_measured(out.measured))
        rows[-1]["v_dc"] = np.minimum(rows[-1]["v_dc"], np.float32(values["limits"]["v_dc_max"] - 1.0))
        out = plant.step(ctrl.step(out.measured, 0.0))
        limited += int((ctrl.braking(ctrl.torque_ref, out.measured.omega_rad_s, out.measured.v_dc_v) != ctrl.torque_ref).sum())
    per = open_loop_error(np.array(rows), np.zeros(c.n_env), values, foc, residual)
    return {"value": float(per.max()), "per_condition": per.tolist(), "steps": steps * c.n_env, "limited_steps": limited, "capacitance_f": capacitance_f}


# ------------------------------------------------------------------------------ static review
def static_review() -> dict:
    """nm, stack usage and sizes of the control objects, built with the firmware flags."""
    with tempfile.TemporaryDirectory() as d:
        out = {}
        for src in (*cbridge.CORE_SOURCES, *cbridge.NN_SOURCES):
            obj = Path(d) / (src.stem + ".o")
            subprocess.run(["gcc", *cbridge.STRICT, "-O2", "-fstack-usage", f"-I{cbridge.CSRC}", f"-I{cbridge.KIT}", "-c", str(src), "-o", str(obj)], check=True, cwd=d, capture_output=True)
            undefined = sorted(re.findall(r" U (\S+)", subprocess.run(["nm", str(obj)], capture_output=True, text=True, check=True).stdout))
            sizes = subprocess.run(["size", str(obj)], capture_output=True, text=True, check=True).stdout.splitlines()[1].split()[:3]
            stack = {ln.split("\t")[0].rsplit(":", 1)[1]: int(ln.split("\t")[1]) for ln in obj.with_suffix(".su").read_text(encoding="utf-8").splitlines()}
            out[src.name] = {"undefined": undefined, "text": int(sizes[0]), "data": int(sizes[1]), "bss": int(sizes[2]), "largest_frame_bytes": max(stack.values()), "frames": stack}
    out["recursion"] = recursion()
    out["forbidden"] = sorted(BANNED & {u for v in out.values() if isinstance(v, dict) for u in v["undefined"]})
    return out


def recursion() -> list[str]:
    """Cycles in the call graph of the core sources (static analysis of the text)."""
    calls = {}
    for src in (*cbridge.CORE_SOURCES, *cbridge.NN_SOURCES):
        text = re.sub(r"/\*.*?\*/", "", src.read_text(encoding="utf-8"), flags=re.S)
        for m in re.finditer(r"^(?:static )?[\w ]+?\**(\w+)\([^;{]*\)\s*\{(.*?)^\}", text, flags=re.S | re.M):
            calls[m.group(1)] = set(re.findall(r"\b(\w+)\s*\(", m.group(2)))
    reaches = lambda goal, g, seen: any(h == goal or (h in calls and h not in seen and reaches(goal, h, seen | {h})) for h in calls[g])
    return sorted(f for f in calls if reaches(f, f, {f}))


# ------------------------------------------------------------------------------ files
def write(art: dict, name: str, data: dict, command: str) -> Path:
    folder = art["folder"] / "evidence"
    folder.mkdir(exist_ok=True)
    head = {"evidence": name, "label": "SIMULATED", "artifact": art["manifest"]["id"], "controller_sha256": controller_sha256(art["controller"]), "core_sha256": art_mod.core_sha256(),
            "commit": art_mod._commit(), "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "command": command}
    path = folder / f"{name}.json"
    path.write_text(json.dumps({**head, **data}, indent=1, default=lambda v: v.item() if getattr(v, "ndim", 1) == 0 else v.tolist()) + "\n", encoding="utf-8", newline="\n")
    return path


def read(art: dict, name: str) -> tuple[dict | None, str]:
    """(evidence, reason). ``None`` when it is missing or belongs to another artifact or other sources."""
    path = art["folder"] / "evidence" / f"{name}.json"
    if not path.is_file():
        return None, "no evidence file"
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None, "the evidence file cannot be read"
    if d.get("artifact") != art["manifest"]["id"] or d.get("controller_sha256") != controller_sha256(art["controller"]):
        return None, "the evidence belongs to another artifact"
    if d.get("core_sha256") != art_mod.core_sha256():
        return None, "the C sources changed after this evidence"
    return d, ""


def measure_parity(folder) -> Path:
    art = art_mod.load(folder)
    return write(art, "parity", {**parity(art["profile"], art["controller"]), "static": static_review()}, "python -m driveflow.twin gate --measure")


def measure_trips(folder, n: int = 20) -> Path:
    from driveflow.twin.gate import injections as inj

    art = art_mod.load(folder)
    return write(art, "trips", {"injections": [inj.inject(art, k, n) for k in inj.INJECTIONS]}, "python -m driveflow.twin gate --measure")


def measure_false_trips(folder, index=None) -> Path:
    from driveflow.twin.gate import injections as inj

    art = art_mod.load(folder)
    return write(art, "false_trips", inj.false_trips(art, index), "python -m driveflow.twin gate --measure")


def measure_braking(folder, index=None) -> Path:
    from driveflow.twin.gate import braking

    art = art_mod.load(folder)
    data = braking.measure(art["profile"], art["controller"], index) | {"C1_braking": braking_parity(art["profile"], art["controller"])}
    return write(art, "braking", data, "python -m driveflow.twin gate --measure")


def measure(folder) -> list[Path]:
    """Every measurement of an artifact, two processes at a time."""
    import concurrent.futures as cf

    with cf.ProcessPoolExecutor(2) as pool:
        done = [f.result() for f in [pool.submit(g, folder) for g in (measure_false_trips, measure_trips, measure_parity)]]
    return [*done, measure_sil(folder), measure_braking(folder)]


# ------------------------------------------------------------------------------ software in the loop
def _sil_job(args) -> dict:
    """One motor, one topology. The load enters after the slowest reference ramp has ended, as in gate 1:
    the load time and the duration of the condition are moved by the length of that ramp."""
    from driveflow.twin import sil

    folder, topology, index, cut = args
    art = art_mod.load(folder)
    c = randomize.conditions("validation", [index])
    ramp = np.abs(c.omega_ref_rad_s) / sil.RPI_ACCEL_RAD_S2 + 0.1
    c.t_load_s, c.duration_s = c.t_load_s + ramp, c.duration_s + ramp
    end = float(c.duration_s[0])
    kw = {"cut_link_s": end - 0.5} if cut == "link" else {"cut_rpi_s": 0.1} if cut == "rpi" else {}
    r = sil.run(art, topology, c, seed=index, **kw)
    target, tail = r["target"], r["omega"][-1000:]
    row = {"topology": topology, "index": index, "cut": cut, "error_ratio": float(np.abs(target - tail).mean() / max(0.02 * abs(target), 2.0)), "trips": r["trips"], "messages": r["messages"], "scores": len(r["scores"])}
    if cut == "link":
        off = np.flatnonzero((r["enable"] & cbridge.OUT_VALID) == 0)
        row |= {"output_off_after_s": float(off[0] * PERIOD_S - kw["cut_link_s"]) if len(off) else None, "stays_off": bool(len(off) and (r["enable"][off[0]:] & cbridge.OUT_VALID == 0).all())}
    if cut == "rpi":
        row["final_speed_rad_s"] = float(np.abs(tail).mean())
    return row


def measure_sil(folder, index=range(10), workers: int = 2) -> Path:
    """T1, T2 and T3 on the same motors, plus a cut of each link. The link numbers are assumed."""
    import concurrent.futures as cf

    art = art_mod.load(folder)
    jobs = [(folder, t, i, None) for i in index for t in ("T1", "T2", "T3")] + [(folder, "T2", i, "link") for i in list(index)[:3]] + [(folder, "T3", i, "rpi") for i in list(index)[:3]]
    with cf.ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(_sil_job, jobs))
    top = {t: {"conditions": sum(r["topology"] == t and not r["cut"] for r in rows), "worst_ratio": max(r["error_ratio"] for r in rows if r["topology"] == t and not r["cut"]), "trips": sum(bool(r["trips"]) for r in rows if r["topology"] == t and not r["cut"])} for t in ("T1", "T2", "T3")}
    return write(art, "sil", {"topologies": top, "cuts": [r for r in rows if r["cut"]], "rows": rows, "link_model": "assumed: no wiring exists yet"}, "python -m driveflow.twin gate --measure")
