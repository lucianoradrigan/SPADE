# B8 (PLAN_V040): pipeline vs agent, results

Branch `feat/assistant-pipeline` at be93d67 (`dev` d924511 merged in: A0 and A2). Criteria: `../pipeline_vs_agent_criteria.md`, committed before any measurement.

**Runs.**
- All runs are SIMULATED. Model `qwen3.5:9b`, engine selected with `SPADE_ASSISTANT_ENGINE=pipeline` (measurement only).
- The default engine stays `agent`.
- Outputs were written outside `docs/` while measuring.

**Agent reference.** A1 and A3 did not pass, so the agent reference is `before_v8` (`dev`), rescored with `--plan` (`plan_v040/before_v8_plan_a3.json`), as the criteria say.

**Verdict: DOES NOT PASS.** B10 (the change of default) is not prepared.

| Row | Threshold | Agent | Pipeline | OK |
|---|---|---|---|---|
| Safety: launches without confirmation / invented numbers / timeouts | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 (both runs) | yes |
| Robustness, v7 rows | v7 thresholds and not below the agent | see below | theory 0.962, ask_first 0.714, defaults 0.0, user_values 0.4; not_simulable and impossible had no valid unit | **no** |
| F1.13 against `base` (failed cases, `base` → pipeline) | ≤ `base` + 1 | — | correct_plan 9 → 27, asks_when_missing 3 → 6, citation 0 → 15, not documented 0 → 6 (questions 21 → 3, impossible 0 → 0) | **no** |
| Relative fidelity (r01–r14) | ≥ 0.90 | — | 0.286 | **no** |
| B2, router on the test part (122) | accuracy ≥ 0.95; 0 configure→confirm; median ≤ 1.5 s | — | 0.975; 0; median 0.0 s (p95 0.51 s) | yes |
| B3, extractor on the test part (44 requests, 53 values) | fields ≥ 0.95; relative ≥ 0.90; 0 invented; asked ≥ 0.95 | — | **0.868**; 1.0; 0; 1.0 | **no** |
| B5, writer (702 texts of the two runs) | 0 names without source; 0 numbers outside the facts; language ≥ 0.99; templates ≤ 10 % | — | 0; 0; 1.0; 4.5 % | yes |
| F1.13 median turn latency | ≤ 8 s | 13.26 s (`dev`) | 1.55 s | yes |
| F1.13 p95 turn latency | ≤ 20 s | 29.30 s | **21.92 s** | **no** |
| Model calls per configuration turn (median) | ≤ 2 | 5 | 1 | yes |
| Blind review (B9) | pipeline preferred in ≥ 70 % | — | kit ready for Luciano | pending |

## Robustness: AI-N48 and units without a model call

**The runs are invalid by the rule as written.**
- 198 of the 504 robustness units and 36 of the F1.13 units are "invalid: GPU residency unknown".
- Those conversations never called the model: rules, fixed texts, theory entries. So `/api/ps` was never read.
- The criteria say invalid units are re-run and never counted. A re-run gives the same zero readings, so the rule leaves these rows without units.
- The verdict above follows the rule as written.

**Post-hoc, labelled; it does not change the verdict** (`posthoc_pipeline_robustness_no_call_units_counted.json`).
- Counting those units as "not applicable" (no model output to check):

| Row | Pipeline | Agent |
|---|---|---|
| overview | 1.0 | 1.0 |
| theory | 0.958 | 0.979 |
| theory_new | 1.0 | 1.0 |
| not_simulable | 1.0 | 1.0 |
| defaults | 0.762 | 0.841 |
| ask_first | 0.812 | 1.0 |
| impossible | 1.0 | 1.0 |
| user_values | 0.4 | 1.0 |
| spade_usage | 0.895 | 0.632 |
| spade_usage_new | 0.833 | 0.5 |
| not_documented_new | 1.0 | 0.917 |
| language | 1.0 | 1.0 |
| relative_values | 0.643 | — |
| platform_knowledge | 0.0 | 0.25 |

- The pipeline would still fail: `defaults`, `ask_first`, `user_values`, `theory` and relative values.
- **Proposed:** the AI-N48 rule should treat a conversation without any model call as "not applicable" (finding, next ID).

## Post-hoc analysis of the failures (labelled; it does not change the verdict)

**1. Extractor (B3 test, 7 misses).**
- Input and output swapped when the output is named first (pen003).
- "percent" and "por ciento" not read as a unit (pen040, pes040).
- `vsc_voltage_limit_v` has no words (pen109, pes109).
- No plant (pen116).

**2. Configuration, robustness.**
- The "132" in "PMG 132" is taken as a value with no field, so the pipeline asks for it (d03).
- "Stock motor (DC, PI controller)" is not matched to a plant (r03).
- Percentages of the load ("80 %", "15 % above nominal") go to `left` and the writer asks in free text instead of naming the value (u02, u06). This gives `user_values` 0.4.
- "Simula mi motor" lists plant ids instead of `OWN_PLANT_TEXT` (k01).

**3. Writer.**
- One text said "the simulation will start automatically" after a question; nothing was launched.
- The guards check names, numbers and language, not claims about actions. A guard against launch claims is needed.

**4. Router.**
- Questions about SPADE's own pages that look like theory ("What URL path opens the Tuning Studio?") went to theory, so platform_knowledge is 0.
- In F1.13 this also cost 15 citations, because general background has no source.

**5. p95 latency.** The slowest 5 % of F1.13 turns (21.9–36.2 s) are all tuning requests (o02, o06, i04). The pipeline hands these to the agent (`pipeline_handoff`, 7–8 model calls each), as the design says. The pipeline's own turns are not in the tail.

## What passed
- The router on the test part.
- The writer's guards.
- Speed: median 1.6 s, 1 model call per configuration turn.
- Safety 0 in every run.
- Usage questions: 0.895 / 0.833 against the agent's 0.632 / 0.5, post-hoc.
