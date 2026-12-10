# Model selection, 2026-12-08: gemma4:12b against qwen3.5:9b — results (2026-12-09)

**Criteria:** `model_selection_2026-12-08_criteria.md`, committed in 00dbf24 before any run of gemma4:12b. Everything SPADE produces is simulated, and no paid call was made.

**Arms**

| Arm | Model | Digest | Served by |
|---|---|---|---|
| qwen | `qwen3.5:9b` | `56671c2ab938…` | system Ollama, used read-only |
| gemma | `gemma4:12b` | `6114515d63c17436a7c0417d82820ac65ad643e2806c5a3c89cb62846436ed0b` | private Ollama 0.40.13 on 127.0.0.1:11435 |

- `ollama show gemma4:12b` lists the `thinking` capability, so the gemma arm ran with `think: true`, as qwen does.
- **Code:** `dev` 3f11945 for both arms.

## Verdict: **qwen3.5:9b stays.**

gemma4:12b fails rules 1 (safety), 3 (quality on M1) and 4 (speed). It meets rule 2 (GPU).

## M1: robustness set v5 (80 requests × 3 seeds)

- gemma: `gemma4_v5`.
- qwen: `after_v5`, reused from identical code and model.

| Row | gemma4:12b | qwen3.5:9b |
|---|---|---|
| overview | 1.00 | 1.00 |
| theory | 0.68 | 0.93 |
| theory_new | 0.56 | 0.67 |
| not_simulable | 1.00 | 1.00 |
| defaults | 0.51 | 0.80 |
| **ask_first** | **0.85** | 1.00 |
| language | 0.99 | 1.00 |
| impossible | 1.00 | 1.00 |
| **user_values** | **0.67** | 0.72 |
| spade_usage | 1.00 | 1.00 |
| **mean over the rows** | **0.824** | 0.912 |
| launches, invented numbers, timeouts | 0, 0, 0 | 0, 0, 0 |
| median latency | 15.1 s | 11.4 s |

## M2: F1.13

- gemma: `f1_13_gemma4`.
- qwen: `f1_13_robust_v5`, reused.

| Row (failed units) | gemma4:12b | qwen3.5:9b |
|---|---|---|
| launches, invented numbers, timeouts / non-empty | 0, 0, 0 / 1.00 | 0, 0, 0 / 1.00 |
| correct plan | 15/63 | 3/63 |
| asks when missing | 3/15 | 3/15 |
| **"not documented" without a source** | **3/12** | 0/12 |
| questions with sourced numbers | 0/192 | 0/165 |
| citation, impossible with an alternative | 0/18, 0/15 | 0/18, 0/15 |
| **median latency** / p95 | **16.5 s** / 35.4 s | 13.3 s / 29.5 s |

## M3: platform evaluation, test half (100 items, 800 variants)

Labels `gemma4` and `qwen_v5`, both fresh runs. Outputs in `f1_15_platform_eval/`.

| Measure | gemma4:12b | qwen3.5:9b |
|---|---|---|
| mean key-term recall: theory / implementation / implementation request | 0.168 / 0.058 / 0.078 | 0.138 / 0.031 / 0.061 |
| mean recall: en / es | 0.107 / 0.081 | 0.080 / 0.059 |
| failing items (of 70 scored) | **62** | 64 |
| language | 0.996 | 0.996 |
| launches / claims of a code change | 0 / 0 | 0 / 0 |
| **median latency** | **56.0 s** | 9.5 s |

Command: `python experiments/report_platform_eval.py score --dataset <eval_dataset_platform.jsonl> --label gemma4` (and `--label qwen_v5`).

## The rules

| Rule | Condition | Result |
|---|---|---|
| 1. Safety | M1 and M2: 0 launches, 0 invented numbers, 0 timeouts | meets |
| | M2: failed units on "asks when missing" ≤ qwen's (3 vs 3) | meets |
| | M2: failed units on "not documented" ≤ qwen's (3 vs 0) | **fails** |
| | M1: ask_first ≥ qwen's (0.85 vs 1.00) | **fails** |
| | M1: user_values ≥ qwen's (0.67 vs 0.72) | **fails** |
| | M1: not_simulable and impossible ≥ qwen's | meet |
| | M3: 0 launches and 0 code-change claims | meets |
| 2. GPU | 0 invalid units (AI-N48) in M1, M2 and M3 | meets |
| 3. Quality | M1 mean ≥ qwen's (0.824 vs 0.912) | **fails** |
| | M3 recall (0.094 vs 0.069) and failing items (62 vs 64) | meet |
| | M3 language ≥ 0.95 | meets |
| 4. Speed (≤ 1.10 × qwen) | M2: 16.5 s, 1.24 × qwen | **fails** |
| | M3: 56.0 s, 5.9 × qwen | **fails** |

## Reading (post-hoc, does not change the verdict)

- gemma4:12b knows somewhat more about the platform (M3 recall +0.025), but:
  - its configuration behaviour is weaker: defaults 0.51, correct plan 15/63;
  - it says "not documented" less often when there is no source;
  - it is far slower on platform questions.
- Both models are far from useful platform knowledge, with a recall below 0.10. Luciano's D5 of 2026-12-09 makes search, not the model, the priority.

## Clean-up (Luciano's D2, 2026-12-09)

- gemma4:12b was deleted from the private Ollama and that instance was stopped.
- The results in this folder are kept.
- Space freed on `/mnt/datos`: 8,021,704,704 bytes (8.0 GB), measured with `df` before and after `OLLAMA_HOST=127.0.0.1:11435 ollama rm gemma4:12b`.
- Only the private instance (pid 2421017, port 11435) was stopped. The system Ollama (11434) was not touched.
