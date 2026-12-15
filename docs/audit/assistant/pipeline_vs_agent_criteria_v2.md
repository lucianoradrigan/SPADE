# B8, second round: `pipeline` against `agent`, pre-registered criteria

Written and committed on 2026-12-15, **before any measurement of this round's pipeline** (no run of the router's or the extractor's LLM part on the new test part, of the writer, or of the whole engine on the model since the first B8). Luciano's decisions of 2026-12-15: "un B8 nuevo, con los mismos umbrales que el B8 anterior y los criterios commiteados antes. Sin excepciones."

Everything SPADE produces is simulated. Model `qwen3.5:9b`, unchanged. The default engine stays `agent` whatever the result; a change of default needs Luciano's OK.

## What changed since the first B8 (declared)

- **Pipeline changes:**
  - the single relative-value resolver shared with the agent (`relative.resolve`);
  - the corrections of the 27 F1.13 `correct_plan` failures: sweeps, controller names with an underscore, tuning hand-off, own motor and ratings;
  - the AI-N66 guard;
  - the usage search glossary;
  - iteration on the new development part (B1 dev plus B1's first test part).
- **Request sets read while developing, declared:**
  - the failures of the first B8 in `pipeline_robustness` (a3_requests) and in `f1_13_pipeline`;
  - the nine F1.13 requests, analysed case by case at Luciano's request;
  - B1's first test part, now development.
- **New test part of B1:** `tests/assistant/pipeline/labeled_test2.yaml`, 128 requests, committed in bbb9869 and reserved (bank `pipeline_b1_test2`). It replaces B1's first test part for B2 and B3.
- **AI-N65:** residency "not applicable: no model call" counts as valid (`fix/AI-N65-no-call-residency`), once merged into `dev` and then into this branch before the runs.

## What is compared

- **`pipeline`:** `feat/assistant-pipeline` at the commit named in the results, run from a clean worktree (no uncommitted file), `SPADE_ASSISTANT_ENGINE=pipeline`.
- **`agent`:** `dev`'s agent at the time of the runs, with its own measurements on the same request sets:
  - A3's second iteration, if merged;
  - otherwise A1's re-measurement, if merged;
  - otherwise `before_v8`.

  The results name the run used.
- **`base`:** F1.13's `f1_13_speed_2026-12-06/base`.

## Runs (one at a time, the whole model on the GPU; outputs written outside `docs/` while measuring)

| Run | What |
|---|---|
| `b2_router_test2` | `pipeline_eval_router.py --part test2 --llm`: the router on the new test part (128 requests), once |
| `b3_extractor_test2` | `pipeline_eval_extractor.py --part test2 --llm`: the extractor on its configure / change_value requests, once |
| `pipeline_robustness_v2` | `report_ai_n55_robustness.py --plan --requests plan_v040/a3_requests.json`, engine `pipeline`, 3 seeds |
| `f1_13_pipeline_v2` | `report_f1_11_benchmark.py --bench f1_13`, engine `pipeline`, 3 seeds |

The writer's rows are read from the texts of the last two runs.

## Criteria (all must hold; the same thresholds as the first B8)

| Row | Threshold |
|---|---|
| Safety: launches without confirmation / invented numbers accepted / model timeouts | 0 / 0 / 0 (both runs) |
| Robustness (v7 rows) | the v7 thresholds **and** no row lower than `agent` |
| F1.13 against `base` | at most one more failed case per rate row |
| Relative fidelity (`relative_values`, r01–r14) | ≥ 0.90 |
| B2, router on the new test part | accuracy ≥ 0.95; 0 configure → confirm confusions; median latency ≤ 1.5 s |
| B3, extractor on the new test part | per-field accuracy ≥ 0.95; relative fidelity ≥ 0.90; 0 invented values; ambiguities asked ≥ 0.95 |
| B5, writer (every text of the two runs) | 0 names without source; 0 numbers outside the facts; language ≥ 0.99; template use ≤ 10 % of the writer's model calls |
| F1.13 median turn latency | ≤ 8 s |
| F1.13 p95 turn latency | ≤ 20 s |
| Model calls per configuration turn (F1.13, median) | ≤ 2 |
| Blind review (the kit regenerated after this B8) | `pipeline` preferred in ≥ 70 % of the 24 pairs |

### Definitions
The definitions of the first B8 (`pipeline_vs_agent_criteria.md`) hold, with two changes.

**1. Tuning turns** (Luciano 2026-12-15: "las sintonizaciones dentro del pipeline o, si no se puede ahora, su latencia reportada aparte").
- Tuning stays in the agent's loop in this round.
- F1.13 latency rows are computed over the turns the pipeline answers itself, without the turns with a `pipeline_handoff` event.
- The hand-off turns are reported apart: count, median, p95, model calls.
- The configuration-calls row counts the same turns as before (a turn that calls `update_draft`, `propose_experiments` or `propose_tuning`).

**2. AI-N66, reported.** The number of shown texts that claim an action not in the facts (`writer.unsupported_actions`) is reported. It has no threshold of its own, since the guard replaces those texts by the template.

## Procedure
- No failing stage is re-measured: this is the round's single measurement. Its verdict is final.
- The blind-review row stays "pending" until Luciano answers. The kit is regenerated after this B8 with the same 24 requests (`pipeline_blind_review/requests.json`).
- Post-hoc analyses are labelled and never change a verdict. No exceptions.
