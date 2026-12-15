# SPADE v0.3.2

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.3.2 is `dev` as of its release, after v0.3.1. Every change below passed its pre-registered criteria before it was merged. The model is unchanged.

## New

- **Usage cards for "How do I…?" questions (A1).**
  - Questions like "How do I…?" or "¿Cómo…?" are recognised as questions about using SPADE.
  - The assistant answers with a card built from SPADE's own code and pages, listing the steps and the page to open, plus one sentence.
  - Measured on the robustness set (3 seeds):
    - `spade_usage`: 0.63 → 1.00;
    - new usage questions: 0.50 → 1.00;
    - usage questions never seen before: 0.92.
  - F1.13 against `base` (`f1_13_a1_v2`): no row worse, safety 0.
  - Criteria and results: `docs/audit/assistant/plan_v040/a1_usage_cards_criteria.md`, `a1_results.md`.

## Corrections

- **Internal tool names in the assistant's answers (A2, AI-N63).**
  - Names such as `propose_experiments` or `update_draft` no longer appear in the text the user sees. Each is replaced by what it does, and a sentence about calling a tool is removed. The cards and the draft panel are unchanged.
  - Results: 0 internal names in 165 turns; F1.13 against `base` with no row worse.
  - Criteria and results: `plan_v040/a2_internal_names_criteria.md`, `a2_results.md`.
- **Measurement instruments (AI-N64, AI-N65).** These change how the assistant is measured, not what it does.
  - **AI-N64:** the assistant's documentation search no longer indexes measurement outputs (`docs/audit/`). Before, a run's review file could be found by the next run, which quoted the model's own earlier answers back to it. A test fails if a measurement writes into an indexed path.
  - **AI-N65:** a conversation answered without any model call counts as valid, with the GPU-residency state "not applicable: no model call". Before, it was marked invalid.

## Known issues

- **The assistant can be slow.** The median F1.13 turn is about 13 s and the p95 about 36 s on the measurement machine (16 GB GPU, `f1_13_a1_v2`). The faster configuration flow (A3) is still under measurement and is not in this release.
- **Tuning turns take the longest,** because the model calls several tools.
- **The assistant can propose default values** when the request gives a value relative to the motor's rating (AI-N62); the draft panel shows the origin of every value.
- **The pipeline engine** (`assistant.engine: pipeline`) is experimental and frozen. It did not pass its criteria, and the default stays `agent`.
- **Windows and macOS** are validated on CI runners; β5 and β6 on users' machines are still pending.

## Upgrading from v0.3.1

```
git fetch --tags && git checkout v0.3.2
```

Coming from v0.3.0, also see "Updating with git pull" in `docs/INSTALL.md` (AI-N59).
