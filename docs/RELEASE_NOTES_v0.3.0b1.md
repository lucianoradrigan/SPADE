# SPADE v0.3.0b1 — release notes (DRAFT, not released)

> **DRAFT of the beta (2026-12-01, updated 2026-12-03).** The beta tag `v0.3.0b1` does not exist yet: it comes after Luciano's own tests on real Windows and macOS computers and with a cloud key and an MCP client (criteria β5, β6, β11, β12 of [BETA_CHECKLIST.md](BETA_CHECKLIST.md)). Its release candidate **v0.3.0b1-rc1** is published as a GitHub pre-release (decision of 2026-12-03, item 4), with the notes in [RELEASE_NOTES_v0.3.0b1-rc1.md](RELEASE_NOTES_v0.3.0b1-rc1.md).

**All results are simulated.** SPADE ingests no measured drive data. No `.tflite` file has run on a Raspberry Pi 5 or an ESP32; the only board measurements are on a TI C2000 replaying simulated windows. **The assistant is experimental**: it does not meet its benchmarks and can state false things in its free text. By default it runs locally (Ollama) and nothing leaves your computer; **new in this beta, a cloud model is an option** with your own account (below).

This is the first beta for people outside the lab: install on Linux, Windows or macOS with one guide, check the computer, open the interface, simulate, and use the assistant with your own Ollama.

## New for beta testers

- **Cloud models, as an option (decisions D7–D12 of 2026-12-02):** without a GPU the local model takes 8–10 minutes per turn, so the assistant can now use a commercial model **with your own account**, in two ways: your own MCP client (Claude Code, Claude Desktop, Codex CLI, Gemini CLI; `spade mcp`, guides in `assistant/MCP.md`; a client without confirmation dialogs confirms launches in SPADE's GUI), or your own API key in the Assistant page (Anthropic, OpenAI, Google Gemini, or an OpenAI-compatible endpoint; optional extra `[cloud]`). Cloud mode is chosen per session after a visible notice; only chat, configurations, simulated results and SPADE's documentation are sent, never your files; a badge stays on while it lasts; each answer shows its tokens and an estimated cost. SPADE has no account login and never uses a subscription as its engine; keys are never written anywhere (tested). Sources and data policies: `assistant/PROVIDERS.md`. **Every provider is "not benchmarked" with SPADE.**

- **One installation guide** for the three systems: [INSTALL.md](INSTALL.md) (Linux followed word for word in a clean container; Windows and macOS pending real-machine tests).
- **The `spade` command:** `spade gui` (the interface), `spade doctor` (checks the computer and says what to do: Python, installation, workspace, port, Ollama, model and digest, RAM, GPU), `spade mcp` (the MCP server). The previous commands keep working.
- **Tester kit:** [BETA_TESTING.md](BETA_TESTING.md), five tasks in 20 minutes, and `spade doctor --report`, which writes a zip with an explicit list of what it includes and never includes (no user files, no conversations, no environment variables; paths and names anonymized).
- **Measured hardware requirements:** [HARDWARE.md](HARDWARE.md) (GPU and CPU-only on the reference machine; what was not measured is listed).
- **Assistant page, front-end round 2** (the polish branch, merged after AI-N44 was closed, decision D6): the turn drawn above the chat input, the avatar's head in the assistant's chat bubbles, both avatars following a turn.

## Fixed since v0.2.3 (all in v0.2.4, released 2026-12-03)

- **AI-N45 (Medium):** on Windows the MCP server stopped at the first answer with a character outside cp1252. It now reads and writes UTF-8.
- **AI-N47 (Medium):** 103 text reads and writes used the platform's encoding; on Windows the assistant's documentation cards, glossary, notices and metadata showed mojibake. All are UTF-8 now, and a test forbids the regression.
- **AI-N49 (Low):** the avatar no longer keeps a recovered tool error after a normal turn.
- **Assistant timeout by hardware and no-GPU warning (v0.2.4):** 180 s per model call on the GPU, 900 s otherwise; `spade doctor` and the page say "CPU only: ~8–10 min per turn, assistant not recommended".
- **AI-N44 (assistant regression against F1.13): not confirmed.** With 10 repetitions per case the drop appeared in one case and only in one session; the requests the model receives are byte-identical to F1.13's, and the outcome follows the model server's session, not SPADE's code (AI-N48).

## Verified in CI on Linux, Windows and macOS

- the interface in a real Chromium: the 18 pages open, every page with a simulation runs one, results are labelled SIMULATED, predictions *AI SUGGESTION — REQUIRES VERIFICATION*, the no-diagnosis box outside the trained envelope, and a whole assistant turn with the avatar on a recorded conversation;
- `spade gui`, `spade doctor` and `spade mcp` from a folder with spaces and non-ASCII characters (cmd and PowerShell on Windows);
- weekly: the connection to a real Ollama server (connection only; quality is measured with `qwen3.5:9b` by hand).

## Known issues

| ID | Severity | Status | What it means for you |
|---|---|---|---|
| **AI-N30** | High | Open | The assistant does not meet its benchmarks: it is experimental |
| **AI-N48** | Medium | Mitigated (2026-12-03) | The assistant's answer can change when part of the model runs on the CPU (another program using the GPU): in a test, half of the model on the CPU flipped a decision in 10/10 runs. `spade doctor` and the page say "Model partially on CPU: assistant quality degrades significantly (AI-N48)"; benchmarks and the release gate refuse runs without the whole model on the GPU |
| **AI-N28, AI-N36** | High | Open | The ESP32 int8 classifier is fragile, mostly at low speed |
| **AI-N29 (ESP32)** | High | Open for the ESP32 tier | Corrected for PC and RPi5 in v0.2.3 |
| **Envelopes** | — | By design | Outside its trained speed range (40–220 rad/s for the promoted PC and RPi5 classifiers) the interface gives no diagnosis |
| **S-21** | Major | Open in the frozen v1 plants | Corrected in v2, the default |
| — | — | Not tested | Cloud providers with a real key (β11) and an MCP launch accepted interactively (β12); Windows and macOS on real computers (β5, β6); Apple Silicon, AMD GPUs and Windows GPU speed of the assistant (HARDWARE.md) |

Everything is simulated.
