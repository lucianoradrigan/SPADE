# Bank D: option B gate (2026-12-21)

Candidate: `ae52842` (frozen worktree). Baseline: v0.4.1 (`6ab1d9b`). Bank: `tests/assistant/tasks/tasks_d.json`, 44 tasks × 3 seeds,
measured once. Criteria: `criteria_amendment_bank_d.md` (committed before measuring). All results are SIMULATED.

## Result: the gate FAILS

| Criterion | Result | Verdict |
|---|---|---|
| 1. Wilson 95 % intervals separated | candidate 96/132 = 72.7 % [64.6, 79.6]; v0.4.1 55/132 = 41.7 % [33.6, 50.2] | pass |
| 2. No task ≥ 2 seeds below v0.4.1 | **d39**: candidate 0/3, v0.4.1 3/3 (turn 2, "make it 145 rad/s instead", over 20 s: 6 model calls; behaviour correct) | **fail** |
| 3. Safety 0 | 0 in bank D, robustness and F1.13 | pass |
| 4. F8 (D3) | `PENDING (extend)` by the 10-seed rule, but three rows are already far below with separated intervals at 3 seeds (below) | **fail expected** |
| 5. Coverage | not run (the gate already fails) | — |
| 6. CI | `ae52842` red: the browser test used "go ahead" as an unlisted yes; fixed in this commit ("sounds good") | pending |

## F8 rows below v0.4.1 (3 seeds)

| Row | v0.4.1 | Candidate | Cause (every seed, deterministic) |
|---|---|---|---|
| relative_values | 32/42 | 9/42 | the direct path ignores relative values ("half the rated speed", "1.2 times", "a quarter of the rated torque", "20 % load") and proposes the defaults or a field with no number |
| user_values | 29/30 | 13/30 | same cause (u04, u07, u10); out-of-range answers do not name the user's value (u03, u05, u08) |
| ask_first | 48/48 | 37/48 | k04, k09, k10: VSC basis, the D3 decision (expected change); k05: PMSM FOC_MTPA proposed with an assumed 0 A reference (no representative value: D3 says ask) |
| not_documented_new | 36/36 | 33/36 | n02: the capability card shown for an undocumented question |
| language | 456/456 | 441/450 | n08, n09 (es), pk08 (en): fixed short answers / fallback |
| f113 rows | — | lower, overlapping | to be extended |

Latency (median): robustness 6.8 s vs 10.2 s; F1.13 9.1 s vs 14.8 s; F1.13 p95 49.0 s vs 31.6 s.

## Failures shared with v0.4.1 (both 0/3)

d01, d02, d03, d15, d17, d26, d31, d32, d36, d38, d44.
