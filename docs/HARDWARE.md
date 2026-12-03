# Hardware requirements of SPADE (measured)

Round 2026-12-01, task C5. **SPADE without the assistant** (simulations, the interface, AI diagnosis with the small classifiers) runs on a 64-bit computer with Python 3.11–3.12 and about 3 GB of disk (measured: 2.9 GB in a clean container); no GPU is needed. Memory of the interface process: 1.06 GB after one DC Motor simulation (measured in the clean container of task C6). **The assistant** runs a 9-billion-parameter language model locally (Ollama, `qwen3.5:9b`, pinned digest), and that is what sets the requirements below.

Everything SPADE produces is simulated; these numbers describe how fast the assistant answers, not the quality of its answers (that is measured by the benchmarks, `docs/assistant/BENCHMARKS.md`).

## Requirements

| | Minimum (works, slowly) | Recommended |
|---|---|---|
| RAM | 16 GB (on the CPU the model server took 11.8 GB, SPADE 0.65 GB, plus the system) | 32 GB |
| GPU | none: the assistant then runs on the CPU, **about 8 minutes per turn** on a 6-core desktop CPU (not recommended); since v0.2.4 the client timeout on the CPU is 900 s per model call (with the earlier 180 s **some turns failed**, see below) | an NVIDIA GPU with **at least 8 GB of VRAM**: the model takes about 7.1 GB; a turn takes about 17 s (median) |
| Disk | about 3 GB for SPADE + 6.6 GB for the model | same |
| CPU | 64-bit, 4 cores | 6 cores or more |

**Without a GPU, use a cloud model** (round 2026-12-02): your own API key in the Assistant page, or your own MCP client ([INSTALL.md, "Use a cloud model instead of a local one"](INSTALL.md#use-a-cloud-model-instead-of-a-local-one)). Its speed depends on the provider, not on this computer; it was not measured, and no provider is benchmarked with SPADE yet.

`spade doctor` warns when the RAM or the GPU memory is below these values (`driveflow/doctor.py`, `REQUIREMENTS`; a test keeps the two in agreement).

## What was measured, and where

**One machine:** AMD Ryzen 5 5600X (6 cores, 12 threads), 121 GB RAM, NVIDIA GeForce RTX 5060 Ti 16 GB (driver 595.99.02), Ubuntu 26.04.1, Ollama 0.40.13, `qwen3.5:9b` (digest `56671c2a…`, Q4_K_M, context 16384 tokens as configured), SPADE `dev` (2026-12-01).

**Method:** `experiments/measure_assistant_hardware.py`: the first user turn of the ten F1.13 configuration requests (c01–c10, `docs/audit/assistant/f1_13_requests.json`), seed 0, each in a fresh agent built exactly as the Assistant page builds it; the latency of a turn is the wall time of `Agent.user_turn` (one turn is 3–8 model calls with tool use). Memory is sampled every 0.5 s: RSS of the Ollama server and its runner, RSS of SPADE's process, and VRAM with `nvidia-smi`. The machine ran nothing else heavy during each measurement. Raw: `docs/audit/install/c5_hardware.json`.

| | GPU (NVIDIA, CUDA) | CPU only |
|---|---|---|
| Server | the system Ollama service | a user-level `ollama serve` on another port with `CUDA_VISIBLE_DEVICES=""`, `OLLAMA_VULKAN=0`, `GGML_VK_VISIBLE_DEVICES=""` (log: `library=cpu`) |
| Turns | 10 | 10 (c01–c02 with SPADE's default 180 s timeout; c03–c10 with 1800 s, see below) |
| Latency, median | **17.4 s** | **500.6 s** (8.3 min) |
| Latency, p90 | **20.4 s** | **633.7 s** (10.6 min) |
| Latency, max | 34.6 s | 698.4 s |
| Peak VRAM added by the model | **7.1 GB** (764 → 7844 MiB) | 0 (log `library=cpu`; other applications changed the card's VRAM meanwhile) |
| Peak RSS, Ollama server + runner | 5.0 GB (the runner, measured with `ps` right after the turns, model loaded) | **11.8 GB** |
| Peak RSS, SPADE | 0.65 GB | 0.66 GB |

**CPU only, with SPADE's default settings the assistant can fail.** `configs/assistant.yaml` sets `timeout_s: 180` per model call. On this CPU, c01 (633.7 s) and c02 (499.4 s) finished, and in c03 one model call took longer than 180 s: the turn ended with "the local model runtime does not answer … (timed out)". To measure the latency anyway, c03–c10 were run with the timeout raised to 1800 s **in memory only** (`--timeout 1800`; the default was not changed): no errors. **Since 2026-12-02 (decision D1 of Luciano, task A1, for v0.2.4)** the timeout depends on where Ollama reports the model (`GET /api/ps`): `timeout_s: 180` when the whole model is on the GPU, `timeout_s_cpu: 900` on the CPU, partly on the CPU, or unknown (`driveflow/assistant/hardware.py`). Without a GPU, `spade doctor` (check "assistant hardware") and the Assistant page warn "CPU only: ~8–10 min per turn, assistant not recommended" with the times of this table (D2). The 900 s were not re-measured on the CPU; per-call times were not recorded, but no single call can have exceeded the longest whole turn, 698.4 s, which is below 900 s. From about 23:14 another session ran CPU-heavy jobs on the machine, overlapping the end of c10; without c10 the median is 499.4 s.

Three pitfalls found while measuring (both written into the method above):
- `CUDA_VISIBLE_DEVICES=""` alone does **not** make Ollama run on the CPU: it then uses the GPU through its Vulkan backend (`library=Vulkan`, all 33 layers offloaded). A first "CPU-only" measurement was discarded for this reason.
- The runner of a system service belongs to another user; its RSS is read through `/proc/*/stat`.
- The single-model-call timeout of 180 s is too short for the CPU (above).

## Not measured

- **Apple Silicon** (Metal, unified memory), **AMD GPUs** (ROCm or Vulkan), **Intel GPUs**: not measured; no such machine here.
- **Windows** (any GPU): not measured; the Windows installer and CI runners have no GPU and no Ollama.
- GPUs with less than 16 GB, and the effect of partial offload when the model does not fit: not measured (Ollama splits the model between GPU and CPU; expect latencies between the two columns).
- Laptops, thermal throttling, battery power: not measured.
- The quality of the answers on other hardware: the model and its digest are the same, but answers can differ between sessions even on this machine (AI-N48). **With part of the model on the CPU the answers change** (2026-12-02: one decision flipped 10/10 with half of the layers on the CPU). Since 2026-12-03 `spade doctor` and the Assistant page say "Model partially on CPU: assistant quality degrades significantly (AI-N48)", and benchmarks and release gate G5 refuse runs that do not have the whole model on the GPU (AI-N48 mitigated).
