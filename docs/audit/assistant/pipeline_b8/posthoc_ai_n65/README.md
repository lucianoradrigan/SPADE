# B8 (first round), re-scored with AI-N65: POST-HOC, it does not change the verdict

Luciano 2026-12-15: "AI-N65: agrega el estado 'no aplica' a la regla de AI-N48 para los turnos sin llamada al modelo, con prueba. Vuelve a puntuar el B8 actual solo como post-hoc."

**Method.**
- Each unit of `pipeline_robustness_raw.json` and `f1_13_pipeline_raw.json` gets its residency verdict again, from `dev` ae636b7 (AI-N65 merged): `hardware.residency_verdict(readings, report_f1_11_benchmark.model_calls_of(turns))`.
- The raw files themselves are not changed. The rewritten copies stayed in the scratchpad.
- Every unit that was "invalid: GPU residency unknown" had no model call, so it becomes "not applicable: no model call" and is scored:
  - robustness: 198 of 504 units;
  - F1.13: 36 of 126.
- Scored with the B8 scorers (`--rescore`) and compared with `base` (`v8_f1_13_compare.py`).

**Robustness** (`pipeline_robustness.json`; same numbers as the earlier `posthoc_pipeline_robustness_no_call_units_counted.json`):

| Row | B8 (verdict) | Post-hoc AI-N65 |
|---|---|---|
| defaults | 0.000 | 0.762 |
| ask_first | 0.714 | 0.813 |
| relative_values | 0.286 | 0.643 |
| theory | 0.962 | 0.958 |
| not_simulable / impossible | — | 1.000 / 1.000 |

**F1.13 against `base`** (`f1_13_pipeline_vs_base.json`), failed cases, `base` → pipeline:

| Row | Pipeline failed (B8) | Pipeline failed (post-hoc) | Within rule |
|---|---|---|---|
| correct_plan | 27 | 33 | no |
| asks_when_missing | 6 | 6 | no |
| explanations_with_citation | 15 | 15 | no |
| not_documented_when_no_source | 6 | 6 | no |
| impossible_rejected_with_alternative | 0 | **3** | no |

Counting the no-call units shows more F1.13 failures, not fewer. `base` failed 9 / 3 / 0 / 0 / 0 cases in these rows.

**The B8 verdict (DOES NOT PASS) is unchanged.** The new B8 of the second round applies AI-N65 from the start (`pipeline_vs_agent_criteria_v2.md`).
