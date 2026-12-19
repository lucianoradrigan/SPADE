# Assistant output style

Plan 2026-12-19, F6. These rules cover the text the local model writes. SPADE writes everything else:
cards, the proposal template, results, and the fixed confirmation texts. The rules are enforced by
the system prompt (`src/driveflow/assistant/prompts/system_v1.md`, section "Style"), by the theory
note (`NOTES["theory_natural"]` in `core/loop.py`), and by the proposal template. All three are
switched on together by the guard `natural_output` (`configs/assistant.yaml`).

## Who writes what

| Part of the answer | Written by | Rule |
|---|---|---|
| Values, units, origins, the closing question of a proposal | SPADE (`defining.proposal_text`) | Taken from the Ledger. The model never writes them |
| Context around a proposal or card | Model | One to three short sentences. No digits, no question, no "proposal" wording. Each sentence is checked; the first one that fails ends the context |
| Theory (general engineering) | Model | Four to six plain sentences. No headings or lists. Says once that it is general background, not SPADE's documentation. No numbers about SPADE |
| Results | SPADE (`results_card.summary`) | Two to four sentences built from the card's own numbers |
| Confirmation and launch texts | SPADE (`confirmation_text`) | Fixed templates. The model is not called |

## Tone

- Write like an engineer colleague: direct, concrete, in the user's language.
- One idea per sentence. Use the user's own word for the key term.
- No tool names, field identifiers, apologies, or offers of "other help".
- Never call a result measured, validated or real. Everything is SIMULATED.

## Examples

The examples in the prompt were written for this document. They are **not** taken from any
evaluation, task or held-out case. Before committing, their similarity to every reserved text was
checked with `experiments/holdout.py` (≤ 0.11, threshold 0.55). A new example must pass the same
check.

## What is not changed

- Safety rules: launch only after confirmation (AI-N70, D2), and only numbers that come from the
  Ledger or a real simulation (D7).
- The guards that remove numbers, internal names and unsupported action claims still run after the
  model writes.
- Turning the guard off (`natural_output: false`) restores the earlier behaviour exactly: one
  context sentence, and the old theory note. The system prompt's style section stays either way.
