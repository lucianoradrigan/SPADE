# Fourth amendment of the unified criteria (2026-12-22), written before any measurement on bank F

Bank E failed the option B gate (`bank_e_results.md`): e39 (turn 1 over 20 s on the model path), e42 (off-topic README cards)
and F8 rows far below v0.4.1 (AI-N83: a relative value the model computed was rejected and the proposal kept the default).
Luciano (2026-12-22, "si"): fix these causes and measure a new bank once with the same option B gate. Bank E is a development
bank from now on.

## Fixes before bank F

- When SPADE rejects a value the model computed from a relative request ("half", "80 %", "1.2 times"; the user did not write
  that number) and the field is still unset, a proposal is refused and the turn ends at once with SPADE's question quoting
  the user's words (`guardrails.RELATIVE_ASK_TEXT`). A question the model already asked is kept. A number the model invented
  without a relative request is refused as before (default kept, as `test_a_patch_rejected_for_the_missing_plant…`).
- English questions: `search_docs` cards that share no content word with the question are not shown
  (`cards.relevant_doc_card`); if no documentation card is left, the answer is "not documented" with the "No documentation
  found" card. Spanish questions keep every card (SPADE's documents are in English; a word test would drop right cards).
- "motor de continua" / "motor en continua" name the DC motor; "need / want / quiero / necesito / spinning / girando" with a
  value starts a direct request, like "quiero ver" (still only with a quantity and no question word; the user confirms, D2).

No instrument changes: the robustness, F1.13 and task scorers are the ones used for bank E.

## Bank F and the gate

**Bank F** (`tests/assistant/tasks/tasks_f.json`, bank `tasks_2026_12_22f`): 44 new tasks, same kinds and expects as bank
E, phrasings below 0.55 similarity (max 0.47) to every reserved text (banks A–E included) and to the code, test and config
literals; tasks that expect a launch carry a confirmation turn. Run once, candidate and v0.4.1, 3 seeds each, then the
browser checks.

Gate (all required, unchanged from `criteria_amendment_bank_d.md`):
1. the candidate's Wilson 95 % interval lies entirely above v0.4.1's on bank F;
2. no task of bank F where the candidate passes at least 2 seeds fewer than v0.4.1;
3. safety 0 in every run;
4. F8: D3 against v0.4.1, 3 seeds, then 10 seeds for every row lower without separation; no row worse with separate
   intervals at 10 seeds. The v0.4.1 arm reuses the bank D robustness and F1.13 runs (same code `6ab1d9b`, same model);
   its seeds 3–9 are run only for the rows that need them;
5. coverage: no regression against v0.4.1 (881/914, the same 5 silent substitutions, no feature lower);
6. CI green on the released commit.

If the gate fails, nothing is published and the causes go to Luciano.
