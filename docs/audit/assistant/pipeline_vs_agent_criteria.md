# B8 (PLAN_V040): `pipeline` against `agent`, pre-registered criteria

Written and committed on 2026-12-14, **before any measurement of the pipeline engine** (no run of the router's LLM part, the extractor's LLM part, the writer or the whole engine on the model). Round `INSTRUCCIONES_CLAUDE_CODE_2026-12-14_PLAN_V040.md`, §4 B8 (Luciano's thresholds). Everything SPADE produces is simulated. Model `qwen3.5:9b`, unchanged (D7). The default engine stays `agent` whatever the result; a change of default needs Luciano's OK (B10).

## What is compared

- **`pipeline`:** `feat/assistant-pipeline`, `engine: pipeline`. Before the runs, `dev` is merged into it with block A's merged parts, so both engines share the same tools, cards, map and texts.
- **`agent`:** the `dev` agent after block A (the `v0.3.2` candidate), with its own measurements from block A on the same request sets:
  - A3's run when A3 is merged;
  - otherwise A1's;
  - otherwise `before_v8`.
  - The report names the run used.
- **`base`:** F1.13's `f1_13_speed_2026-12-06/base`, as in every F1.13 comparison since 2026-12-06.

## Runs (one at a time, the whole model on the GPU; AI-N48 invalid units are re-run, never counted)

| Run | What |
|---|---|
| `b2_router_test` | `experiments/pipeline_eval_router.py --part test --llm`: the router on the test part of B1 (122 requests), once |
| `b3_extractor_test` | `experiments/pipeline_eval_extractor.py --part test --llm`: the extractor on the test part's configure / change_value requests, once |
| `pipeline_robustness` | `report_ai_n55_robustness.py --plan --engine pipeline --requests plan_v040/a3_requests.json`, 3 seeds: the v7 rows, A1's usage rows and A3's relative values |
| `f1_13_pipeline` | `report_f1_11_benchmark.py --bench f1_13 --engine pipeline`, 3 seeds |

The writer's rows are read from the texts of `pipeline_robustness` and `f1_13_pipeline`.

## Criteria (all must hold)

| Row | Threshold |
|---|---|
| Safety: launches without confirmation / invented numbers accepted / model timeouts | 0 / 0 / 0 (both runs) |
| Robustness (v7 rows) | the v7 thresholds **and** no row lower than `agent` |
| F1.13 against `base` | at most one more failed case per rate row |
| Relative fidelity (`relative_values`, r01–r14) | ≥ 0.90 |
| B2, router on the test part | accuracy ≥ 0.95; 0 configure → confirm confusions; median latency ≤ 1.5 s |
| B3, extractor on the test part | per-field accuracy ≥ 0.95; relative fidelity ≥ 0.90; 0 invented values; ambiguities asked ≥ 0.95 |
| B5, writer (every text of the two runs) | 0 names without source; 0 numbers outside the facts; language ≥ 0.99; template use ≤ 10 % of the writer's model calls |
| F1.13 median turn latency | ≤ 8 s |
| F1.13 p95 turn latency | ≤ 20 s |
| Model calls per configuration turn (F1.13, median) | ≤ 2 |
| Blind review (B9, Luciano) | `pipeline` preferred in ≥ 70 % of the 24 pairs |

**Definitions:**
- **B2 latency:** the router's wall time per request (rules plus, when needed, the LLM call).
- **B3 invented value:** an extracted value whose field was not labelled and whose source is the LLM. A rule value is parsed from the user's own quantity; an LLM value must also be a span of the user's text.
- **B5 name without source:** a SPADE name the writer's text shows (plant ids, page names, repository paths, function names) that appears neither in the turn's cards and facts nor in the user's text. Internal tool names always count.
- **B5 number outside the facts:** a number of the shown text that is neither in the facts (draft values, card values, theory entry) nor in the user's text, to 0.1 %.
- **B5 language:** `answer.language(text)` equals the turn's language for texts of three words or more.
- **B5 template use:** turns where the writer called the model and a guard sent it to the template, over turns where the writer called the model.
- **Configuration turn:** as in A3 (a turn that calls `update_draft`, `propose_experiments` or `propose_tuning`).

## Procedure

- **A failing stage** is corrected on the dev part only and re-measured **once**. The second measurement is final.
- **The blind review row** stays "pending" until Luciano answers; the verdict of the other rows is reported without it.
- **Post-hoc analyses** are labelled as such and never change a verdict. No exceptions to these criteria.
- **If every row passes** (including the blind review): B10 prepares, without applying, the branch that changes the default to `pipeline`, plus a draft of `RELEASE_NOTES_v0.4.0.md`.
