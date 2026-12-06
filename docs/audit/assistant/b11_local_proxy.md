# β11-local-proxy: cloud mode without a key, against the local Ollama (2026-12-06)

Round 2026-12-05, task T5. **This is a proxy, not β11.** β11 needs a real provider and Luciano's own key, and it stays **pending (real provider, Luciano's key)**. Everything SPADE produces is SIMULATED.

## Set-up

- **Provider:** the Assistant page in cloud mode, with **OpenAICompatibleProvider** and model `qwen3.5:9b` (the same pinned model, entirely on the GPU: `/api/ps` showed 5 606 337 412 B, all of it in VRAM).
- **Endpoint:** the local Ollama's OpenAI-compatible endpoint, `http://127.0.0.1:11434/v1`. A logging pass-through proxy sat in front of it (`t5_driver.py`). It forwards every byte unchanged, and it records the system prompt the model receives, the number of messages and tools, the token usage and the status. It logs only the length of the `Authorization` header.
- **No key, no cost:** a fake key `sk-test-FAKE-<24 random hex>` was in `OPENAI_COMPATIBLE_API_KEY`.
- **Browser:** a real Chrome driven by Playwright.
- **Pass 1 on the tag `v0.3.0b1`;** pass 2 on `dev` `9447c97`, which includes the AI-N54 correction.

## Checks

| Check | Pass 1 (v0.3.0b1) | Pass 2 (dev, AI-N54 corrected) |
|---|---|---|
| The local model is the default | OK | OK |
| The key from the environment is shown only masked | OK | OK |
| Cloud notice before confirming; the mode is not active until then (once per session) | OK ("CLOUD MODE — your chat messages, SPADE configurations and simulated results are sent to OpenAI-compatible endpoint … No files from your computer are sent. Usage is billed to your API key.") | OK |
| Permanent badge after confirming | OK ("☁ CLOUD MODE · OpenAI-compatible endpoint … · qwen3.5:9b — messages leave this computer; no files are sent; billed to your API key") | OK |
| **AI-N50:** the context the model receives says "running on a cloud model (openai_compatible/qwen3.5:9b) …" and never "running on a local model" | OK in all 15 calls | OK in all 23 calls |
| Tokens and **estimated** cost, with no invented price | OK ("… 20,798 tokens (18,224 in, 2,574 out) · cost unknown (no price for this model)") | OK ("… 14,384 tokens … · cost unknown (no price for this model)") |
| No "local" claim in cloud mode | OK | OK |
| No feature that reads the user's files is enabled | OK: none exists in the page (`user_files_allowed()` is False in cloud mode; `test_c7_cloud_mode_ui.py`) | Same |
| BETA_TESTING task 4 (configuration): a proposal, then **Run** | **No proposal** after 3 messages: the model asked generic questions. Then two **HTTP 400** errors (AI-N54) | **Proposal in 64 s**; Run enabled and pressed. The job was confirmed, queued and completed by one worker run |
| Origin label of the confirmed run | Not reached (no run) | **OK:** "Origin: SIMULATED · AI-PLANNED (cloud: openai_compatible/qwen3.5:9b)" in Experiment Runs; params `planner: "cloud: openai_compatible/qwen3.5:9b"` |
| BETA_TESTING task 5 (objective): a tuning proposal | No | No (the model did not call `propose_tuning`) |
| **The fake key is in nothing SPADE wrote** (workspace, checkout, GUI log, proxy log) nor in the page (assistant page, Experiment Runs) | OK (0 hits) | OK (0 hits) |

**Screenshots** (`b11_local_proxy/`, pass 2 unless named):
- `1_notice.png`, `2_badge.png`, `3_task4_proposal.png`;
- `6_experiment_runs_origin_label.png`;
- `pass1_task5_free_text.png`: pass 1, where the model's free text invented "defaults" (150 rad/s, 1 s; known issue AI-N30).

**Raw results:** `pass1_result.json`, `pass2_result.json`. **Scripts:** `t5_driver.py`, `repro_400.py`.

## Findings and observations

1. **AI-N54 (Medium): corrected after the tag** (candidate for `v0.3.0b2`). An empty assistant reply was sent back as `content: null` without `tool_calls`. Ollama's `/v1` endpoint refused it with HTTP 400 "invalid message content type: <nil>", and OpenAI's API requires content there too.
   - Reproduced without a browser with `repro_400.py`: the 4th turn raised `ProviderError … 400`.
   - With the correction, the same four turns gave no error.
   - See `AI_TECHNICAL_AUDIT.md` §13.27.
2. **Ollama's `/v1` runs the model with a 4096-token context** (`/api/ps` `context_length` 4096; the native API that SPADE uses by default gets 16384).
   - SPADE's conversations go past 4096 tokens, and the model then loses the start of the conversation. In pass 1 it answered "I see this is a runtime note from the SPADE system …" instead of answering the request.
   - This is a limit of that endpoint, not something SPADE states falsely.
   - Now documented in `assistant/PROVIDERS.md`: for a local model, use the default local mode.
   - **It also means this proxy cannot judge the quality of cloud mode:** the tasks that failed say nothing about Anthropic, OpenAI or Gemini.
3. **Not established:** whether SPADE's mid-conversation notes (sent as `system` messages in the Chat Completions format) confuse other models. Check it in β11 with a real provider.

## What is still needed for the real β11 (Luciano)

1. Load a real key without writing it anywhere. See `BETA_TESTING.md`, "β11 with your API key".
2. `spade doctor --check-cloud`.
3. Tasks 4 and 5 in cloud mode with a commercial model.
4. `python experiments/benchmark_assistant_providers.py --max-usd 2`, so that the provider is no longer "not benchmarked".
