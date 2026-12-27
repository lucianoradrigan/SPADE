# S-26 — RK45 with a shared right-hand-side array

**SIMULATED.** Command: `python -m experiments.motor_twin.s26_shared_rhs_array` · code at `23f25ae` · data: [`s26_shared_rhs_array.json`](s26_shared_rhs_array.json)

| Plant, signal | RK45 with the shared array (SPADE until 2026-12-27) vs RK45 as SPADE calls it now | Euler (default) vs RK45 now |
|---|---|---|
| `dc_perm_ex_v1` PI, `rpm` | 4.4e-08 | 5.2e-04 |
| `dc_perm_ex_v1` PI, `torque_nm` | 1.1e-08 | 8.7e-04 |
| `pmsm_v1`, current vector | 1.1e-05 | see S-13 |

Relative RMS over the run (DC: 0.15 s at 150 rad/s; PMSM: 30 ms). No default uses this solver.
