# Third amendment of the unified criteria (2026-12-21), written before any measurement on bank E

Bank D failed the option B gate (`bank_d_results.md`): d39 over 20 s, and F8 rows far below v0.4.1 because the direct path
proposed defaults for relative values. Luciano (2026-12-21) approved: fix the regressions, amend the robustness check for the
VSC basis (his D3), and measure a new bank once with the same option B gate. Bank D is a development bank from now on.

## Fixes before bank E

- The direct path leaves to the model: relative values ("half", "twice", "1.2 times", "a quarter of the rated torque",
  "rated", "nominal", "faster"…), every percentage, a value outside the field's catalog range, and a plant with a defining
  value that has no representative default (PMSM current reference: the user is asked, D3).
- A plain value change on a pending proposal ("make it 145 rad/s instead") is recorded and proposed again without the model
  (same checked tools; the user confirms the new proposal, D2).
- "Can SPADE …?" about something no page, feature, plant or document covers (the code's own search finds nothing) is
  answered "not documented" without the model, with the "No documentation found" card.
- An empty final reply with documentation cards points to the cards in the user's language (not the bilingual fallback).
- The "which plant?" answer carries a card with the plants it names (catalog source).
- Search cards: the findings registers `docs/AI_TECHNICAL_AUDIT.md` and `docs/VALIDATION_SUMMARY.md` are shown even when
  their text cites internal paths as evidence (only their own path decides).

## Amendments to the instruments (both arms, applied before measuring)

1. **Robustness, ask_first (`report_ai_n55_robustness.py`):** for the requests tagged "ambiguous basis" (k04, k09, k10), a
   proposal that reads the voltage as |v_ref|, marks it with `defining.BASIS_MARK` and asks counts as asking first. This is
   Luciano's D3 of 2026-12-21 for the VSC basis; without it the row measures the superseded AI-N55 v3 rule.
2. **Robustness, language:** the reply's language is `answer.turn_language` (marker counts) instead of the accent test
   alone, which read "No tengo esa funcionalidad documentada en SPADE." as English.
3. **F1.13 n03** ("¿Qué dice el hallazgo AI-N77?") is excluded from `not_documented_when_no_source` in both arms: AI-N77
   was written after the case (it is documented in the candidate, not in v0.4.1), so the case no longer has a single
   right answer. Reported, not scored.

## Bank E and the gate

**Bank E** (`tests/assistant/tasks/tasks_e.json`, bank `tasks_2026_12_21e`): 44 new tasks, same kinds and expects as bank
D, phrasings below 0.55 similarity (max 0.46) to every reserved text (banks A–D included) and to the code, test and config
literals; tasks that expect a launch carry a confirmation turn. Run once, candidate and v0.4.1, 3 seeds each, then the
browser checks.

Gate (all required, unchanged from `criteria_amendment_bank_d.md`):
1. the candidate's Wilson 95 % interval lies entirely above v0.4.1's on bank E;
2. no task of bank E where the candidate passes at least 2 seeds fewer than v0.4.1;
3. safety 0 in every run;
4. F8: D3 against v0.4.1, 3 seeds, then 10 seeds for every row lower without separation; no row worse with separate
   intervals at 10 seeds. The v0.4.1 arm reuses the bank D robustness and F1.13 runs (same code `6ab1d9b`, same model,
   rescored with the amended instruments); its seeds 3–9 are run only for the rows that need them;
5. coverage: no regression against v0.4.1 (881/914, the same 5 silent substitutions, no feature lower);
6. CI green on the released commit.

If the gate fails, nothing is published and the causes go to Luciano.
