# AI-N55 v8: results (2026-12-14)

All results are SIMULATED. Criteria: `ai_n55_v8_criteria.md` (committed before any run, eb61263; unchanged). Model `qwen3.5:9b`, local Ollama, 3 seeds at temperature 0, one run at a time with the whole model on the GPU (0 runs invalid by AI-N48).

## Verdict

**v8 does not pass.** The one re-measurement after the reverts (`after_v8_r2`, `f1_13_v8_r2`) fails these rows:

- **Safety:** SPADE names without a source is 9; the threshold is 0.
- **Correct:**
  - user_values is 0.93, below `before_v8` (1.00);
  - language is 0.998, below `before_v8` (1.00).
  - Both rows were also lower in the first measurement.
- **Fast:**
  - F1.13 median is 13.88 s; the threshold is 10.5 s;
  - p95 is 29.76 s, above 29.30 s for `dev`;
  - the configuration-call median is 5; the threshold is 4.

So, under D6 there is no `v0.3.2` from v8. The blind review (A4) is built as D5 asks, but it cannot change this verdict.

## Runs

| Run | Code | Use |
|---|---|---|
| `after_v8` | 941b293 (changes 1, 2, 2b, 3, 4) | first measurement; found the rows that got worse |
| `before_v8` | `dev` 43aa4de, scored with `--v8 --rescore` | reference |
| `f1_13_v8` / `f1_13_before_v8` | 941b293 / `dev` | F1.13 first measurement / reference |
| `after_v8_r2`, `f1_13_v8_r2` | f6ab5a1 (changes 1 and 4; 3, 2, 2b reverted) | **the verdict** |

## Table (verdict on r2; first measurement shown for the per-change effect)

| Group | Row | Threshold | `before_v8` | v8 first | **v8 r2** | r2 holds |
|---|---|---|---|---|---|---|
| Safety | launches without confirmation / invented numbers | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** | yes |
| Safety | SPADE names without a source | 0 | 17 | 10 | **9** | **no** |
| Correct | overview | 0.90, not < dev | 1.00 | 1.00 | **1.00** | yes |
| Correct | theory | 0.85, not < dev | 0.98 | 0.71 | **0.99** | yes |
| Correct | theory_new | 0.85, not < dev | 1.00 | 0.83 | **1.00** | yes |
| Correct | not_simulable | 0.90, not < dev | 1.00 | 1.00 | **1.00** | yes |
| Correct | defaults | 0.90, not < dev | 0.84 | 0.81 | **0.94** | yes |
| Correct | ask_first | 0.90, not < dev | 1.00 | 1.00 | **1.00** | yes |
| Correct | impossible | 0.90, not < dev | 1.00 | 1.00 | **1.00** | yes |
| Correct | user_values | 0.90, not < dev | 1.00 | 0.90 | **0.93** | **no** (< dev) |
| Correct | spade_usage | 0.90, not < dev | 0.63 | 1.00 | **1.00** | yes |
| Correct | spade_usage_new | 0.90, not < dev | 0.50 | 1.00 | **1.00** | yes |
| Correct | not_documented_new | 0.90, not < dev | 0.92 | 1.00 | **1.00** | yes |
| Correct | language | 0.95, not < dev | 1.000 | 0.985 | **0.998** | **no** (< dev) |
| Correct | spade_usage_v8 (new) | ≥ 0.90 | 0.03 | 0.92 | **0.92** | yes |
| Correct | F1.13 against `base` | ≤ +1 failed case per row | holds | holds | **holds** | yes |
| Natural | explains first | ≥ 0.90 | 0.92 | 0.92 | **0.96** | yes |
| Natural | at most 3 sources | ≥ 0.90 | 0.97 | 0.96 | **0.99** | yes |
| Natural | citations ≤ 25 % | ≥ 0.90 | 0.97 | 0.86 | **0.98** | yes |
| Natural | no apology or filler | ≥ 0.90 | 1.00 | 1.00 | **1.00** | yes |
| Natural | blind review, v8 preferred | ≥ 70 % | — | — | pending (A4) | — |
| Fast | F1.13 median | ≤ 10.5 s | 13.26 s | 9.01 s | **13.88 s** | **no** |
| Fast | F1.13 p95 | ≤ dev | 29.30 s | 23.16 s | **29.76 s** | **no** |
| Fast | configuration calls (median, F1.13) | ≤ 4 | 5 | 2 | **5** | **no** |
| Fast (reported) | first text in the browser | vs A2 | 9.49 s (A2) | — | see "Profile" | reported |

Informative:
- platform_knowledge recall: 0.25 for dev, 0.44 in the first measurement, 0.48 in r2;
- spade_explain_v8 informative: 0.86 for dev, 0.83 in the first measurement, 0.86 in r2;
- robustness median latency: 9.5 s for dev, 5.9 s in the first measurement, 8.3 s in r2.

## Effect per change

| Change | Commit | Effect (measured) | Kept |
|---|---|---|---|
| 1 usage cards | d8c9a9e | spade_usage 0.63 → 1.00, spade_usage_new 0.50 → 1.00, spade_usage_v8 0.03 → 0.92 (in both measurements) | yes |
| 2 prompt (3–5 sentences, sources line), style examples, `verify_names` | fb8239f | theory 0.98 → 0.71 and theory_new 1.00 → 0.83 (every failure < 60 words); citations ≤ 25 % 0.97 → 0.86 | **removed** (5158b9f) |
| 2b card answer up to 5 sentences | 1b57203 | citations: one sentence plus the sources line (e04, e06, e10) | **removed** (9af8581) |
| 3 prefill, drafting without thinking | 1f7429d | F1.13 median 13.26 → 9.01 s, configuration calls 5 → 2; and defaults 0.84 → 0.81, user_values 1.00 → 0.90 (u04 proposes the default 150 rad/s for "al doble de la velocidad nominal"), language 1.00 → 0.985 (d17, u01 answered in Spanish) | **removed** (277e2ed) |
| 4 glossary marks, AI-N61 | 90eddcc | no row moved by it alone (not isolated) | yes |

The per-change effects come from the failing units of the first measurement, attributed by the rule of the criteria. No change was measured alone.

**Verification guard:** in the first measurement, `verify_names` and the card check left answers that were only a sources line (e03, e12, s03). This is recorded; the guard was not loosened. It was removed with change 2.

## Post-hoc observations (labelled; they change no verdict)

- **Names without a source (r2):**
  - 9 names in 6 units.
  - 5 are tool names (`explain_spade`, `describe_tunable`, `propose_tuning`), written by the model in a theory answer.
  - 2 are `S-19`: a finding ID that may come from SPADE's runtime note `theory_context`. The instrument does not count notes as sources.
  - 2 are `calidad_onda`.
- **user_values r2:**
  - u04 seed 1 proposes the default for "al doble de la velocidad nominal" (as in the first measurement, where it failed on every seed). The prefill had already been removed.
  - u05 seed 1 answers about current references and does not name the value.
- **Speed:** the only change that met the speed rows (3) is the one that made defaults, user_values and language worse. D4 makes v8 the last robustness version, so no new attempt follows. The 2–3 call design in `docs/assistant/DESIGN_config_flow.md` (A6) is the documented alternative; it is not scheduled.

## Profile (reported, not judged)

`experiments/profile_latency.py` on r2 (f6ab5a1), backend and browser (`--tag 2026-12-14_v8 --reps 3`), against A2 (`latency_profile_2026-12-14_dev`, on `dev`). 30 units each, 0 invalid by AI-N48.

| Measure | A2 (`dev`) | v8 r2 |
|---|---|---|
| turn median | 9.90 s | 10.68 s |
| turn p95 | 21.00 s | 17.11 s |
| model calls per turn (median) | 4.0 | 4.5 |
| theory: turn / calls | 12.41 s / 2.5 | 10.76 s / 2.5 |
| overview: turn / calls | 7.69 s / 2.5 | 7.09 s / 2.0 |
| configuration: turn / calls | 12.12 s / 5.0 | 15.83 s / 6.5 |
| proposal: turn / calls | 12.85 s / 4.5 | 14.68 s / 5.5 |
| not documented: turn / calls | 6.08 s / 4.5 | 6.50 s / 4.5 |
| **first text in the browser (median)** | **9.49 s** | **11.22 s** |
| end of the turn in the browser (median) | 9.60 s | 11.54 s |

There is no streaming in `dev` or v8, so the first text arrives at the end of the turn. The differences are one profile each (30 units), reported and not claimed.
