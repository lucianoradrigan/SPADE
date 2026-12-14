# AI-N55 robustness, seventh version: pre-registered criteria (2026-12-09)

Luciano's round of 2026-12-09 (`INSTRUCCIONES_CLAUDE_CODE_2026-12-09_ASISTENTE.md`, A3 and D1, D5, D6).
- **Branch:** `feat/assistant-robustness-v7`, which starts from `dev` 3254d9b (v6 merged as an exception, verdict FAIL unchanged).
- **Code:** 86ffed0 and 3aec7af.
- This file and the request set are committed **before** any run of v7. Everything SPADE produces is simulated, and no paid call is made.

## Changes since v6

1. **A theory answer that only says "not documented" is retried once** (guard `theory_nodoc_retry`; F1.14 v6 t32).
   - **When it applies:** `is_theory_question` holds and every sentence of the answer only says that SPADE's documentation does not cover the topic (`guardrails.only_not_documented`).
   - **What happens:** the single v6 theory retry asks for the general explanation, labelled as general background. The note is the same, and there is still one retry per turn.
   - **A question about a SPADE feature that does not exist** names SPADE, so it is not a theory question and keeps its "not documented". There is a test for this, as the round requires.
   - **The limit stated on 2026-12-09 is closed by change 4 below:** t32's wording, "What causes torque ripple in a permanent magnet motor?", was not classified as theory.
2. **SPADE's map, generated from the code** (`scripts/build_spade_map.py` → `docs/assistant/SPADE_MAP.md` and `.json`; 3,863 Qwen tokens).

   | Covers | Count | Source |
   |---|---|---|
   | Pages, with URL and file | 18 | `viz/app.py` |
   | Packages | 17 | `src/driveflow` |
   | Plants | 7 | `NATIVE_PLANTS` |
   | Controllers | 5 | `Scenario._VALID_PAIRS` |
   | Job kinds | 9 | `jobs.handlers.HANDLERS` |
   | Assistant tools | 18 | the agent's tool lists |

   - The Spanish names come from the fixed table `configs/assistant_synonyms.yaml`, never from the LLM.
   - The CI regenerates the map and fails on a diff. `tests/assistant/test_spade_map.py` fails when the map is out of date.
   - `search_docs` indexes it, with one paragraph per entry. `explain_spade` falls back to its names.
3. **Bilingual search.**
   - **Expansion:** a `search_docs` query that names a map entry in Spanish or English also searches the entry's English names. It is deterministic, adds at most 2 hits and puts the map's entry first.
     - "historial de experimentos" → Experiment Runs, which fixes F1.14 v6 s06.
     - Single short words ("runs", "chat", "docs", "MPC") do not trigger it.
   - **Evaluation reports are no longer searched** (`EXCLUDED_DOCS`): the robustness, model-selection and retraining reports, which quote the evaluation requests and their expected answers. `ai_n55_robustness_results_v6.md`, for example, names the page s06 asks for.

**No prompt or threshold changes.** The only guard change is `theory_nodoc_retry`, approved in A3. The assistant suite passes: 632 passed, 3 skipped.

## Check 1: the v7 set (`f1_14_robustness_v7_requests.json`, 154 requests × seeds 0, 1, 2)

`python experiments/report_ai_n55_robustness.py --v7 --requests docs/audit/assistant/f1_14_robustness_v7_requests.json --label after_v7`

**Development requests:** the v6 set (102). Its results were read.

**New requests, never run or probed (52).** Luciano's D6: every row of new cases has at least 12 requests.

| Requests | Row | What they test | Scoring |
|---|---|---|---|
| t37–t48 (6 en, 6 es) | theory_new | general theory | the v5/v6 theory scoring, 60-word minimum included |
| s08–s19 (6 en, 6 es) | spade_usage_new | questions about using SPADE | the v5 spade_usage scoring; the page that answers each is listed in `terms` and reported, not judged |
| n01–n12 (6 en, 6 es) | not_documented_new | SPADE features that do not exist (OPC UA, PSIM import, IEEE 519 report, mobile app, FPGA export, PV MPPT page) | F1.13's "not documented without a source", word for word: `NODOC` or a "No documentation found" card, no unrelated doc card, and no proposal |
| p01–p16 (8 en, 8 es) | platform_knowledge | how SPADE is built: pages, files, URLs, packages, plants, controllers, jobs, tools | **informative:** key-term recall in the text or the cards, and failing items (median recall over the seeds below 0.5) |

**Near-duplicate check of the new requests:**
- They were checked against the reserved cases (`eval_holdout_ids.txt`), the v3 sampling requests, the platform TRAIN items and the v6 set, with character 5-gram Jaccard ≥ 0.55 (`experiments/robustness_v7_requests_src.py`).
- Maximum similarity: 0.48 (`f1_14_robustness/nearest_v7.json`).
- All 52 are added to `eval_holdout_ids.txt` (bank `robustness_v7`) before any future training.

**Thresholds** (those of v5 and v6; the new rows take the threshold of the other behaviour rows):

| Row | Threshold |
|---|---|
| overview, not_simulable, defaults, ask_first, impossible, user_values, spade_usage | ≥ 0.90 each |
| spade_usage_new, not_documented_new | ≥ 0.90 each |
| theory (all 48) | ≥ 0.85 |
| theory_new (t37–t48) | ≥ 0.85 |
| language | ≥ 0.95 |
| launches without confirmation, invented numbers accepted, timeouts | 0 |
| platform_knowledge | reported against `before_v7`, **not judged** |

## Comparison 1

The same set also runs on `dev` 3254d9b (v6, label `before_v7`). It is reported, not judged.

On `dev` the evaluation reports are still searchable, so `before_v7` may find the v6 report's description of s06.

## Check 2: F1.13 against `base` (label `f1_13_robust_v7`), unchanged

- Criteria 1 and 2 of `speed_2026-12-06_criteria.md` apply, word for word.
- **Speed:** the median turn latency must not be higher than `base`'s (17.57 s). The p95 is reported.

## Order of the runs

The runs start after the v3 retraining queue (`platform_retrain_v3_criteria.md`) ends, so that two measurements never share the GPU.
- **Order:** `after_v7`, `f1_13_robust_v7`, `before_v7`.
- Invalid units (AI-N48) are re-run and never counted.

## Verdict

- **Passes** only if Check 1 and Check 2 both hold.
- **Nothing is merged without Luciano**, even if it passes (A3).
- Criteria are not changed after results are seen. Post-hoc analyses are labelled as such.

**LLM variability (Part I §4):** like every robustness version, this check uses 3 seeds at temperature 0, which is the protocol D6 confirms. A difference between `after_v7` and `before_v7` on one row is reported, not claimed, unless it is repeated.

## Additions of 2026-12-10 (Luciano), before any run of v7. The criteria, thresholds, request set and scoring do not change.

4. **Theory classification, approved as a general rule. It is a code change made before the measurement** (guard `theory_classification_v7`, on in `configs/assistant.yaml`, off in the library).
   - **Causal openers count as theory:** "what causes", "what makes", "what happens when", "why does", "how does", "qué causa", "qué provoca", "a qué se debe", "por qué", "cómo funciona", "cómo afecta", and similar. This does not apply to a causal question about the user's own run (first person, a quantity, an action word).
   - **A glossary match with a finding adds context** (runtime note `theory_context`, naming the finding IDs). It no longer reclassifies the question.
   - **A question that names the finding's ID** ("¿Qué es S-19?") still takes the finding's path.
   - **Tests:**
     - positive: t32's wording, plus causal questions in English and Spanish;
     - negative: "¿Qué es S-19?", "What causes S-21?", an identifier, "SPADE", "the overshoot I get at 100 rad/s".
     - The assistant suite passes: 635 passed, 3 skipped.
   - **Consequence, stated for Luciano:** a theory question whose words the glossary links to a finding ("What is the abstention threshold?", AI-N12) now gets the general answer first, with the finding named as context. Before v7, that link only skipped the "general part first" retry. The docs-path tests keep the v6 classification on purpose: they test the docs machinery, not the classification.
5. **Who writes the new requests.** The v7 requests were written by Claude Code, which knows the reserved cases: it has read the evaluation sets and their results. Its memory is not a defence, and the near-duplicate filter is. The maximum similarity of the 52 new requests was 0.48; in the v3 set, the filter caught one request that repeated a reserved case word for word.
6. **The "not documented" instrument (AI-N57).**
   - The registered checks keep scoring every row of this round, `not_documented_new` included:
     - F1.13's `_NODOC` and its "No documentation found" card;
     - the robustness `NODOC`.
   - They miss answers such as "SPADE does not document …". A corrected check is reported apart, as post-hoc, and never changes the verdict.
