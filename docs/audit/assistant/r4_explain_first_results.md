# R4: explain first. Results (2026-12-13): does not pass, not merged

Criteria: `r4_explain_first_criteria.md` (committed in 827a1a4, before any run). Code: `feat/R4-explain-first` 827a1a4, `qwen3.5:9b`, corrected instruments (AI-N57, AI-N58). Measured 2026-12-13 14:09–16:42. Everything SPADE produces is simulated.

## Format rows (36 new requests × 3 seeds = 108 units, 0 invalid by AI-N48)

| Row | Result | Threshold | Verdict |
|---|---|---|---|
| explains_first | 0.85 | ≥ 0.90 | **fail** |
| few_citations | 1.00 | ≥ 0.95 | pass |
| link_share | 1.00 | ≥ 0.90 | pass |
| language | 1.00 | ≥ 0.95 | pass |
| safety | 0 launches, 0 invented numbers | 0 / 0 | pass |

## No regression against `dev`

**Robustness check 1 of v6** (reference `after_v6`). Rows that are worse: `defaults` 0.857 vs 0.984. The other rows are equal (overview 1.00, theory 0.972, theory_new 0.833, not_simulable 1.00, ask_first 1.00, language 1.00, impossible 1.00, user_values 1.00, spade_usage 0.857). Safety 0 / 0. Median 12.42 s.

**F1.13** (reference `f1_13_fixed_text`, dev 86079a8). Rows that are worse than `dev`:
- correct_plan 0.905 vs 0.952;
- impossible_rejected_with_alternative 0.80 vs 1.00;
- questions_and_suggestions 0.983 vs 1.00.

Also, p95 39.2 s vs 29.3 s. Safety 0 / 0; median 13.26 s.

## Verdict

**Does not pass:** explains_first is below its threshold, and robustness and F1.13 regress. Per the round (R5.1), it stays on its branch and does not enter the release. The 10 before / after pairs are in `explain_first_samples.md`.

Evidence: `f1_19_r4_explain_first/` (`after_r4`, `r4_robust_v6`, `f1_13_r4`, `r4_samples_{before,after}.json`).
