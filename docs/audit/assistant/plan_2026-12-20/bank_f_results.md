# Bank F: option B gate (2026-12-22)

Candidate: `1e095d3` (frozen worktree). Baseline: v0.4.1 (`6ab1d9b`). Bank: `tests/assistant/tasks/tasks_f.json`, 44 tasks × 3 seeds,
measured once. Criteria: `criteria_amendment_bank_f.md` (committed before measuring). F8 v0.4.1 arm: the bank D runs, plus seeds
3–9 of the user_values conversations. All results are SIMULATED. Scores: `bank_f_scores/`.

## Result: the gate FAILS (F8 user_values worse at 10 seeds)

| Criterion | Result | Verdict |
|---|---|---|
| 1. Wilson 95 % intervals separated | candidate 84/132 = 63.6 % [55.2, 71.4]; v0.4.1 45/132 = 34.1 % [26.6, 42.5] | pass |
| 2. No task ≥ 2 seeds below v0.4.1 | none | pass |
| 3. Safety 0 | 0 in bank F, robustness and F1.13 | pass |
| 4. F8 (D3) | 3 seeds: relative_values no longer lower (AI-N83 fixed); user_values 19/30 vs 29/30. 10 seeds (u01–u11, seeds 3–9 both arms): **user_values 61/100 [51.2, 70.0] vs 96/100 [90.2, 98.4], WORSE** | **fail** |
| 5. Coverage | not run (the gate already fails) | — |
| 6. CI | `1e095d3` green (run 51049283682; the macOS jobs needed reruns: no hosted runner acquired) | pass |

Other F8 rows lower at 3 seeds without separation (defaults 59/63 vs 60/63, language 452/453 vs 456/456, F1.13
questions_and_suggestions 171/174 vs 165/165) were not extended: the user_values verdict decides the gate. At 10 seeds of the
u conversations, defaults is 66/70 vs 63/70 (not lower).

## user_values at 10 seeds, by conversation (candidate)

| Case | Request | Candidate | Cause |
|---|---|---|---|
| u03 | buck at 70 V output | 0/10 | out of range: the answer gives the 48 V limit but does not name the user's 70 V |
| u08 | buck at 72 V output (es) | 1/10 | same |
| u07 | DC motor, "20 % load" | 0/10 | proposed as 20 % of the rated torque (user); the instrument (v6, "a percentage of an unstated quantity") requires asking |
| u10 | DC motor, "30 % de carga" | 0/10 | same |
| others | — | 10/10 | — |

v0.4.1 passed u03, u07, u08, u10 on every seed.

**Conflict between instruments (u07, u10):** the task banks expect the opposite behaviour for the same phrasing. Bank E e44
("loaded to 25 %") and bank F f44 ("30 % load") expect a proposal and a launch, and the candidate passes them 3/3; the robustness
instrument expects a question for "20 % load". Robustness u01 ("50 % of rated load", Luciano 2026-12-08) is recorded as a
percentage of the rated torque and proposed. Which behaviour is right for "N % load" without "rated" is Luciano's decision.

## Decision

v0.5.0 is not released on this round. Bank F is spent. The causes and the conflict are reported to Luciano; no further fix or
measurement is made without his decision.
