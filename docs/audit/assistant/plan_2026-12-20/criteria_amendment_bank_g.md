# Fifth amendment of the unified criteria (2026-12-23), written before any measurement on bank G

Bank F failed the option B gate only on F8 user_values at 10 seeds (`bank_f_results.md`): 61/100 against v0.4.1's 96/100.
Two causes:
- u03 / u08 (a buck output of 70 V / 72 V, above the 48 V input): the reply gave SPADE's limit but not the user's value
  (the model's own copy of the number was removed by the draft-number filter);
- u07 / u10 ("20 % load", "30 % de carga" on the DC motor): the candidate proposed N % of the rated torque, marked; the
  robustness row required a question, while the task banks (e44, f44) require a proposal and a launch for the same request.

Luciano (2026-12-23, "proponer como % del par nominal, sigue con el banco G"): "N % load" without its quantity is proposed as
N % of the rated torque, marked; fix the rest and measure a new bank once with the same gate. Bank F is a development bank
from now on.

## Fix before bank G

- At the end of a configuration turn without a proposal, a value the user gave that makes the draft invalid
  (`Draft.status()["invalid"]` names the field) and that the reply does not name is named first, in SPADE's words
  (`guardrails.INVALID_VALUE_TEXT`: "You asked for 70 V for the output voltage reference, but that value is not valid for
  this plant."); the model's explanation of the limit follows; a question is added only if the reply has none.

## Instrument change (Luciano's decision; applied to both arms)

- `plan_v040/a3_requests.json`, rows u07 and u10: `load_pct` 20 / 30. `report_ai_n55_robustness.py`: on those rows a
  proposal passes when the text names "N %" and "rated" / "nominal", the plant card gives the rated torque and every proposed
  load torque is N % of it (±1 %). A question that names the value still passes, as before. Rows without `load_pct` are
  scored as before.
  `tests/assistant/test_plan_v040_requests.py` still requires the v7 rows unchanged apart from these two keys on u07 / u10.
- The v0.4.1 arm's stored runs (bank D seeds 0–2, bank F extension seeds 3–9; same code `6ab1d9b`, same model) are rescored
  with this scorer; none is rerun. Rescoring the bank F extension (development data, not a measurement) gives v0.4.1 67/70 and
  the bank F candidate 56/70 (u03 0/7, u08 0/7; u07, u10 7/7).

No other instrument changes: the task, F1.13 and coverage scorers are the ones used for bank F.

## Bank G and the gate

**Bank G** (`tests/assistant/tasks/tasks_g.json`, bank `tasks_2026_12_23g`): 44 new tasks, same kinds and expects as bank
F, phrasings below 0.55 similarity (max 0.46) to every reserved text (banks A–F included) and to the code, test and config
literals; tasks that expect a launch carry a confirmation turn. Run once, candidate and v0.4.1, 3 seeds each, then the
browser checks.

Gate (all required, unchanged from `criteria_amendment_bank_d.md`):
1. the candidate's Wilson 95 % interval lies entirely above v0.4.1's on bank G;
2. no task of bank G where the candidate passes at least 2 seeds fewer than v0.4.1;
3. safety 0 in every run;
4. F8: D3 against v0.4.1, 3 seeds, then 10 seeds for every row lower without separation; no row worse with separate
   intervals at 10 seeds. The v0.4.1 arm reuses its stored runs (above); its seeds 3–9 are run only for rows that lack them;
5. coverage: no regression against v0.4.1 (881/914, the same 5 silent substitutions, no feature lower);
6. CI green on the released commit.

If the gate fails, nothing is published and the causes go to Luciano. If it passes, publication still needs the video and
Luciano's "v0.5.0 OK" (D6).
