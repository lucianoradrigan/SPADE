# SPADE v0.2.4 — release notes

**All results are simulated.** SPADE ingests no measured drive data. No `.tflite` file has run on a Raspberry Pi 5 or an ESP32. The only board measurements are on a TI C2000 (LAUNCHXL-F28379D), replaying simulated windows from flash; PLECS itself has never been run here. **The assistant is experimental** (AI-N30): it does not meet its benchmarks and can state false things in its free text. It runs locally (Ollama): nothing leaves your computer.

Follows v0.2.3 (`d09c602`). Decision D5 of Luciano (2026-12-02): this version, its push to `main`, tag and release were authorized once, only if the release gates G1–G8 pass. Evidence: `docs/audit/release/v0.2.4_gates.md`.

## Fixed

- **AI-N45 (Medium, open in v0.2.3):** on Windows the MCP server (`spade mcp`, `python -m driveflow.assistant.mcp_server`) stopped at the first answer with a character outside cp1252. It now reads and writes UTF-8 whatever the pipe's default. The `PYTHONUTF8=1` workaround of v0.2.3 is no longer needed.
- **AI-N47 (Medium, open in v0.2.3):** 103 text reads and writes used the platform's encoding; on Windows the assistant's documentation cards, glossary, notices and run metadata could show garbled characters ('â†’' for '→'). All are UTF-8 now, and a test forbids the regression.
- **AI-N49 (Low):** after a turn in which a tool call failed and the model recovered, the avatar kept showing that error's text although the turn ended normally. A turn that ends normally now clears it (decision D3); a turn stopped by a limit keeps it. Checked in a real browser (the test fails without the fix).

## Changed

- **Assistant timeout by hardware (decision D1, a change of default):** the client timeout per model call is **180 s when Ollama reports the whole model on the GPU** and **900 s on the CPU**, partly on the CPU, or when the placement is unknown (`GET /api/ps`; `timeout_s` / `timeout_s_cpu` in `configs/assistant.yaml`). Before, 180 s for everything, and on a CPU some turns failed (docs/HARDWARE.md).
- **No-GPU warning (decision D2):** `spade doctor` (new check "assistant hardware") and the Assistant page say **"CPU only: ~8–10 min per turn, assistant not recommended"** with the measured times (median 8.3 min, p90 10.6 min on a 6-core desktop CPU). Doctor loads the model without generating text to ask Ollama where it runs (`--no-load` skips that).

## New since v0.2.3 (prepared on `dev` in the round of 2026-12-01, first released here)

- **The `spade` command:** `spade gui`, `spade doctor` (checks the computer and says what to do), `spade mcp`.
- **Beta tester kit:** [BETA_TESTING.md](BETA_TESTING.md) and `spade doctor --report`. Reports go through a **GitHub issue with the "Beta report" template** (decision D4), which **is public**; the zip has no personal paths, user or computer names, environment variables or API keys (tested).
- **One installation guide** for the three systems ([INSTALL.md](INSTALL.md)) and **measured hardware requirements** ([HARDWARE.md](HARDWARE.md)).
- **The interface in a real browser** on Linux, Windows and macOS in CI (the 18 pages, a whole assistant turn on a recorded conversation).
- Assistant page, front-end round 2 (the turn drawn above the chat input; the avatar's head in the chat bubbles).

## Known issues

| ID | Severity | Status | What it means for you |
|---|---|---|---|
| **AI-N30** | High | Open | The assistant does not meet its benchmarks: it is experimental |
| **AI-N48** | Medium | Open (diagnosis in progress) | The assistant's answer to the same request can differ between sessions of the model server (temperature 0, fixed seed); comparisons between separate benchmark runs are not reliable |
| **AI-N28, AI-N36** | High | Open (notice in the GUI) | The ESP32 int8 classifier is fragile, mostly at low speed |
| **AI-N29 (ESP32)** | High | Open for the ESP32 tier | Corrected for PC and RPi5 in v0.2.3 |
| **AI-N26** | Medium | Mitigated in software; board re-measurement pending | At 10 kHz the 512-sample ESP32 classifier does not keep up on the C2000 |
| **S-21** | Major | Corrected in v2; open in the frozen v1 plants | The v1 plants keep the converter artifact when braking with a light load |
| **Envelopes** | — | By design | Outside its trained speed range (40–220 rad/s for the PC and RPi5 classifiers) the interface gives no diagnosis |
| — | — | Not tested | Windows and macOS on real computers (beta criteria β5, β6); Apple Silicon, AMD GPUs and the assistant's speed on Windows |

Everything is simulated.
