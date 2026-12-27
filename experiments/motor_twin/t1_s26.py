"""T1 of the round 2026-12-27: S-26, what returning a copy would give. P1 with the solver as SPADE called it, the
cost of the copy, and the distance to GEM. The change was made, broke a bit-for-bit test and was reverted.
Later the same day Luciano authorized it: see ``u1_s26``, which uses the functions of this file.

    python -m experiments.motor_twin.t1_s26

``OLD`` is the present method without the ``.copy()`` of its return, compiled from the same source."""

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
    assert src.count("return self._system_eq_placeholder.copy()\n") == 1
    scope = {"np": np}
    exec(src.replace("return self._system_eq_placeholder.copy()\n", "return self._system_eq_placeholder\n"), scope)
    return scope["_system_equation"]


OLD = before()


def with_method(method, fn):
    scml_system.SCMLSystem._system_equation = method
    try:
        return fn()
    finally:
        scml_system.SCMLSystem._system_equation = NOW


def paired(fn, repeats: int):
    """Median seconds without and with the copy, alternated so a drift of the machine hits both."""
    t = {"before": [], "now": []}
    for _ in range(repeats):
        for name, method in (("before", OLD), ("now", NOW)):
            t0 = time.perf_counter()
            with_method(method, fn)
            t[name].append(time.perf_counter() - t0)
    return {k: float(np.median(v)) for k, v in t.items()}


def gem_distance() -> float:
    """Largest difference, as a share of the peak of each signal, with GEM's recorded trajectories, over the two solve_ivp cases."""
    from driveflow.sim import ScipySolveIvpSolver
    from tests.simulation import test_gem_equivalence as g

    ref, worst = np.load(g.REF), 0.0
    for case, build in (("dc_solve_ivp", g._dc), ("pmsm_solve_ivp", g._pmsm)):
        got, want = g._run(build(ScipySolveIvpSolver(**g.IVP)), ref[f"{case}_actions"])[0], ref[f"{case}_states"]
        worst = max(worst, float((np.abs(got - want).max(0) / np.maximum(np.abs(want).max(0), 1e-12)).max()))
    return worst


def p1() -> tuple[float, int]:
    """Criterion P1 with the solver as SPADE calls it: (worst NRMS, cases)."""
    si = MotorProfile.load("spade_pmsm_stock").si()
    ok, _ = mt1_plant.grid(pmsm.params_from_si(si))
    n = len(ok)
    p = pmsm.params_from_si(si, n, j=si["j_rotor"] + pmsm_foc.LOAD_INERTIA, b=0.0)
    zero = np.zeros(n)
    twin = mt1_plant.twin_run(p, (zero, zero, np.array([g[0] for g in ok]), zero), (np.array([g[3] for g in ok]), np.array([g[4] for g in ok])), "dq")

    worst = 0.0
    for k, g in enumerate(ok):
        ref = mt1_plant.spade_run(g[0], g[3], g[4])   # the solver as SPADE calls it
        worst = max(worst, mt1_plant.nrms(twin[:, k, :2] - ref[:, :2], ref[:, :2]), mt1_plant.nrms(twin[:, k, 2:3] - ref[:, 2:3], ref[:, 2:3]))
    return worst, n


def main():
    warnings.simplefilter("ignore")
    (old, n), (new, _) = with_method(OLD, p1), with_method(NOW, p1)
    gem = with_method(NOW, gem_distance)
    system = pmsm_foc.build_pmsm_system()
    system.reset()
    y, u = np.array([10.0, 1.0, 2.0, 0.0]), (1.0, 2.0)

    def calls():
        for _ in range(20_000):
            system._system_equation(0.0, y, u)

    call = {k: 1e6 * v / 20_000 for k, v in paired(calls, 9).items()}
    dc = lambda solver: lambda: run_scenario(Scenario("t1", plant_config_id="dc_perm_ex_v1", controller_type="PI", omega_ref_rad_s=150.0, duration_s=0.15, seed=3, dc_plant_solver=solver))
    runs = {"DC motor, Euler (default), 0.15 s": paired(dc("euler"), 9), "DC motor, RK45, 0.15 s": paired(dc("rk45"), 5), "PMSM, RK45, 30 ms": paired(lambda: mt1_plant.spade_run(100.0, -37.0, 14.1), 5)}
    pct = lambda r: 100 * (r["now"] / r["before"] - 1)
    body = f"""**Later:** on 2026-12-27 Luciano authorized the correction, and S-26 is fixed: [`u1_s26.md`](u1_s26.md). What follows is the state of 2026-12-26.

**The correction was reverted; S-26 stays open.** With `_system_equation` returning a copy, the solver is right, but SPADE no longer reproduces GEM 3.0.3 to the last bit: `tests/simulation/test_gem_equivalence.py::test_same_solver_reproduces_gem` fails in `dc_solve_ivp` and `pmsm_solve_ivp` (largest difference {gem:.1e} of the signal's peak; the test asks for 1e-8, relative). GEM has the same defect. The instructions say to revert when a bit-for-bit test changes; its tolerance was not touched.

| P1, twin against `pmsm_v1` with RK45 at 1e-9 **as SPADE calls it**, {n} cases | Worst NRMS | Limit |
|---|---|---|
| As it is | {old:.2e} | 1e-6 |
| With the copy | {new:.2e} | 1e-6 |

| Cost of the copy (median of alternated repeats) | As it is | With the copy | Change |
|---|---|---|---|
| One call | {call['before']:.2f} µs | {call['now']:.2f} µs | {call['now'] - call['before']:+.2f} µs ({pct(call):+.0f} %) |
""" + "\n".join(f"| {k} | {1e3 * r['before']:.0f} ms | {1e3 * r['now']:.0f} ms | {pct(r):+.0f} % |" for k, r in runs.items()) + "\n\nWall times of one computer that other programs were using: read a change of a few percent as noise. The Euler results do not change with the copy: the other bit-for-bit tests passed with it, unmodified."
    common.write("t1_s26", "T1 — S-26: what a copy would give, and why it was reverted", {"p1_as_it_is": old, "p1_with_copy": new, "limit": 1e-6, "status": "reverted", "gem_largest_difference_of_peak": gem, "cases": n, "call_us": call, "runs_s": runs}, body, "python -m experiments.motor_twin.t1_s26")


if __name__ == "__main__":
    main()
