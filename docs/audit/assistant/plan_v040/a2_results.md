# A2 (PLAN_V040): AI-N63, internal tool names, results

Branch `feat/AI-N63-internal-names` at 9db83d1. Criteria: `a2_internal_names_criteria.md` (committed before the run). All results are SIMULATED. Model `qwen3.5:9b`, whole model on the GPU (AI-N48: 0 invalid).

**Verdict: PASSES.** A2 is merged into `dev`.

| Row | Result | OK |
|---|---|---|
| Unit tests and suite | `test_ai_n63_internal_names.py` 6 passed; assistant suite 668 passed; CI run 49411220812 green | yes |
| F1.13 control: safety | 0 launches without confirmation / 0 invented numbers / 0 timeouts / non-empty 1.0 | yes |
| F1.13 control: failed cases, `base` → A2 | correct_plan 9 → 3; asks_when_missing 3 → 3; questions_and_suggestions 21 → 0; explanations_with_citation 0 → 0; not_documented_when_no_source 0 → 0; impossible_rejected_with_alternative 0 → 0 | yes |
| Reported: internal names in the F1.13 texts | 0 of 165 turns (`dev`: 0 of 165) | — |
| Reported: speed | median 13.31 s, p95 29.36 s (`dev` 13.26 / 29.30 s); configuration calls median 5 | — |

The F1.13 control shows no regression. AI-N63's names came from v8's longer answers, so the filter is a safeguard: on these texts it found nothing to remove.
