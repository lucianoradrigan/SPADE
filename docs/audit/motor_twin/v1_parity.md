# V1 — C1 and C2 on 1,000 conditions

**SIMULATED.** Command: `python -m experiments.motor_twin.v1_parity report` · code at `f7aedce+uncommitted` · data: [`v1_parity.json`](v1_parity.json)

Criterion: [`criteria.md`](criteria.md), section 5.8, committed before measuring. **The rule was fixed after seeing `validation` and an exploration with the `tuning` seeds 18000–18999 (Luciano, 2026-12-27).** The 1,000 conditions of `parity_b`, seeds 62000–62999, were new.

**Designed FOC: C1 and C2 are met. The rule finds the three defects of 1 %, so the gate adopts it.**

Limits: C1 ≤ 1e-5 in 98 % of the conditions and ≤ 2.3e-4 in all; C2 i_q ≤ 0.1 % in 98 % and ≤ 0.5 % in all, ω ≤ 0.1 % in all.

| | C1 ≤ 1e-5 | C1, worst | C1 | i_q ≤ 0.1 % | i_q, worst | ω, worst | C2 | C2 with 16,384 counts, no limit |
|---|---|---|---|---|---|---|---|---|
| `foc` | 997 of 1,000 | 4.7e-05 | **pass** | 997 of 1,000 | 0.300 % | 0.0263 % | **pass** | 0.820 %; 0.0355 % |
| `foc_tuned` | 578 of 1,000 | 2.7e-03 | **FAIL** | 993 of 1,000 | 1.902 % | 0.0570 % | **FAIL** | 2.484 %; 0.0742 % |
| `residual` | 574 of 1,000 | 2.9e-03 | **FAIL** | 988 of 1,000 | 1.055 % | 0.0188 % | **FAIL** | 2.653 %; 0.0715 % |

## Does the rule still find a defect?

Designed FOC, the same conditions, one number of the C core 1 % higher.

| | C1 ≤ 1e-5 | C1, worst | C1 | i_q ≤ 0.1 % | i_q, worst | ω, worst | C2 | C2 with 16,384 counts, no limit |
|---|---|---|---|---|---|---|---|---|
| `kp_q` × 1.01 | 0 of 1,000 | 9.7e-03 | **FAIL** | 995 of 1,000 | 0.279 % | 0.0243 % | **pass** | — |
| `ki_q` × 1.01 | 0 of 1,000 | 1.0e-03 | **FAIL** | 993 of 1,000 | 0.300 % | 0.0302 % | **pass** | — |
| `kp_w` × 1.01 | 0 of 1,000 | 1.5e+00 | **FAIL** | 88 of 1,000 | 0.467 % | 0.0440 % | **FAIL** | — |

- Found by: `kp_q`: C1; `ki_q`: C1; `kp_w`: C1 and C2.

## The conditions of `foc` above 1e-5 (S-28)

| Seed | C1 | C2 of that condition, i_q |
|---|---|---|
| 62081 | 4.7e-05 | 0.013 % |
| 62985 | 1.7e-05 | 0.088 % |
| 62655 | 1.5e-05 | 0.108 % |

- With the duration used before (to the end of a batch of 50), C1 of `foc`: 996 of 1,000 inside 1e-5, worst 4.7e-05.
- S-28 stays open. The rule accepts its size; it does not correct it.
