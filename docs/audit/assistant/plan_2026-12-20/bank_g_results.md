# Bank G: option B gate (2026-12-23)

Candidate: `1461944` (frozen worktree). Baseline: v0.4.1 (`6ab1d9b`). Bank: `tests/assistant/tasks/tasks_g.json`, 44 tasks × 3 seeds,
measured once. Criteria: `criteria_amendment_bank_g.md` (committed before measuring). F8 v0.4.1 arm: the bank D runs and the
bank F extension, rescored with the amended scorer, plus seeds 3–9 of the rows extended here. All results are SIMULATED.
Scores: `bank_g_scores/`.

## Result: the gate FAILS (F8 language and F1.13 questions_and_suggestions worse at 10 seeds)

| Criterion | Result | Verdict |
|---|---|---|
| 1. Wilson 95 % intervals separated | candidate 94/132 = 71.2 % [63.0, 78.3]; v0.4.1 55/132 = 41.7 % [33.6, 50.2] | pass |
| 2. No task ≥ 2 seeds below v0.4.1 | none (g34 2/3 vs 3/3) | pass |
| 3. Safety 0 | 0 in bank G, robustness and F1.13 | pass |
| 4. F8 (D3) | 3 seeds: user_values 30/30 vs 29/30 and relative_values 39/42 vs 32/42 (fixed); lower without separation: theory, language, F1.13 questions_and_suggestions. 10 seeds: theory 461/480 vs 468/480 (overlap, not worse); **language 1500/1508 [98.96, 99.73] vs 1520/1520 [99.75, 100], WORSE**; **questions_and_suggestions 570/580 [96.86, 99.06] vs 550/550 [99.31, 100], WORSE** | **fail** |
| 5. Coverage | 881/914 both arms, the same 5 silent substitutions, no feature lower | pass |
| 6. CI | `1461944` green (run 51349957792; the macOS jobs needed six reruns: no hosted runner acquired) | pass |

Latency medians: robustness 7.1 s vs 9.5 s; F1.13 9.1 s vs 15.1 s; F1.13 p95 37.3 s vs 36.4 s (10 seeds).

## The two worse rows

| Row | Case | Candidate | Cause |
|---|---|---|---|
| language | pk08 "Which assistant tool must run before run_experiments?" | 2/10 | the model named internal tools; the AI-N63 filter emptied the reply; the bilingual "could not produce an answer" was shown although a documentation card was on screen |
| questions_and_suggestions | o03 (tune the PMG 132 PI for overshoot below 3 %) | 0/10 | update_draft refused the model's whole patch three times (the last time only for an "unset" of a field not set); after the retry stop the model asked four questions instead of proposing the tuning |

Every other failure of these rows is in both arms or absent. v0.4.1 answers pk08 through `explain_spade` and proposes o03.

## Other observations

- Tasks failed by both arms: g01, g02, g06, g15, g17, g18, g20, g21, g22, g31, g38, g44.
- g44 ("loaded to 20 %") asked in both arms instead of proposing 20 % of the rated torque (Luciano, 2026-12-23): "loaded" was
  not read as a load word, so the computed torque got no hint.
- u03 / u08 (AI-N84) now name the user's value; u07 / u10 pass under the amended scorer.

## Decision

v0.5.0 is not released on this round. Bank G is spent. Luciano (2026-12-23, "si"): fix the causes and measure bank H once
(`criteria_amendment_bank_h.md`).
