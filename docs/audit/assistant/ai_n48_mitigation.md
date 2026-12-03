# AI-N48 mitigation (2026-12-03)

Decisions of Luciano, 2026-12-03, item 1. Branch `feat/AI-N48-gpu-residency`. **Everything SPADE produces is SIMULATED.** Diagnosis: `ai_n48.md` (2026-12-02, block B).

## What changed

| Where | Change |
|---|---|
| `src/driveflow/assistant/hardware.py` | `residency_verdict`, `wait_for_vram_release`, `ensure_whole_model_on_gpu`, `ResidencyMonitor`, `PARTIAL_GPU_WARNING`, `INVALID_PARTIAL_OFFLOAD` |
| `src/driveflow/assistant/core/llm.py` | `OllamaClient.placement_log`: every `/api/ps` reading (before and after each model call) |
| `experiments/report_f1_11_benchmark.py` (F1.11, F1.12, F1.13 benches) | Each run stores `gpu_residency` (verdict and readings). Invalid runs are not scored (`invalid_runs`), and `--resume` runs them again. Before each seed block it unloads the model and waits for the GPU memory (`vram_waits`, `--vram-wait-s`) |
| `scripts/release_gates.py` G5 | It loads the model and waits until it is entirely on the GPU (`--g5-gpu-wait-s`, 4 h by default). It reads `/api/ps` every 5 s while G5 runs, and fails with "invalid: partial GPU offload" on any reading not entirely on the GPU |
| `spade doctor`, Assistant page | They say "Model partially on CPU: assistant quality degrades significantly (AI-N48)": doctor as a WARN, the page as an error box |

- **Never stops another process.** Nothing here stops or signals another program: when the GPU is busy, SPADE waits. `test_no_process_is_ever_stopped` enforces this.
- **Old runs are not re-scored.** Runs recorded before this change have no residency record and are scored as before, so no pre-registered verdict changes.
- **Cloud-only benchmark.** `experiments/benchmark_assistant_providers.py` only measures cloud providers, so GPU residency does not apply to it.
- **Deliberate CPU measurement.** `experiments/measure_assistant_hardware.py` measures the CPU on purpose and is not filtered.

## G5 again, with the whole model on the GPU

Command:

    python scripts/release_gates.py --label ai_n48_G5_rerun_2026-12-03 --only G5 --browser-python <python with playwright> --work /mnt/datos/spade/r1203/g5 --out docs/audit/assistant

Run on commit `00cf2b1`, 2026-12-03 19:41–19:42 (-03:00). The GPU had 15.1 GB free before the run, and no other compute process was using it.

- **Model on the GPU before the run:** at the first attempt (qwen3.5:9b, 5 606 337 412 B, all of it in VRAM; 2.2 s).
- **LLM tests:** 1 passed, 1 skipped.
- **Real turn in Chrome:** 3 messages after 21 s.
- **`/api/ps` readings:** all 8 readings with the model loaded were on the GPU, so the run is valid.
- **G5: pass.**

The gates file says "not all gates pass" only because this run checked G5 alone. Raw data: `ai_n48_G5_rerun_2026-12-03_gates.{md,json}` and `ai_n48_G5_rerun_2026-12-03_residency.json`.

## Tests

`tests/assistant/test_ai_n48_gpu_residency.py`: 22 tests.

- `/api/ps` cassettes, a fake clock and a fake GPU.
- No real Ollama and no real GPU.

Status: **AI-N48 mitigated**. See `AI_TECHNICAL_AUDIT.md` §13.21.
