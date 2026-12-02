# SPADE v0.3.0b1 — release notes (DRAFT, not released)

> **DRAFT (2026-12-01).** No tag exists. The beta is published only after Luciano's own tests on a real Windows and a real macOS computer (criteria β5 and β6 of [BETA_CHECKLIST.md](BETA_CHECKLIST.md)). Numbers below are from `dev`; the release gates are run again on the candidate commit.

**All results are simulated.** SPADE ingests no measured drive data. No `.tflite` file has run on a Raspberry Pi 5 or an ESP32; the only board measurements are on a TI C2000 replaying simulated windows. **The assistant is experimental**: it does not meet its benchmarks and can state false things in its free text. It runs locally (Ollama); nothing leaves your computer.

This is the first beta for people outside the lab: install on Linux, Windows or macOS with one guide, check the computer, open the interface, simulate, and use the assistant with your own Ollama.

## New for beta testers

- **One installation guide** for the three systems: [INSTALL.md](INSTALL.md) (Linux followed word for word in a clean container; Windows and macOS pending real-machine tests).
- **The `spade` command:** `spade gui` (the interface), `spade doctor` (checks the computer and says what to do: Python, installation, workspace, port, Ollama, model and digest, RAM, GPU), `spade mcp` (the MCP server). The previous commands keep working.
- **Tester kit:** [BETA_TESTING.md](BETA_TESTING.md), five tasks in 20 minutes, and `spade doctor --report`, which writes a zip with an explicit list of what it includes and never includes (no user files, no conversations, no environment variables; paths and names anonymized).
- **Measured hardware requirements:** [HARDWARE.md](HARDWARE.md) (GPU and CPU-only on the reference machine; what was not measured is listed).
- **Assistant page, front-end round 2** (the polish branch, merged after AI-N44 was closed, decision D6): the turn drawn above the chat input, the avatar's head in the assistant's chat bubbles, both avatars following a turn.
- **AI-N49** found while following the guide; **AI-N46** fixed in the release-gate script (G6 could never run).

## Fixed since v0.2.3

- **AI-N45 (Medium):** on Windows the MCP server stopped at the first answer with a character outside cp1252. It now reads and writes UTF-8.
- **AI-N47 (Medium):** 103 text reads and writes used the platform's encoding; on Windows the assistant's documentation cards, glossary, notices and metadata showed mojibake. All are UTF-8 now, and a test forbids the regression.
- **AI-N44 (assistant regression against F1.13): not confirmed.** With 10 repetitions per case the drop appeared in one case and only in one session; the requests the model receives are byte-identical to F1.13's, and the outcome follows the model server's session, not SPADE's code (AI-N48).

## Verified in CI on Linux, Windows and macOS

- the interface in a real Chromium: the 18 pages open, every page with a simulation runs one, results are labelled SIMULATED, predictions *AI SUGGESTION — REQUIRES VERIFICATION*, the no-diagnosis box outside the trained envelope, and a whole assistant turn with the avatar on a recorded conversation;
- `spade gui`, `spade doctor` and `spade mcp` from a folder with spaces and non-ASCII characters (cmd and PowerShell on Windows);
- weekly: the connection to a real Ollama server (connection only; quality is measured with `qwen3.5:9b` by hand).

## Known issues

| ID | Severity | Status | What it means for you |
|---|---|---|---|
| **AI-N30** | High | Open | The assistant does not meet its benchmarks: it is experimental |
| **AI-N48** | Medium | Open | The assistant's answer to the same request can differ between sessions of the model server (temperature 0, fixed seed); benchmark comparisons between separate runs are not reliable |
| **AI-N49** | Low | Open | After a turn that recovered from a tool error, the avatar keeps showing that error's text until the next message |
| **AI-N28, AI-N36** | High | Open | The ESP32 int8 classifier is fragile, mostly at low speed |
| **AI-N29 (ESP32)** | High | Open for the ESP32 tier | Corrected for PC and RPi5 in v0.2.3 |
| **Envelopes** | — | By design | Outside its trained speed range (40–220 rad/s for the promoted PC and RPi5 classifiers) the interface gives no diagnosis |
| **S-21** | Major | Open in the frozen v1 plants | Corrected in v2, the default |
| — | — | Not tested | Windows and macOS on real computers (β5, β6); Apple Silicon, AMD GPUs and Windows GPU speed of the assistant (HARDWARE.md) |

Everything is simulated.
