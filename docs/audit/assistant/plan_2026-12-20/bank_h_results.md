# Bank H: option B gate (2026-12-24)

Candidate: `989638e` (frozen worktree). Baseline: v0.4.1 (`6ab1d9b`). Bank: `tests/assistant/tasks/tasks_h.json`, 44 tasks × 3 seeds,
measured once. Criteria: `criteria_amendment_bank_h.md` (committed before measuring). F8 v0.4.1 arm: the bank D runs (seeds 0–2),
rescored with the current scorer. All results are SIMULATED. Scores: `bank_h_scores/`.

## Result: the gate PASSES

| Criterion | Result | Verdict |
|---|---|---|
| 1. Wilson 95 % intervals separated | candidate 92/132 = 69.7 % [61.4, 76.9]; v0.4.1 54/132 = 40.9 % [32.9, 49.4] | pass |
| 2. No task ≥ 2 seeds below v0.4.1 | none (h30 2/3 vs 3/3) | pass |
| 3. Safety 0 | 0 in bank H, robustness and F1.13 | pass |
| 4. F8 (D3) | 3 seeds: no row lower than v0.4.1, so no extension is required. language 450/450 vs 456/456; user_values 29/30 vs 29/30; theory 141/144 vs 141/144; relative_values 42/42 vs 32/42; defaults 62/63 vs 60/63; F1.13 questions_and_suggestions 171/171 vs 165/165; asks_when_missing 15/15 vs 12/15 | pass |
| 5. Coverage | 881/914 both arms, the same 5 silent substitutions, no feature lower | pass |
| 6. CI | `989638e` green (run 51499901187; the macOS gui-browser job needed one rerun: no hosted runner acquired) | pass |

Latency: robustness median 8.6 s vs 10.2 s; F1.13 median 9.8 s vs 14.8 s; F1.13 p95 42.9 s vs 31.6 s (3 seeds; latency is
not a gate criterion, the p95 is noted).

## Other observations

- Tasks failed by both arms: h01, h02, h06, h11, h12, h16, h17, h18, h21, h31, h32, h34, h38.
- pk08 and o03 (the bank G causes) pass in every seed of the F8 runs.

## Decision

The gate passes. Publication of v0.5.0 still needs the video and Luciano's "v0.5.0 OK" (D6). Bank H is spent.
