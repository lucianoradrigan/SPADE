"""U1 (2026-12-27): S-26 corrected with Luciano's OK. P1 with the solver as SPADE calls it, before and after, and the
distance to GEM of the two solve_ivp cases, with the copy and with the shared array the test restores.

    python -m experiments.motor_twin.u1_s26"""

from __future__ import annotations

import warnings

import numpy as np

from driveflow.sim import ScipySolveIvpSolver
from experiments.motor_twin import common
from experiments.motor_twin.t1_s26 import NOW, OLD, p1, with_method


def gem(shared: bool) -> dict:
    """Per case: largest difference with GEM's recorded trajectory as a share of each signal's peak, and whether it is bit-identical."""
    from tests.simulation import test_gem_equivalence as g

    ref, out = np.load(g.REF), {}
    for case, build in (("dc_solve_ivp", g._dc), ("pmsm_solve_ivp", g._pmsm)):
        system = build(ScipySolveIvpSolver(**g.IVP))
        if shared:
            g._with_shared_rhs(system)
        got, want = g._run(system, ref[f"{case}_actions"])[0], ref[f"{case}_states"]
        out[case] = {"of_peak": float((np.abs(got - want).max(0) / np.maximum(np.abs(want).max(0), 1e-12)).max()), "bit_identical": bool(np.array_equal(got, want))}
    return out


def main():
    warnings.simplefilter("ignore")
    (before, n), (after, _) = with_method(OLD, p1), with_method(NOW, p1)
    copied, shared = gem(False), gem(True)
    row = lambda k: f"| `{k}` | {copied[k]['of_peak']:.1e} | {shared[k]['of_peak']:.1e}{' (bit-identical)' if shared[k]['bit_identical'] else ''} |"
    body = f"""**S-26 is corrected.** `SCMLSystem._system_equation` returns a copy. Authorized by Luciano on 2026-12-27, after the first attempt was reverted the day before ([`t1_s26.md`](t1_s26.md)).

| P1, twin against `pmsm_v1` with RK45 at 1e-9 as SPADE calls it, {n} cases | Worst NRMS | Limit | Result |
|---|---|---|---|
| Before, shared array | {before:.2e} | 1e-6 | {common.verdict(before <= 1e-6)} |
| Now, copy | {after:.2e} | 1e-6 | {common.verdict(after <= 1e-6)} |

GEM 3.0.3 has the same defect, so with the copy SPADE leaves GEM's trajectory in the two `solve_ivp` cases. `tests/simulation/test_gem_equivalence.py` restores the shared array in those two cases only. Its tolerances and `ref_data_v4.npz` did not change.

| Case, largest difference with GEM as a share of the signal's peak | SPADE as it is | With the shared array, as the test runs it |
|---|---|---|
{row("dc_solve_ivp")}
{row("pmsm_solve_ivp")}

- **What changes for a user:** only runs that ask for `RK45` or `DOP853` through `solve_ivp`. No default uses them.
- **Older reports** that used this solver as a reference were not repeated; their conclusions are at the percent level or, at the tightest, 6.4e-6."""
    common.write("u1_s26", "U1 — S-26 corrected: the right-hand side returns a copy", {"p1_before": before, "p1_now": after, "limit": 1e-6, "cases": n, "gem_with_copy": copied, "gem_with_shared_array": shared, "status": "corrected"}, body, "python -m experiments.motor_twin.u1_s26")


if __name__ == "__main__":
    main()
