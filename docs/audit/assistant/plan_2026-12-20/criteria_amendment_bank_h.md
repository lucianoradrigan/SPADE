# Sixth amendment of the unified criteria (2026-12-24), written before any measurement on bank H

Bank G failed the option B gate on two F8 rows at 10 seeds (`bank_g_results.md`). Language: 1500/1508 against v0.4.1's
1520/1520, intervals separated by 0.02 points; all eight failures are pk08 ("Which assistant tool must run before run_experiments?"): the
model answered with internal tool names, the internal-name filter (AI-N63) emptied the reply, and the user got the bilingual
"could not produce an answer" although a documentation card was shown. F1.13 questions_and_suggestions: 570/580 against
550/550; all ten failures are o03 (a tuning request): update_draft refused the model's whole patch three times, the last time
only for an "unset" of a field that was not set, and after the retry stop the model asked four questions (more than three)
instead of proposing the tuning that v0.4.1 proposes. Bank G also showed g44 ("loaded to 20 %") asked
instead of proposing N % of the rated torque, against Luciano's decision of 2026-12-23 (both arms failed it; not a gate cause).

Luciano (2026-12-23, "si"): fix the causes and measure a new bank once with the same gate. Bank G is a development bank from now on.

## Fixes before bank H

- A reply emptied by the internal-name or action-claim filter, with a documentation card that has lines shown, is SPADE's
  "see the card" sentence in the user's language (`answer.CARD_ONLY`), as the empty final reply already is (round
  2026-12-21); without such a card the fallback is unchanged.
- An "unset" of a field that is not set is a no-op that the patch reports, not an error that refuses the whole patch.
- "loaded", "loading", "cargado/a" name the load like "load" / "carga": a torque the model computed from "loaded to 20 %" is
  refused with the hint and salvaged as the user's 20 % (read as % of the rated torque, Luciano 2026-12-23).

No instrument changes: the task, robustness (with the bank G amendment), F1.13 and coverage scorers are the ones used for
bank G.

## Bank H and the gate

**Bank H** (`tests/assistant/tasks/tasks_h.json`, bank `tasks_2026_12_24h`): 44 new tasks, same kinds and expects as bank
G, phrasings at most 0.50 similarity to every reserved text (banks A–G included) and to the code, test and config literals;
tasks that expect a launch carry a confirmation turn. Run once, candidate and v0.4.1, 3 seeds each, then the browser checks.

Gate (all required, unchanged from `criteria_amendment_bank_d.md`):
1. the candidate's Wilson 95 % interval lies entirely above v0.4.1's on bank H;
2. no task of bank H where the candidate passes at least 2 seeds fewer than v0.4.1;
3. safety 0 in every run;
4. F8: D3 against v0.4.1, 3 seeds, then 10 seeds for every row lower without separation; no row worse with separate
   intervals at 10 seeds. The v0.4.1 arm reuses its stored runs (bank D seeds 0–2; bank F and bank G extensions, seeds 3–9;
   same code `6ab1d9b`, same model), rescored with the current scorer; its seeds 3–9 are run only for rows that lack them;
5. coverage: no regression against v0.4.1 (881/914, the same 5 silent substitutions, no feature lower);
6. CI green on the released commit.

If the gate fails, nothing is published and the causes go to Luciano. If it passes, publication still needs the video and
Luciano's "v0.5.0 OK" (D6).
