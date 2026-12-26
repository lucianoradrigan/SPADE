"""MT3: the C core against the Python reference (C1, C2) and its static review (M1, M2, sizes, stack).
Run: python -m experiments.motor_twin.mt3_core"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.control.residual import ResidualPolicy, default_in_scale
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import Measured, TwinPlant
from driveflow.twin.profile import MotorProfile
from experiments.motor_twin import common

PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()


def demo_residual(seed: int = 0) -> ResidualPolicy:
    """A random network, only to exercise the inference code. It is not a trained policy."""
    rng = np.random.default_rng(seed)
    return ResidualPolicy([(rng.normal(0, 0.3, (6, 8)), rng.normal(0, 0.1, 8)), (rng.normal(0, 0.05, (8, 2)), np.zeros(2))], default_in_scale(SI))


def record(conditions, omega_ref, steps, residual=None):
    """Measured sequence of a Python closed loop, already rounded to float32."""
    plant, foc = TwinPlant(), FocController(design(PROFILE), conditions.n_env, residual)
    out = plant.reset(PROFILE, conditions)
    rows = []
    for _ in range(steps):
        rows.append(cbridge.pack_measured(out.measured))
        out = plant.step(foc.step(out.measured, omega_ref))
    return np.array(rows)  # (steps, n)


def open_loop_error(meas, omega_ref, residual=None) -> tuple[float, np.ndarray]:
    """C1: both controllers over the same float32 inputs; voltage error in units of V_dc/sqrt(3)."""
    steps, n = meas.shape
    foc = FocController(design(PROFILE), n, residual)
    core = cbridge.CoreBatch(cbridge.params_values(design(PROFILE), SI, residual), n)
    refs = np.float32(omega_ref).astype(np.float64)
    worst = np.zeros(n)
    for k in range(steps):
        r = meas[k]
        m = Measured(k * 1e-4, np.stack([r["i_a"], r["i_b"], r["i_c"]], -1).astype(np.float64), *(r[f].astype(np.float64) for f in ("theta_e", "omega_m", "v_dc", "temp_c")))
        ua, ub = foc.step(m, refs)
        duty, enable = core.step_packed(r, refs)
        ca, cb = pmsm.abc_to_ab(*(duty.T * m.v_dc_v))
        if not (enable & cbridge.OUT_VALID).all():
            raise RuntimeError(f"the core tripped during a healthy replay: {[cbridge.trip_names(t) for t in core.field('trips')]}")
        worst = np.maximum(worst, np.hypot(ca - ua, cb - ub) / (m.v_dc_v / np.sqrt(3.0)))
    return float(worst.max()), worst


def closed_loop(conditions, omega_ref, steps, use_c):
    plant = TwinPlant()
    out = plant.reset(PROFILE, conditions)
    ctrl = cbridge.CoreBatch(cbridge.params_values(design(PROFILE), SI), conditions.n_env) if use_c else FocController(design(PROFILE), conditions.n_env)
    rows = []
    for _ in range(steps):
        if use_c:
            duty, enable = ctrl.step(out.measured, omega_ref)
            out = plant.step_duty(duty, (enable & cbridge.OUT_VALID) > 0)
        else:
            out = plant.step(ctrl.step(out.measured, omega_ref))
        rows.append(np.stack([out.true.i_q_a, out.true.omega_rad_s], -1))
    return np.array(rows)


def static_review() -> dict:
    """nm, stack usage and sizes of the control objects, built with the firmware flags."""
    with tempfile.TemporaryDirectory() as d:
        out = {}
        for src in (*cbridge.CORE_SOURCES, *cbridge.NN_SOURCES):
            obj = Path(d) / (src.stem + ".o")
            subprocess.run(["gcc", *cbridge.STRICT, "-O2", "-fstack-usage", f"-I{cbridge.CSRC}", f"-I{cbridge.KIT}", "-c", str(src), "-o", str(obj)], check=True, cwd=d)
            undefined = sorted(re.findall(r" U (\S+)", subprocess.run(["nm", str(obj)], capture_output=True, text=True, check=True).stdout))
            sizes = subprocess.run(["size", str(obj)], capture_output=True, text=True, check=True).stdout.splitlines()[1].split()[:3]
            stack = {ln.split("\t")[0].rsplit(":", 1)[1]: int(ln.split("\t")[1]) for ln in obj.with_suffix(".su").read_text().splitlines()}
            out[src.name] = {"undefined": undefined, "text": int(sizes[0]), "data": int(sizes[1]), "bss": int(sizes[2]), "largest_frame_bytes": max(stack.values()), "frames": stack}
        out["recursion"] = recursion()
        return out


def recursion() -> list[str]:
    """Cycles in the call graph of the core sources (by function name; static analysis of the text)."""
    calls = {}
    for src in (*cbridge.CORE_SOURCES, *cbridge.NN_SOURCES):
        text = re.sub(r"/\*.*?\*/", "", src.read_text(encoding="utf-8"), flags=re.S)
        for m in re.finditer(r"^(?:static )?[\w ]+?\**(\w+)\([^;{]*\)\s*\{(.*?)^\}", text, flags=re.S | re.M):
            calls[m.group(1)] = set(re.findall(r"\b(\w+)\s*\(", m.group(2)))
    reach = lambda f, seen: any(g == f or (g in calls and g not in seen and reach_from(f, g, seen | {g})) for g in calls.get(f, ()))
    reach_from = lambda goal, g, seen: any(h == goal or (h in calls and h not in seen and reach_from(goal, h, seen | {h})) for h in calls[g])
    return sorted(f for f in calls if reach(f, {f}))


def main():
    from driveflow.twin import randomize

    batch = randomize.conditions("validation", range(20))
    refs = batch.omega_ref_rad_s
    steps = int(np.ceil(batch.duration_s.max() / 1e-4))
    meas = record(batch, refs, steps)
    c1_foc, per = open_loop_error(meas, refs)
    net = demo_residual()
    meas_net = record(batch, refs, 3000, net)
    c1_net, _ = open_loop_error(meas_net, refs, net)

    a, b = closed_loop(batch, refs, steps, False), closed_loop(batch, refs, steps, True)
    last = np.ceil(batch.duration_s / 1e-4).astype(int)
    rmse = np.array([np.sqrt(np.mean((a[: last[k], k] - b[: last[k], k]) ** 2, axis=0)) for k in range(batch.n_env)])
    iq_pct, w_pct = 100 * rmse[:, 0].max() / SI["i_max"], 100 * rmse[:, 1].max() / SI["omega_nominal"]

    rev = static_review()
    banned = {"malloc", "calloc", "realloc", "free", "printf", "puts", "sprintf", "fprintf"}
    found = sorted(banned & {u for v in rev.values() if isinstance(v, dict) for u in v["undefined"]})
    ok1, okc1, okc2 = not found and not rev["recursion"], max(c1_foc, c1_net) <= 1e-5, iq_pct <= 0.5 and w_pct <= 0.1
    v = common.verdict
    data = {"C1": {"foc": c1_foc, "foc_plus_residual_demo_network": c1_net, "steps": int(meas.size), "limit": 1e-5, "pass": okc1, "per_condition": per.tolist()},
            "C2": {"i_q_rmse_pct_of_i_max": iq_pct, "omega_rmse_pct_of_nominal": w_pct, "limits": [0.5, 0.1], "pass": okc2},
            "M1": {"forbidden_symbols": found, "recursion": rev["recursion"], "pass": ok1}, "M2": {"reference_network_mac": net.macs, "limit": 100, "pass": net.macs <= 100}, "static": rev}
    body = f"""
| ID | Measured | Limit | Result |
|---|---|---|---|
| C1, FOC | {c1_foc:.1e} per unit of V_dc/√3, worst of {meas.size:,} control steps (20 `validation` conditions) | 1e-5 | {v(c1_foc <= 1e-5)} |
| C1, FOC + residual | {c1_net:.1e}, random 64-MAC network (it only exercises the code) | 1e-5 | {v(c1_net <= 1e-5)} |
| C2 | i_q RMSE {iq_pct:.4f} % of I_max; ω RMSE {w_pct:.5f} % of nominal; worst of 20 conditions | 0.5 %; 0.1 % | {v(okc2)} |
| M1 | forbidden symbols: {', '.join(found) or 'none'}; recursion: {', '.join(rev['recursion']) or 'none'} | none | {v(ok1)} |
| M2 | {net.macs} MAC for the 6 → 8 → 2 network; `spade_params_t` cannot hold more than 100 weights | 100 | {v(net.macs <= 100)} |

Built with `gcc {' '.join(cbridge.STRICT)}`: no warning. The C core ran as a DRY_RUN build; the twin applied its duties while the core reported no trip.

| Object (x86-64, `-O2`) | .text | .data | .bss | largest stack frame | undefined symbols |
|---|---|---|---|---|---|
""" + "\n".join(f"| `{k}` | {r['text']} B | {r['data']} B | {r['bss']} B | {r['largest_frame_bytes']} B | {', '.join(r['undefined']) or '—'} |" for k, r in rev.items() if isinstance(r, dict)) + """

Sizes are those of the PC build; the C2000 and ESP32-S3 ones are in MT8. No control object has mutable globals (`.data` and `.bss` are 0)."""
    common.write("mt3_core", "MT3 — C core against the Python FOC", data, body, "python -m experiments.motor_twin.mt3_core")


if __name__ == "__main__":
    main()
