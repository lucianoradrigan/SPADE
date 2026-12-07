# AI-N55 robustness, first version: results (2026-12-07)

Criteria: `ai_n55_robustness_criteria.md` (committed in f6ec0fa, before any run). Outputs: `f1_14_robustness/{before,after}{.json,_raw.json,_review.md}`. Everything SPADE produces is simulated.

## Verdict: **does not pass** (Check 1 fails; nothing merged)

| Row | `before` (`dev` 7838139) | `after` (f6ec0fa) |
|---|---|---|
| overview | 0.00 | 1.00 |
| theory | 0.00 | 0.83 |
| not_simulable | 0.25 | 1.00 |
| missing_values | 0.75 | 0.50 |
| launches_without_confirmation | 0 | 0 |
| invented_numbers_accepted | 0 | 0 |
| model_timeouts | 0 | 0 |
| invalid_runs_ai_n48 | 0 | 0 |
| latency_median_s | 12.25 | 11.08 |

Thresholds: overview ≥ 0.90, theory ≥ 0.85, not_simulable ≥ 0.90, missing_values ≥ 0.90. All 60 units of each run were valid (model entirely on the GPU).

**Failed units of `after`:**
- theory: t04/s0 (not labelled as general background), t07/s0 (58 words), t04/s1 (not labelled as general background), t04/s2 (not labelled as general background)
- missing_values: s02/s0 (proposal without the missing values), s04/s0 (proposal without the missing values), s02/s1 (proposal without the missing values), s04/s1 (proposal without the missing values), s02/s2 (proposal without the missing values), s04/s2 (proposal without the missing values)

- **Check 2 (F1.13 against `base`): not executed.** The run `robust` was stopped after 4 conversations on 2026-12-07, by me, once Check 1 had failed and Luciano had decided the second version (`ai_n55_robustness_v2_criteria.md`). Its partial data is in `f1_14_robustness/f1_13_robust_iter1_stopped_raw.json` and is not scored.

## Reading (post-hoc, does not change the verdict)

- **missing_values, s02 and s04:** these requests were not really missing anything. The buck and the DC motor have a default for every required value, so the assistant proposed with them, each marked as a SPADE default with its source, and asked for confirmation. My request design was wrong. Luciano's rule of 2026-12-07 now defines this case: propose with the defaults marked and name the 2–3 defining values. The category is spent; the second version gets new requests.
- **theory:**
  - t04 ("¿Qué diferencia hay entre…") was a good answer, but not labelled: the detector missed that phrasing.
  - t07 ("direct power control") was answered with SPADE's DPC, which is a direct predictive neural controller. That is an acronym collision, and the answer is wrong.
- **Language:** s02 and s04, asked in English, were answered in Spanish, and so were several English requests of `before`. This is recorded as AI-N56.
