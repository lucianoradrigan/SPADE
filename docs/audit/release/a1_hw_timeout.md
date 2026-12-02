# A1 (round 2026-12-02): timeout per model call by hardware, and the CPU-only warning

Decisions of Luciano, 2026-12-02: **D1** 180 s when the model is on the GPU, 900 s when it is on the CPU (this changes a default, approved); **D2** without a GPU, `spade doctor` and the Assistant page warn "CPU only: ~8–10 min per turn, assistant not recommended" with the time of `docs/HARDWARE.md`. Everything SPADE produces is SIMULATED.

## What changed

- `driveflow/assistant/hardware.py` (new): reads where Ollama reports the pinned model (`GET /api/ps`, fields `size` and `size_vram`): `gpu` (all of it in VRAM), `cpu` (none), `partial` (some), `unknown` (not loaded, error, fields missing). Timeout: `timeout_s` (180) only for `gpu`; `timeout_s_cpu` (900) for `cpu`, `partial` and `unknown`. Nothing is guessed from the machine.
- `OllamaClient.chat` asks `/api/ps` before each model call and uses the matching timeout, and asks again after the call (what the page shows). The first call of a session usually finds the model not loaded yet: it gets 900 s ("unknown"). Temperature, seed, prompts, tools and thresholds unchanged.
- `configs/assistant.yaml`: `timeout_s: 180` (GPU, unchanged) and new `timeout_s_cpu: 900`.
- `spade doctor`: new check **assistant hardware** when the pinned model is downloaded. If the model is not loaded, doctor asks Ollama to load it without generating text (`POST /api/generate` with only the model, `keep_alive: 1m`); `--no-load` skips that. CPU → WARN with D2's text; partial → WARN; GPU or unknown → OK, with the timeout.
- Assistant page: a caption "Model on: GPU / CPU only / partly on the CPU / unknown · timeout per model call N s", and D2's warning for CPU (and a warning for partial). Before the first question the placement is usually unknown (the page does not load the model by itself).
- `docs/HARDWARE.md`: the new default is described; the measured times are unchanged.

## Real runs (2026-12-02, Ollama 0.40.13, qwen3.5:9b, pinned digest)

| Server | doctor "assistant hardware" |
|---|---|
| System Ollama, RTX 5060 Ti 16 GB | `[OK  ] GPU: the whole model is on the GPU; timeout per model call 180 s` |
| User `ollama serve`, GPU hidden (`CUDA_VISIBLE_DEVICES='' OLLAMA_VULKAN=0 GGML_VK_VISIBLE_DEVICES=''`) | `[WARN] CPU only: ~8–10 min per turn, assistant not recommended (measured on a 6-core desktop CPU: median 8.3 min, p90 10.6 min per turn; docs/HARDWARE.md). Ollama reports the model on the CPU; timeout per model call 900 s` |

Raw: `a1_hw_timeout.json`. The `/api/ps` answers of both servers are the cassettes `tests/assistant/cassettes/ollama_ps/{gpu,cpu}.json`.

## Tests

`tests/assistant/test_a1_hw_timeout.py` (22): placement and timeout from the GPU and CPU cassettes, partial, not loaded, other model, missing fields, garbage; the client asks `/api/ps` before and after each call and passes 180 / 900 / 900 (GPU / CPU / unknown, against a fake Ollama); doctor OK / WARN / WARN / OK; doctor loads a model that is not loaded; the page's caption and warning; the measured times equal those of `docs/HARDWARE.md`. Not tested: a partial placement on a real server (no smaller GPU here).
