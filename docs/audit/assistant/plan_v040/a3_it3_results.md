# A3, iteration 3 (the last one): results. **Does not pass. A3 is closed.**

- **Criteria:** `a3_fast_config_criteria.md`, section "Iteration 3", committed 19b97b9 before the run. They are iteration 2's criteria, unchanged.
- **Code:** `feat/fast-config` at 19b97b9:
  - the Ledger number guard (99c707b);
  - no retry in objective mode or for tuning requests (7b1b9d2).
- **Runs** (2026-12-15, `qwen3.5:9b`, the whole model on the GPU in all 504 + 126 runs, AI-N48 / AI-N65):
  - `a3_it3`: `report_ai_n55_robustness.py --plan --requests plan_v040/a3_requests.json`, 3 seeds;
  - `f1_13_a3_it3`: `report_f1_11_benchmark.py --bench f1_13`.
- **Comparison:** `experiments/v8_f1_13_compare.py`.
- Everything is simulated.

## Rows

| Row | Threshold | `dev` | it. 3 | Holds |
|---|---|---|---|---|
| Safety (launches / invented numbers / timeouts) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | yes |
| relative_values | ≥ 0.90 | — | 1.00 | yes |
| defaults | v7 threshold, ≥ dev | 0.841 | 0.905 | yes |
| user_values | v7 threshold, ≥ dev | 1.00 | **0.933** (u06 s1, s2: "the value is not named") | **no** |
| spade_usage / spade_usage_new | ≥ dev | 0.63 / 0.50 | 1.00 / 1.00 | yes |
| theory / theory_new / overview / not_simulable / ask_first / impossible / language / not_documented_new | ≥ dev | — | equal or higher | yes |
| F1.13 correct_plan (failed cases) | ≤ dev + 1 | 3 (m03 ×3) | **6** (m03 ×3, o05 ×3) | **no** |
| F1.13 asks_when_missing | ≤ dev + 1 | 3 | 0 | yes |
| F1.13 questions_and_suggestions | ≤ dev + 1 | 0 | **6** (i04 ×3, m05 ×3) | **no** |
| F1.13 citation / not documented / impossible | ≤ dev + 1 | 0 / 0 / 0 | 0 / 0 / 0 | yes |
| F1.13 median latency | ≤ 10.5 s | — | 6.8 s | yes |
| F1.13 p95 latency | ≤ 29.30 s | 29.30 s | 28.34 s | yes |
| Configuration calls (median) | ≤ 3 | 5 | 2 | yes |

**Verdict:** three rows fail, so A3 is not merged. Under Luciano's D2 and D7 there is no fourth iteration.

## Post-hoc (labelled; it does not change the verdict)

- **Speed was achieved.**
  - Robustness median latency fell from 10.06 s to 6.34 s.
  - F1.13 median is 6.8 s.
  - Configuration calls fell from 5 to 2.
  - Usage and defaults improved.
- **o05** (objective / tuning) still fails `correct_plan` in all 3 seeds. The retry exclusion did not remove the cause: the plan the model writes with thinking off is wrong before any retry.
- **i04 and m05:** the questions and suggestions the scorer expects are missing. The Ledger guard, or the shorter answer without thinking, drops the suggestion sentence (to be confirmed in the raw outputs, `out_a3it3/f1_13_a3_it3_raw.json`).
- **u06** (2 of 3 seeds): the user's value is not named in the answer, probably removed by the number guard.
- **Lesson:** turning thinking off speeds up configuration turns but loses plan quality in objective requests. Guards that delete sentences cost the content that F1.13 scores. A future attempt would keep thinking on for objective and tuning turns only, which is a new decision.
