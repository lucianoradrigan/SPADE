> **Superseded by v0.3.0b1** (2026-12-05): [RELEASE_NOTES_v0.3.0b1.md](RELEASE_NOTES_v0.3.0b1.md).

# SPADE v0.3.0b1-rc1: release candidate of the beta (pre-release)

**All results are simulated.**
- SPADE ingests no measured drive data.
- No `.tflite` file has run on a Raspberry Pi 5 or an ESP32. The only board measurements are on a TI C2000, replaying simulated windows.

**The assistant is experimental** (AI-N30): it does not meet its benchmarks, and its free text can state false things.

**Cloud models are optional and "not benchmarked".**
- By default the assistant runs locally (Ollama), and nothing leaves your computer.
- A cloud model is an option with your own account, chosen per session after a notice.
- No cloud provider has been benchmarked with SPADE (no API key has been used for that yet).

**Pre-release.** This is the release candidate of the beta `v0.3.0b1`. It was published by decision of Luciano Radrigan (2026-12-03, item 4), only because release gates G1–G8 passed on this commit (evidence: `docs/audit/release/v0.3.0b1-rc1_gates.md`). It is not on `main`.
- **Who it is for:** beta testers. Install it with [INSTALL.md](INSTALL.md) (`git checkout v0.3.0b1-rc1`) and report with [BETA_TESTING.md](BETA_TESTING.md).
- **Version number:** the package still reports version 0.2.4. Write "v0.3.0b1-rc1" in your report.

## What is in it

Everything in the beta draft [RELEASE_NOTES_v0.3.0b1.md](RELEASE_NOTES_v0.3.0b1.md): v0.2.4, plus optional cloud models (C1–C9 of 2026-12-02). Since that draft, three changes (decisions of 2026-12-03):

- **AI-N48 mitigated.** With part of the model on the CPU, the assistant's answers change.
  - `spade doctor` and the Assistant page now say **"Model partially on CPU: assistant quality degrades significantly (AI-N48)"**.
  - Benchmarks and release gate G5 record where the model runs in every run, and refuse runs without the whole model on the GPU ("invalid: partial GPU offload").
  - Between blocks they wait for the GPU memory to be free.
  - SPADE never stops another program to free the GPU.
- **AI-N50 corrected.** In cloud mode the assistant's prompt no longer says it runs on a local model. It says that the conversation goes to the chosen provider. The local-model prompt is unchanged, byte for byte (tested).
- **Confirmation in SPADE's GUI (MCP clients without confirmation dialogs).**
  - A run confirmed this way records "confirmed via GUI ticket", the time and the draft hash.
  - The limit is documented in `docs/assistant/MCP.md`: do not use SPADE with an MCP client in a "never ask" mode.

## Known issues

| ID | Severity | Status | What it means for you |
|---|---|---|---|
| **AI-N30** | High | Open | The assistant does not meet its benchmarks: it is experimental |
| **AI-N48** | Medium | Mitigated | If another program holds GPU memory, the model may load partly on the CPU and its answers change. Doctor and the page warn; close the other program, or do not rely on the assistant until the warning is gone |
| **Cloud providers** | — | Not benchmarked | Anthropic, OpenAI, Gemini and OpenAI-compatible endpoints run SPADE's tools, but their quality with SPADE has not been measured. Gemini goes through Google's OpenAI-compatible endpoint, which Google marks beta |
| **GUI confirmation** | — | Documented limit | A client whose model may edit files without asking you could confirm a launch by itself. Keep the client's permission prompts on |
| **AI-N28, AI-N36** | High | Open | The ESP32 int8 classifier is fragile, mostly at low speed |
| **AI-N29 (ESP32)** | High | Open for the ESP32 tier | Corrected for PC and RPi5 in v0.2.3 |
| **AI-N26** | Medium | Mitigated in software; board re-measurement pending | At 10 kHz the 512-sample ESP32 classifier does not keep up on the C2000 |
| **S-21** | Major | Open in the frozen v1 plants | Corrected in v2, the default |
| **Envelopes** | — | By design | Outside its trained speed range (40–220 rad/s for the PC and RPi5 classifiers), the interface gives no diagnosis |
| — | — | Not tested | Windows and macOS on real computers (β5, β6); a cloud provider with a real key (β11); an MCP launch accepted interactively (β12); Apple Silicon, AMD GPUs |

Everything is simulated.
