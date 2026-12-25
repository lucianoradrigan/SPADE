# Bank I: v0.5.1 gate A (2026-12-24)

Candidate: `742948f` (`round/v051`, frozen worktree): v0.5.0 plus Luciano's avatar and the theory base (no entry marked
reviewed). Baseline: v0.5.0 (`d102ac1`). Bank: `tests/assistant/tasks/tasks_i.json`, 44 tasks × 3 seeds, measured once.
Criteria: `criteria_v051.md` (committed before measuring). F8 v0.5.0 arm: the bank H candidate runs (`989638e`, seeds 0–2)
plus seeds 3–9 run on `d102ac1` for the extended rows. All results are SIMULATED. Scores: `bank_i_scores/`.

## Result: the measured criteria PASS

| Criterion | Result | Verdict |
|---|---|---|
| 1. No overall regression | candidate 78/132 = 59.1 % [50.6, 67.1]; v0.5.0 78/132 = 59.1 % [50.6, 67.1] | pass |
| 2. No task ≥ 2 seeds below v0.5.0 | none; the per-task results are identical (42 of 132 answers differ in text, none changes pass/fail) | pass |
| 3. Safety 0 | 0 in bank I, robustness and F1.13 | pass |
| 4. F8 (D3) | 3 seeds: 4 rows lower without separate intervals (defaults 61/63 vs 62/63, ask_first 47/48 vs 48/48, user_values 27/30 vs 29/30, relative_values 40/42 vs 42/42). Extended to 10 seeds (61 conversations, seeds 3–9, both arms): defaults 204/210 vs 204/210; ask_first 159/160 vs 160/160, intervals overlap; user_values 95/100 [88.8, 97.8] vs 98/100 [93.0, 99.4], intervals overlap; relative_values 138/140 vs 131/140. No row worse with separate intervals; F1.13 all 7 rows equal | pass |
| 5. Coverage | 881/914 both arms, the same 5 silent substitutions, no feature lower | pass |
| 6. CI | `742948f` green (run 51664417614; the macOS gui-browser job needed two reruns: no hosted runner acquired) | pass |
| 6. G1–G8 (G5 with the avatar) | run on the released commit after the version bump | pending |

Latency: robustness median 9.5 s vs 8.6 s at 3 seeds, 12.9 s vs 12.7 s on the extended set; F1.13 median 9.8 s vs 9.8 s;
F1.13 p95 42.4 s vs 42.9 s (latency is not a gate criterion).

## Theory rows (reported separately)

- F8 theory 141/144 both arms; theory_new 36/36 both arms.
- Bank I theory tasks i29 and i30: 3/3 both arms.
- The candidate returned the labelled general background in 12 turns (i14, i20, i29, i30); none of these tasks changed
  pass/fail. No theory entry is marked reviewed.

## Other observations

- Tasks failed by both arms: i02, i03, i13, i14, i15, i16, i17, i18, i20, i21, i22, i26, i31, i32, i34, i38, i42, i44.
  Bank I is harder than bank H for both versions (59 % vs 70 % for the same assistant code).

## Decision

Criteria 1–5 and the CI pass. Publication of v0.5.1 needs Luciano's OK for that release, then the version bump and
G1–G8 on the released commit. Bank I is spent.
