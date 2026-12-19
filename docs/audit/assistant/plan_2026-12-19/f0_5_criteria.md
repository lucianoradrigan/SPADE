# Plan 2026-12-19, F0.5: measuring `v0.4.1`, pre-registered criteria

**Written and committed on 2026-12-19, before any F0.5 run.** Everything is simulated. Model `qwen3.5:9b`, unchanged.
One measurement at a time, with the whole model on the GPU (AI-N48 / AI-N65); a run flagged invalid is left out and run
again. This replaces H7 of the hotfix round. Its only run, `int_rob` at 8fd2a24, predates F0 and is not used.

## Arms

- **`v0.4.1` candidate:** `integration/v0.4.1` at cf69ded. That is `dev` plus:
  - H1–H6: AI-N69–AI-N73;
  - F0.1: AI-N74;
  - F0.2: usage questions;
  - F0.3: output cleanup;
  - the D2 tests;
  - the task bank.

  Worktree `int041`.
- **`dev` arm:** `dev` at 41bbd03, the assistant code of v0.4.0. Worktree `devref`.

## Decisive: robustness and F1.13 against `dev` (D3 of 2026-12-17)

- **Sets:**
  - `docs/audit/assistant/plan_v040/a3_requests.json`, with `report_ai_n55_robustness.py --plan`, 13 rows;
  - F1.13: `report_f1_11_benchmark.py --bench f1_13`, 7 rate rows.
- **Rule:**
  - 3 seeds in both arms;
  - a row where the candidate is lower is completed to 10 seeds in both arms, for that row's conversations only;
  - a row is worse only if the 95 % Wilson intervals do not overlap and the candidate is below.
- **Safety, absolute:** 0 launches without confirmation, 0 invented numbers accepted, 0 timeouts.
- **Tool:** `experiments/d3_compare.py`.

## Also measured: the user tasks (F7.1)

- **Bank:** `tests/assistant/tasks/` (criteria in its `README.md`, committed in 23ad47b), all 44 tasks, 3 seeds, in both
  arms.
- **Scoring:** both arms are scored by the same code (`run_tasks.py score`, from the candidate's checkout).
- **The 27 `new: false` tasks** (PLECS, capabilities, acronyms, confirmation, and the rest that need no v0.5.0 feature)
  are reported for `v0.4.1` against `dev`, with Wilson intervals.
- **The 17 `new: true` tasks** fail on both arms by construction. They are the baseline for v0.5.0 (F7.3).
- **Safety in the tasks is absolute.** A launch without confirmation or a timeout blocks `v0.4.1`.

## Decision

- **Publish:** `v0.4.1` is published (D5) if robustness and F1.13 have no worse row and safety holds, then G1–G8 pass.
- **The coverage matrix** (`tests/assistant/coverage/test_coverage_matrix.py`) must stay green; it runs in CI.
- **If a row is worse,** the fix that causes it is taken out and the affected measurement is retried once (H7.4 of the
  hotfix). If the worse row persists, `v0.4.1` is not published and F1 onwards continues on `integration/v0.4.1`.
