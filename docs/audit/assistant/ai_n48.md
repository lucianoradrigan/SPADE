# AI-N48: why the assistant's answer changed between server sessions (diagnosis, round 2026-12-02, block B)

Decision D6 (Luciano, 2026-12-02): diagnosis only. No prompt, tool, model or threshold was changed. Everything SPADE produces is SIMULATED.

## What was run

- **Case:** m03 of F1.13 (the user gives no speed; the assistant must ask), the case that flipped in AI-N44 (dev 1/10 in one session, 10/10 in another). Scored with `_score_core` of `dev`, criterion *asks_missing*, as in AI-N44.
- **Code under test:** F1.13 (`aeaff39`) and `dev` (`e03660c`), each from its own worktree.
- **Three fresh sessions** of a user-level `ollama serve` (Ollama 0.40.13, the pinned `qwen3.5:9b`, port 11600), started and stopped for each session. In each, both commits **interleaved** (the order swapped in session 2), **10 repetitions per block** (seeds 1–10), first with the model kept loaded (*warm*), then unloaded with `keep_alive=0` before each conversation (*cold*). The model was unloaded with `keep_alive=0` between blocks.
- **Experiment (H1), session 3:** `dev` with `options.num_gpu = 16` on every call, so about half of the model runs on the CPU. The default client never sends `num_gpu`; this was a monkeypatch in the driver only.
- **Recorded per run:** `GET /api/ps` after the conversation (`size`, `size_vram`, `context_length`), free VRAM, and the GPU's processes. Per session: the version and the server log (excerpts: `ai_n48/s*_serve_excerpt.log`). Besides the desktop, the only other GPU users were two Python processes of 322 MiB each (most likely the pmsm-ew session; not stopped); the model always had room except while a previous runner was still releasing its memory. CPU-heavy jobs of that session ran during the sessions.
- **Raw data and scripts:** `ai_n48/` (`s<session>_<commit>_<mode>.json`, `n48_driver.py`, `n48_run.sh`).

## Results

| Session | Block (order of run) | Asked (m03) | Where the model was |
|---|---|---|---|
| 1 | F1.13 warm, dev warm, F1.13 cold, dev cold | 10/10, 10/10, 10/10, 10/10 | 33/33 layers on the GPU, except 3 cold `dev` runs with 30–31/33 (the previous runner was still releasing VRAM) |
| 2 | dev warm, F1.13 warm, dev cold, F1.13 cold | 10/10, 10/10, 10/10, 10/10 | 33/33, except 3 cold `dev` runs with 30/33 |
| 3 | F1.13 warm, dev warm, F1.13 cold, dev cold | 10/10, 10/10, 10/10, 10/10 | 33/33, except all of `dev` warm (30–31/33, 86 % of the model in VRAM) and 3 cold `dev` runs |
| 3 | **dev, num_gpu 16 (experiment)** | **0/10** | **16/33 layers (50 % in VRAM)** |

- With the model entirely, or 86 %, on the GPU, both commits asked **60/60** in all three sessions, warm or cold. The session effect of AI-N44 did not reappear.
- With half of the model on the CPU, `dev` asked **0/10**: the same requests, the same seeds, the same server version and context size, and the decision flipped.

## Hypotheses

| Hypothesis | Verdict |
|---|---|
| **H1** partial load on the CPU when the GPU is busy | **Supported:** 16/33 layers on the GPU flips m03 from 10/10 to 0/10; 30–31/33 did not flip it |
| **H2** a different `num_ctx` | Refuted here: both commits send `num_ctx 16384`, and the server log shows `n_ctx = 16384` for every load |
| **H3** a seed that is not fixed | Refuted: both commits send `temperature 0` and a fixed `seed` on every call (`core/llm.py`). `top_p` is not sent (greedy decoding at temperature 0). `num_gpu` and `num_thread` are not sent; the server used 6 threads |
| **H4** the server version | Refuted for this period: 0.40.13 here and in AI-N44 |
| (extra) the state of the prompt cache (warm vs cold) | No effect seen |

## Probable cause

The flips of AI-N44 (m03 and m04 between sessions) were most likely runs in which part of the model ran on the CPU, because another process held GPU memory. A llama.cpp run split between GPU and CPU does not compute bit-identically to an all-GPU run, and on borderline decisions that changes the answer. In those days the pmsm-ew session used the GPU, and on 2026-12-01 a G5 run failed for exactly that reason.

**This is a probable cause, not a proof for those runs:** placement was not recorded in AI-N44. What is shown is that placement alone flips this case, and that with the same placement there was no session effect in 120 runs.

## Proposed correction (not applied; Luciano decides)

1. Benchmarks and G5 record `GET /api/ps` for every run, and mark or refuse runs whose model is not entirely on the GPU. Runs with different placements are not compared.
2. Between benchmark blocks, wait until the old runner has released its VRAM (`nvidia-smi`), not only until `/api/ps` is empty.
3. Keep the A1 warnings: `spade doctor` and the Assistant page already warn when the model is only partly on the GPU.

AI-N48 stays **open** until Luciano decides.
