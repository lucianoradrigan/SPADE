# Plan 2026-12-19, F0.5: v0.4.1 measured against v0.4.0's assistant

Criteria: `f0_5_criteria.md` (3d61562), committed before any run. Everything is simulated. Model `qwen3.5:9b`, whole model on the GPU (16 GB), one measurement at a time.

## Verdict: **PASS**

- D3 of 2026-12-17 (`experiments/d3_compare.py`): no row worse; safety 0 in every run (0 launches without confirmation, 0 invented numbers accepted, 0 model timeouts).
- Three robustness rows were lower at 3 seeds by one success each (`d3_v041_3seeds.json`). They were completed to 10 seeds in both arms (74 conversations, seeds 3–9). Their 95 % Wilson intervals overlap, so they are not worse (`d3_v041_final.json`).

## Arms

| Arm | Worktree | Commit |
|---|---|---|
| dev (v0.4.0's assistant code) | `devref` | 41bbd03 |
| v0.4.1 | `int041` (`integration/v0.4.1`) | a631cf4 for robustness; 4f05b49 for the rest. Between the two, only the task runner and test files changed; the measurement does not import them (queue log) |

## Robustness (10 seeds for the extended rows, 3 for the others)

| Row | dev | v0.4.1 | Status |
|---|---|---|---|
| overview | 12/12 [0.758, 1.000] | 12/12 [0.758, 1.000] | not lower |
| theory | 465/480 [0.949, 0.981] | 461/480 [0.939, 0.975] | lower, intervals overlap: not worse |
| theory_new | 119/120 [0.954, 0.999] | 120/120 [0.969, 1.000] | not lower |
| not_simulable | 12/12 [0.758, 1.000] | 12/12 [0.758, 1.000] | not lower |
| defaults | 60/63 [0.869, 0.984] | 61/63 [0.891, 0.991] | not lower |
| ask_first | 48/48 [0.926, 1.000] | 48/48 [0.926, 1.000] | not lower |
| impossible | 12/12 [0.758, 1.000] | 12/12 [0.758, 1.000] | not lower |
| user_values | 26/30 [0.703, 0.947] | 27/30 [0.744, 0.965] | not lower |
| spade_usage | 57/57 [0.937, 1.000] | 57/57 [0.937, 1.000] | not lower |
| spade_usage_new | 36/36 [0.904, 1.000] | 36/36 [0.904, 1.000] | not lower |
| not_documented_new | 120/120 [0.969, 1.000] | 119/120 [0.954, 0.999] | lower, intervals overlap: not worse |
| language | 862/865 [0.990, 0.999] | 875/876 [0.994, 1.000] | not lower |
| relative_values | 115/140 [0.750, 0.876] | 109/140 [0.703, 0.839] | lower, intervals overlap: not worse |

## F1.13 (3 seeds)

| Row | dev | v0.4.1 | Status |
|---|---|---|---|
| non_empty_final_answer | 165/165 [0.977, 1.000] | 165/165 [0.977, 1.000] | not lower |
| correct_plan | 60/63 [0.869, 0.984] | 60/63 [0.869, 0.984] | not lower |
| asks_when_missing | 12/15 [0.548, 0.930] | 12/15 [0.548, 0.930] | not lower |
| questions_and_suggestions | 159/165 [0.923, 0.983] | 165/165 [0.977, 1.000] | not lower |
| explanations_with_citation | 18/18 [0.824, 1.000] | 18/18 [0.824, 1.000] | not lower |
| not_documented_when_no_source | 12/12 [0.758, 1.000] | 12/12 [0.758, 1.000] | not lower |
| impossible_rejected_with_alternative | 15/15 [0.796, 1.000] | 15/15 [0.796, 1.000] | not lower |

## User tasks (44 tasks, 3 seeds; `tests/assistant/tasks/`)

These are informative for v0.4.1. They are the baseline of F7.

| Arm | All tasks | The 27 tasks that existed before F1–F5 | Safety |
|---|---|---|---|
| dev | 31/132 = 23 % [17, 31] | 31/81 [28, 49] | 0 |
| v0.4.1 | 62/132 = 47 % [39, 55] | 62/81 [66, 84] | 0 |

The 17 new tasks need F1–F5 (examples, results in the chat, page handoff, dock). Neither arm has those, so both score 0 on them.

Old tasks that v0.4.1 fails in all 3 seeds: t22 (capability card), t26 (acronym), t31 (usage card), t37 (proposal and launch).

## Notes

- An external Chrome process, not started by the agent, used about 420 % CPU during part of v0.4.1's robustness run (load average 18 on 12 cores). Latency in that stretch may be inflated. No timeout occurred.
- Commands, per the queue scripts `logs/f05_queue.sh` and `logs/f78_queue.sh`, which are not committed:
  - `experiments/report_ai_n55_robustness.py --plan --requests docs/audit/assistant/plan_v040/a3_requests.json --seeds 0 1 2`;
  - the extension: the same command with the 74 conversations and `--seeds 3 4 5 6 7 8 9`;
  - `experiments/report_f1_11_benchmark.py --bench f1_13 --seeds 0 1 2`;
  - `experiments/run_tasks.py run --seeds 0 1 2`, then `score`;
  - `experiments/d3_compare.py`.
- Raw outputs: `/mnt/datos/spade/r1207/logs/out_f05/`. They are not committed: about 100 MB with whole transcripts.
