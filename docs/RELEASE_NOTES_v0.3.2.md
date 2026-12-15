# SPADE v0.3.2 (draft, not released)

Everything SPADE produces is simulated. This draft lists what has passed its pre-registered criteria and is merged into `dev` (round PLAN_V040, block A). It is not published; publishing needs Luciano's OK, after v0.3.1.

## Corrections

- **Internal tool names in the assistant's answers (AI-N63).**
  - A deterministic filter removes names such as `propose_experiments` or `update_draft` from the text the user sees. The cards and the draft panel are unchanged.
  - Criteria: `docs/audit/assistant/plan_v040/a2_internal_names_criteria.md`.
  - Results (`a2_results.md`): F1.13 control against `base` with no row worse; safety 0; 0 internal names in 165 turns.
  - Model `qwen3.5:9b`, unchanged.

## Not in this release (measured, did not pass)

- **Usage cards (A1, `feat/usage-cards`).**
  - Robustness passed every row, including:
    - new usage questions: 0.917;
    - `spade_usage`: 0.63 → 1.00.
  - F1.13 failed one row: "not documented" had 3 failed cases against 0 for `base`.
  - Post-hoc: the run's own review file in `docs/` was found by the documentation search. The search now excludes those folders on the pipeline branch.
  - Waiting for Luciano's decision (`plan_v040/a1_results.md`).
- **Faster configuration with relative values (A3, `feat/fast-config`, built on A1).**
  - What passed:
    - median turn 13.3 → 7.3 s;
    - model calls per configuration turn 5 → 2;
    - relative values 0.93;
    - F1.13 against `base`.
  - What failed:
    - `defaults` 0.857 < 0.90;
    - `user_values` 0.90 < 1.00.
  - See `plan_v040/a3_results.md`.

## Process

- AI-N62, AI-N63 and S-25 are registered in the audit documents.
- macOS CI jobs cancelled for runner capacity are re-run; the workflow is unchanged (D8).
