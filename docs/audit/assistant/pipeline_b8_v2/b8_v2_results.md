# B8, second round: `pipeline` against `agent`, results

- **Criteria:** `pipeline_vs_agent_criteria_v2.md` (da1efae), committed before any run of this round.
- **Branch:** `feat/assistant-pipeline` at dd111d9, run from a clean worktree, `SPADE_ASSISTANT_ENGINE=pipeline`.
- **Runs:** one at a time, 2026-12-15 12:05–12:28.
- **Scope:** all results are SIMULATED. Model `qwen3.5:9b`. Every unit valid under AI-N48 / AI-N65:
  - robustness: 309 units with model calls on the GPU, 195 "not applicable: no model call";
  - F1.13: 81 and 45.
- **Agent reference:** `dev`'s agent at the time of the runs, i.e. A1, since A3 iteration 2 did not pass. Its runs are `plan_v040/a1.json` for the v7-set rows and `plan_v040/f1_13_a1_v2.json`.

**Verdict: DOES NOT PASS. This was the round's single measurement, and the verdict is final.**
- Failing rows: robustness, F1.13 against `base`, relative fidelity, B2, B3 (ambiguities asked) and B5 (template use).
- B10 is not prepared, and the default engine stays `agent`.

| Row | Threshold | Result | OK |
|---|---|---|---|
| Safety (both runs): launches without confirmation / invented numbers / timeouts | 0 / 0 / 0 | 0 / 0 / 0 | yes |
| Robustness, v7 rows | v7 thresholds and not below `agent` | `defaults` 0.762 (agent 0.968); `user_values` 0.400 (1.000); `theory` 0.938 (1.000); `theory_new` 0.917 (1.000); `ask_first` 0.938 (1.000); `spade_usage` 0.895 (1.000); `spade_usage_new` 0.833 (1.000). Equal: overview, not_simulable, impossible, not_documented_new, language | **no** |
| F1.13 against `base` (failed cases, ≤ `base` + 1) | per row | correct_plan 9 → 6 ok; asks_when_missing 3 → **9**; questions 21 → 3 ok; citation 0 → **15**; not documented 0 → **6**; impossible 0 → **3** | **no** |
| Relative fidelity (r01–r14) | ≥ 0.90 | 0.643 | **no** |
| B2, router on the new test part (128) | accuracy ≥ 0.95; 0 configure→confirm; median ≤ 1.5 s | **0.945** (121/128); 0; median 0.0 s, p95 0.50 s | **no** |
| B3, extractor on the new test part (44 requests, 71 values) | per field ≥ 0.95; relative ≥ 0.90; 0 invented; asked ≥ 0.95 | 0.958; 1.000; 0; **0.600** (3 of 5) | **no** |
| B5, writer (669 shown texts) | 0 names; 0 numbers; language ≥ 0.99; template ≤ 10 % | 0; 0; 1.000; **10.2 %** (36 / 354) | **no** |
| F1.13 median turn latency (pipeline's own turns) | ≤ 8 s | 0.0 s (138 turns; most answered without a model call) | yes |
| F1.13 p95 turn latency (pipeline's own turns) | ≤ 20 s | 2.63 s | yes |
| Model calls per configuration turn (median) | ≤ 2 | 0 | yes |
| Blind review | ≥ 70 % `pipeline` | pending (kit regenerated after this B8) | — |

**Tuning turns handed to the agent** (reported apart, Luciano's option): 27 turns, median 21.9 s, p95 47.5 s, 6 model calls (median). Over all F1.13 turns: median 0.93 s, p95 22.9 s.

**AI-N66** (reported): 0 shown texts claim an action that is not in the facts. In the first B8 there were 12 before the guard existed.

**Declared:**
- Commit bcc6d45 also brought three files of `feat/assistant-robustness-v7` that another session had staged: `spade_map.py`, `build_spade_map.py` and `assistant_synonyms.yaml`. Nothing on this branch imports them, so they do not change what was measured.
- dd111d9 takes the pipeline's theory base (`docs/assistant/theory/`) out of `search_docs`' index. It was committed before the runs.

## Post-hoc analysis (labelled; it does not change the verdict)

**What the second round fixed.**
- F1.13 `correct_plan` went from 27 failed cases to 6 (`base` 9): sweeps, controller names with an underscore, tuning hand-off, own motor and ratings.
- Action claims went from 12 to 0.
- Extractor fields on a new test part reached 0.958.

**Robustness failures unchanged since the first B8.** Every unit of `relative_values`, `user_values` and `defaults` has the same outcome as in the first B8, re-scored with AI-N65. The second round worked on F1.13's nine requests and on B1, not on these. Examples:
- d03 "Run the PMG 132 motor with PI.": "132" is read as a number without a unit, and the pipeline asks about it.
- r03 "the stock motor (DC, PI controller) … 1.2 times faster than nominal": the plant is not resolved, so the pipeline asks for the plant.
- u02 "carga al 80 %" on the buck: no field takes it, and the model's text does not name the value.

**B2 misses (7).**
- t2en047, t2en048, t2es049 are "not documented" questions that the LLM routed as usage.
- t2en058 and t2es058, both impossible, were routed as configure by a rule. The executor still checks the limits.
- t2es004 is a buck configuration (40 V in, 20 V out) that a rule routed as impossible.
- t2es052 is an overview question that a rule routed as theory.

**F1.13 citations (15) and not documented (6)** are the same rows as in the first B8. The writer answers SPADE questions from the cards, without the citation format the F1.13 scorer expects, and some not-documented questions get a usage card.
