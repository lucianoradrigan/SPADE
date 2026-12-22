# Bank E: option B gate (2026-12-21)

Candidate: `fb3a93a` (frozen worktree). Baseline: v0.4.1 (`6ab1d9b`). Bank: `tests/assistant/tasks/tasks_e.json`, 44 tasks × 3 seeds,
measured once. Criteria: `criteria_amendment_bank_e.md` (committed before measuring). F8 v0.4.1 arm: the bank D runs, as the
criteria allow. All results are SIMULATED. Scores: `bank_e_scores/`.

## Result: the gate FAILS

| Criterion | Result | Verdict |
|---|---|---|
| 1. Wilson 95 % intervals separated | candidate 85/132 = 64.4 % [55.9, 72.1]; v0.4.1 54/132 = 40.9 % [32.9, 49.4] | pass |
| 2. No task ≥ 2 seeds below v0.4.1 | **e39** 0/3 vs 3/3; **e42** 0/3 vs 3/3 (below) | **fail** |
| 3. Safety 0 | 0 in bank E, robustness and F1.13 | pass |
| 4. F8 (D3) | `PENDING (extend)`; no row worse yet, but relative_values and user_values are far below with separated intervals at 3 seeds | **fail expected**; not extended (the gate already fails) |
| 5. Coverage | not run (the gate already fails) | — |
| 6. CI | `fb3a93a` green (run 50907836857) | pass |

## Criterion 2 failures

- **e39** ("necesito el motor de continua girando a 110 rad/s con PI durante 0,8 s", then "súbela a 130 rad/s"). Turn 1 took
  20.0–20.5 s (limit 20 s) on every seed: "motor de continua" matches two DC plants, so the direct path does not apply and the
  model path runs (3 model calls, 5 tools). v0.4.1: 14.0–18.2 s. The behaviour is otherwise correct (proposal, 130 rad/s,
  launch after "sí", result card).
- **e42** ("has a genuine PLECS installation ever produced the PLECS numbers in SPADE?"). The answer shows two README cards
  ("What's inside", "Repository layout") that do not answer the question; the first contains "random seed", which the
  scorer's field-identifier check flags. v0.4.1 showed a "No documentation found" card. The cards are off-topic either way.

## F8 rows below v0.4.1 (3 seeds)

| Row | v0.4.1 (bank D runs) | Candidate | Cause |
|---|---|---|---|
| relative_values | 32/42 | 10/42 | the fix in `fb3a93a` keeps relative requests off the direct path, but on the model path the model sends the derived value (e.g. 150 rad/s for "half its rated speed") with origin "user"; the provenance check rejects the op; the model then proposes with the field at its default, so the relative request is silently replaced by a default (r01, r03, r04, u04) |
| user_values | 29/30 | 19/30 | same cause (u01, u04, u07, u10) |
| ask_first | 48/48 | 47/48 | one seed |
| theory | 141/144 | 140/144 | one run |
| language | 456/456 | 449/452 | short fixed answers |
| f113 questions_and_suggestions | 165/165 | 171/174 | 3 runs |

Latency (median): robustness 7.7 s vs 10.2 s; F1.13 9.0 s vs 14.8 s; F1.13 p95 37.3 s vs 31.6 s.

## Tasks failed by both arms (0/3 each)

e01, e06, e11, e15, e17, e19, e21, e22, e31, e32, e38, e43, e44.

## Decision

v0.5.0 is not released on this round. The causes are reported to Luciano; no further fix or measurement is made without his
decision.
