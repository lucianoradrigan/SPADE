"""Finding S-26: how far RK45 was from itself when SCMLSystem returned a shared right-hand-side array (until 2026-12-27).
DC plant (Scenario.dc_plant_solver="rk45", RK45 at 1e-9) and PMSM. Run: python -m experiments.motor_twin.s26_shared_rhs_array"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from driveflow.datagen.runner import run_scenario
from driveflow.datagen.scenario import Scenario
from driveflow.sim import scml_system
from experiments.motor_twin import common, mt1_plant, t1_s26

warnings.simplefilter("ignore")


def dc(copy: bool, mode: str):
    original = scml_system.SCMLSystem._system_equation
    if not copy:
        scml_system.SCMLSystem._system_equation = t1_s26.OLD
    try:
        return run_scenario(Scenario("s26", plant_config_id="dc_perm_ex_v1", controller_type="PI", omega_ref_rad_s=150.0, duration_s=0.15, seed=3, dc_plant_solver=mode))
    finally:
        scml_system.SCMLSystem._system_equation = original


def main():
    shared, copied, euler = dc(False, "rk45"), dc(True, "rk45"), dc(False, "euler")
    shared, copied, euler = (pd.DataFrame(x) for x in (shared, copied, euler))
    cols = [c for c in ("current_a", "rpm", "torque_nm") if c in shared.columns]
    cols = cols or [c for c in shared.columns if shared[c].dtype.kind == "f"][:6]
    rms = lambda a, b: float(np.sqrt(np.mean((a - b) ** 2)) / (np.sqrt(np.mean(b**2)) or 1.0))
    rows = {c: {"shared_vs_copied": rms(shared[c].to_numpy(), copied[c].to_numpy()), "euler_vs_copied": rms(euler[c].to_numpy(), copied[c].to_numpy())} for c in cols}
    a, b = mt1_plant.spade_run(100.0, -37.0, 14.1, shared_rhs=True), mt1_plant.spade_run(100.0, -37.0, 14.1)
    pm = mt1_plant.nrms(a[:, :2] - b[:, :2], b[:, :2])
    body = "| Plant, signal | RK45 with the shared array (SPADE until 2026-12-27) vs RK45 as SPADE calls it now | Euler (default) vs RK45 now |\n|---|---|---|\n" + "\n".join(
        f"| `dc_perm_ex_v1` PI, `{c}` | {r['shared_vs_copied']:.1e} | {r['euler_vs_copied']:.1e} |" for c, r in rows.items()) + f"\n| `pmsm_v1`, current vector | {pm:.1e} | see S-13 |\n\nRelative RMS over the run (DC: 0.15 s at 150 rad/s; PMSM: 30 ms). No default uses this solver."
    common.write("s26_shared_rhs_array", "S-26 — RK45 with a shared right-hand-side array", {"dc": rows, "pmsm_current": pm}, body, "python -m experiments.motor_twin.s26_shared_rhs_array")


if __name__ == "__main__":
    main()
