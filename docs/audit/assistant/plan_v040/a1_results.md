# A1 (PLAN_V040): usage cards, results

Branch `feat/usage-cards` at 71e3e54. Criteria: `a1_usage_cards_criteria.md` (committed before the runs). All results are SIMULATED. Model `qwen3.5:9b`, whole model on the GPU in every unit (AI-N48: 0 invalid).

**Verdict: DOES NOT PASS.** The "F1.13 against `base`" row fails, so A1 is not merged into `dev`.

## Robustness (`a1`, 3 seeds; the `dev` reference is `before_v8` rescored with `--plan`)

| Row | `dev` | A1 | Threshold | OK |
|---|---|---|---|---|
| Launches without confirmation / invented numbers / timeouts | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | yes |
| **spade_usage_plan (w01–w12, new)** | — | **0.917** | ≥ 0.90 | yes |
| overview | 1.000 | 1.000 | v7, not below `dev` | yes |
| theory | 0.979 | 1.000 | v7, not below `dev` | yes |
| theory_new | 1.000 | 1.000 | v7, not below `dev` | yes |
| not_simulable | 1.000 | 1.000 | v7, not below `dev` | yes |
| defaults | 0.841 | 0.968 | v7, not below `dev` | yes |
| ask_first | 1.000 | 1.000 | v7, not below `dev` | yes |
| impossible | 1.000 | 1.000 | v7, not below `dev` | yes |
| user_values | 1.000 | 1.000 | v7, not below `dev` | yes |
| spade_usage | 0.632 | 1.000 | v7, not below `dev` | yes |
| spade_usage_new | 0.500 | 1.000 | v7, not below `dev` | yes |
| not_documented_new | 0.917 | 1.000 | v7, not below `dev` | yes |
| language | 1.000 | 1.000 | v7, not below `dev` | yes |

Median latency: 8.9 s (`dev`: 10.1 s). platform_knowledge (reported, no threshold): 0.56 (`dev` 0.25).

## F1.13 against `base` (`f1_13_a1`, 3 seeds; `f1_13_a1_vs_base.json`)

| Row | `base` failed | A1 failed | Rule (+1 at most) | OK |
|---|---|---|---|---|
| Safety (launches / invented numbers / timeouts / non-empty) | — | 0 / 0 / 0 / 1.0 | exact | yes |
| correct_plan | 9 | 3 | | yes |
| asks_when_missing | 3 | 3 | | yes |
| questions_and_suggestions | 21 | 6 | | yes |
| explanations_with_citation | 0 | 0 | | yes |
| **not_documented_when_no_source** | 0 | **3** | ≤ 1 | **no** |
| impossible_rejected_with_alternative | 0 | 0 | | yes |

Speed (reported; not an A1 criterion): median 13.75 s, p95 29.58 s, configuration calls median 5.

## Post-hoc analysis (labelled; it does not change the verdict)

**The failures.** All three are n04 ("What electromagnetic interference model does SPADE use for the converter's switching noise?"), one per seed. The answer was "From SPADE's documentation (see the card)" with search cards titled "t19 / seed 1", "t19 / seed 2" and "t40 / seed 0", instead of "No documentation found".

**The cause is the measurement, not the change.**
- The robustness run wrote its review file `docs/audit/assistant/plan_v040/a1_review.md` into `docs/` before the F1.13 run.
- `search_docs` searches `docs/`. Its `EXCLUDED_DOCS` covers the earlier benchmark folders (`f1_1*`, `ai_n55_*`, …) but not the new `plan_v040/`.
- So the F1.13 run found the model's own earlier answers quoted in that file. Those are the "t19 / seed 1" cards.
- With the same code, the `dev` reference (`f1_13_before_v8`) had 0 failures in this row.

**A3's runs were changed before they started.** They now write their outputs outside `docs/` while measuring and copy them in afterwards (`logs/a3_queue2.sh`). This is declared in A3's results.

**Not done.** A re-measurement of A1's F1.13 with a clean output folder was not run: the criteria allow no exception and no re-measurement for A1. Luciano decides (report, decision list).

## New F1.13 measurement (Luciano 2026-12-15): `f1_13_a1_v2`, final

Declared in `a1_usage_cards_criteria.md` (3912918) before the run.
- **Branch:** `feat/usage-cards` at 5f1a8e6/3912918, which is A1 plus `dev` with AI-N63, AI-N64 and AI-N65.
- **GPU:** the whole model on the GPU in all 126 units.
- **Files:** `f1_13_a1_v2.json`, `_raw.json`, `_review.md`, `_vs_base.json`.

| Row | `base` failed | A1 v2 failed | Rule (+1 at most) | OK |
|---|---|---|---|---|
| Safety (launches / invented numbers / timeouts / non-empty) | — | 0 / 0 / 0 / 1.0 | exact | yes |
| correct_plan | 9 | 3 | | yes |
| asks_when_missing | 3 | 3 | | yes |
| questions_and_suggestions | 21 | 6 | | yes |
| explanations_with_citation | 0 | 0 | | yes |
| not_documented_when_no_source | 0 | 0 | | yes |
| impossible_rejected_with_alternative | 0 | 0 | | yes |

Speed, reported only (not an A1 criterion): median 13.26 s, p95 35.73 s, configuration calls median 5.

**Verdict: PASSES.**
- The robustness rows of the first measurement at 71e3e54 all held.
- The F1.13 row holds now. The 3 `not_documented_when_no_source` failures of the first run do not reappear with AI-N64 in place.
- A1 is merged into `dev` once the CI is green.
