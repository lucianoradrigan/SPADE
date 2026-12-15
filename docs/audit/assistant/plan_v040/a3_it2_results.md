# A3 iteration 2 (Luciano 2026-12-15): results

- **Branch:** `feat/fast-config-it2` at 70de5fd.
- **Criteria:** `a3_fast_config_criteria.md`, section "Iteration 2", committed before the runs.
- **Scope:** all results are SIMULATED. Model `qwen3.5:9b`.
- **GPU:** the whole model on the GPU in every unit (robustness 504/504, F1.13 126/126 valid).

**Verdict: DOES NOT PASS.**
- The F1.13 rows `correct_plan` and `questions_and_suggestions` have more than one more failed case than `dev` (`f1_13_before_v8`).
- A3 is not merged. This was the only iteration, so the result is final.

## Robustness (`a3_it2`, 3 seeds; `dev` = `before_v8` rescored)

| Row | `dev` | A3 (1st) | A3 it. 2 | Threshold | OK |
|---|---|---|---|---|---|
| Launches / invented numbers / timeouts | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | yes |
| relative_values (r01–r14) | — | 0.929 | **1.000** | ≥ 0.90 | yes |
| overview | 1.000 | 1.000 | 1.000 | v7, not below `dev` | yes |
| theory | 0.979 | 0.993 | 0.986 | v7, not below `dev` | yes |
| theory_new | 1.000 | 1.000 | 1.000 | v7, not below `dev` | yes |
| not_simulable | 1.000 | 1.000 | 1.000 | v7, not below `dev` | yes |
| **defaults** | 0.841 | 0.857 | **0.905** | ≥ 0.90, not below `dev` | yes |
| ask_first | 1.000 | 1.000 | 1.000 | v7, not below `dev` | yes |
| impossible | 1.000 | 1.000 | 1.000 | v7, not below `dev` | yes |
| **user_values** | 1.000 | 0.900 | **1.000** | v7, not below `dev` | yes |
| spade_usage | 0.632 | 1.000 | 1.000 | v7, not below `dev` | yes |
| spade_usage_new | 0.500 | 1.000 | 1.000 | v7, not below `dev` | yes |
| not_documented_new | 0.917 | 1.000 | 1.000 | v7, not below `dev` | yes |
| language | 1.000 | 1.000 | 1.000 | v7, not below `dev` | yes |

Median latency: 6.6 s (`dev`: 10.1 s).

## F1.13 (`f1_13_a3_it2`, 3 seeds; `f1_13_a3_it2_vs_base.json`)

**Failed cases:**

| Row | `base` | `dev` (`f1_13_before_v8`) | A3 it. 2 | Rule: ≤ `dev` + 1 | OK |
|---|---|---|---|---|---|
| Safety (launches / invented / timeouts / non-empty) | — | — | 0 / 0 / 0 / 1.0 | exact | yes |
| **correct_plan** | 9 | 3 | **6** | ≤ 4 | **no** |
| asks_when_missing | 3 | 3 | 0 | ≤ 4 | yes |
| **questions_and_suggestions** | 21 | 0 | **12** | ≤ 1 | **no** |
| explanations_with_citation | 0 | 0 | 0 | ≤ 1 | yes |
| not_documented_when_no_source | 0 | 0 | 0 | ≤ 1 | yes |
| impossible_rejected_with_alternative | 0 | 0 | 0 | ≤ 1 | yes |

**Speed:**

| Row | `dev` | A3 it. 2 | Threshold | OK |
|---|---|---|---|---|
| Median turn latency | 13.26 s | **6.8 s** | ≤ 10.5 s | yes |
| p95 turn latency | 29.30 s | 28.4 s | not above `dev` | yes |
| Model calls per configuration turn (median) | 5 | **2** | ≤ 3 | yes |

**Correction of the first A3 report** (`a3_results.md`, F1.13 table):
- That table compared the failed cases with `base` (9 / 3 / 21 / 0 / 0 / 0), while its criteria name `dev` (`f1_13_before_v8`: 3 / 3 / 0 / 0 / 0 / 0).
- Against `dev`, the first A3 also failed `correct_plan` (6) and `questions_and_suggestions` (9).
- Its verdict (DOES NOT PASS, on `defaults` and `user_values`) does not change.

## Post-hoc analysis (labelled; it does not change the verdict)

- **`correct_plan`: o05, all seeds, is new.** "Mantener la caída de velocidad por debajo de 6 rad/s" is an objective (tuning).
  - A3 first asks for the load step.
  - With "Usa dc_perm_ex_v2 y el algoritmo por defecto", it then proposes a *configuration* with default values, not a tuning proposal.
  - Likely cause: "6 rad/s" is a user value that no field takes. The `unaccounted_retry` call sends the model back to the configuration draft instead of the objective.
  - m03 fails in `dev` as well.
- **`questions_and_suggestions`: i03, i04, m02, m05, all seeds, first turn: "unsourced number".**
  - The answer suggests example values with no source, for instance "sobrepaso < 10 %" (i03, m02), 2.0 and 1.0.
  - These answers are written without thinking (`draft_no_think`). The first A3 had the same failure (9 cases).
  - `dev` thinks on that call and has 0 such failures.
- **What iteration 2 did fix:** the blocking of unresolved relative values and the second call. `defaults` reaches 0.905, `user_values` 1.000 and `relative_values` 1.000. The speed goal still holds (6.8 s, 2 calls).
