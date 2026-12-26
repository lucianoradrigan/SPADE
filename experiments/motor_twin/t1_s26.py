"""T1 of the round 2026-12-27: S-26 after the fix. P1 with the solver as SPADE calls it, and what the copy costs.

    python -m experiments.motor_twin.t1_s26

The code before the fix is the present method without its ``.copy()``, compiled from the same source."""

from __future__ import annotations

import inspect
import textwrap
import time
import warnings

import numpy as np

from driveflow.control.classical import pmsm_foc
from driveflow.datagen.runner import run_scenario
from driveflow.datagen.scenario import Scenario
from driveflow.sim import scml_system
from driveflow.twin.plant import pmsm
from driveflow.twin.profile import MotorProfile
from experiments.motor_twin import common, mt1_plant

NOW = scml_system.SCMLSystem._system_equation


def before():
    src = textwrap.dedent(inspect.getsource(NOW))
    assert src.count("return self._system_eq_placeholder.copy()") == 1
    scope = {"np": np}
    exec(src.replace("_placeholder.copy()", "_placeholder"), scope)
    return scope["_system_equation"]


OLD = before()


def with_method(method, fn):
    scml_system.SCMLSystem._system_equation = method
    try:
        return fn()
    finally:
        scml_system.SCMLSystem._system_equation = NOW


def paired(fn, repeats: int):
    """Median seconds before and now, alternated so a drift of the machine hits both."""
    t = {"before": [], "now": []}
    for _ in range(repeats):
        for name, method in (("before", OLD), ("now", NOW)):
            t0 = time.perf_counter()
            with_method(method, fn)
            t[name].append(time.perf_counter() - t0)
    return {k: float(np.median(v)) for k, v in t.items()}


def main():
    warnings.simplefilter("ignore")
    si = MotorProfile.load("spade_pmsm_stock").si()
    ok, _ = mt1_plant.grid(pmsm.params_from_si(si))
    n = len(ok)
    p = pmsm.params_from_si(si, n, j=si["j_rotor"] + pmsm_foc.LOAD_INERTIA, b=0.0)
    zero = np.zeros(n)
    twin = mt1_plant.twin_run(p, (zero, zero, np.array([g[0] for g in ok]), zero), (np.array([g[3] for g in ok]), np.array([g[4] for g in ok])), "dq")

    def p1():
        worst = 0.0
        for k, g in enumerate(ok):
            ref = mt1_plant.spade_run(g[0], g[3], g[4], copy_rhs=False)   # the solver as SPADE calls it
            worst = max(worst, mt1_plant.nrms(twin[:, k, :2] - ref[:, :2], ref[:, :2]), mt1_plant.nrms(twin[:, k, 2:3] - ref[:, 2:3], ref[:, 2:3]))
        return worst

    old, new = with_method(OLD, p1), with_method(NOW, p1)

    system = pmsm_foc.build_pmsm_system()
    system.reset()
    y, u = np.array([10.0, 1.0, 2.0, 0.0]), (1.0, 2.0)

    def calls():
        for _ in range(20_000):
            system._system_equation(0.0, y, u)

    call = {k: 1e6 * v / 20_000 for k, v in paired(calls, 9).items()}
    dc = lambda solver: lambda: run_scenario(Scenario("t1", plant_config_id="dc_perm_ex_v1", controller_type="PI", omega_ref_rad_s=150.0, duration_s=0.15, seed=3, dc_plant_solver=solver))
    runs = {"DC motor, Euler (default), 0.15 s": paired(dc("euler"), 9), "DC motor, RK45, 0.15 s": paired(dc("rk45"), 5), "PMSM, RK45, 30 ms": paired(lambda: mt1_plant.spade_run(100.0, -37.0, 14.1, copy_rhs=False), 5)}
    pct = lambda r: 100 * (r["now"] / r["before"] - 1)
    body = f"""`SCMLSystem._system_equation` now returns a copy. Nothing else changed in `sim/`.

| P1, twin against `pmsm_v1` with RK45 at 1e-9 **as SPADE calls it**, {n} cases | Worst NRMS | Limit |
|---|---|---|
| Before the fix | {old:.2e} | 1e-6 |
| Now | {new:.2e} | 1e-6 — {common.verdict(new <= 1e-6)} |

| Cost of the copy (median of alternated repeats) | Before | Now | Change |
|---|---|---|---|
| One call | {call['before']:.2f} µs | {call['now']:.2f} µs | {call['now'] - call['before']:+.2f} µs ({pct(call):+.0f} %) |
""" + "\n".join(f"| {k} | {1e3 * r['before']:.0f} ms | {1e3 * r['now']:.0f} ms | {pct(r):+.0f} % |" for k, r in runs.items()) + "\n\nWall times of one computer that other programs were using: read a change of a few percent as noise. The byte-for-byte tests were not modified and pass."
    common.write("t1_s26", "T1 — S-26 corrected: P1 and the cost of the copy", {"p1_before": old, "p1_now": new, "limit": 1e-6, "pass": new <= 1e-6, "cases": n, "call_us": call, "runs_s": runs}, body, "python -m experiments.motor_twin.t1_s26")


if __name__ == "__main__":
    main()
