# SPADE v0.3.0: stage 1 complete

**All results are simulated.**
- SPADE ingests no measured drive data.
- No `.tflite` file has run on a Raspberry Pi 5 or an ESP32.
- The only board measurements are on a TI C2000 (LAUNCHXL-F28379D), replaying simulated windows from flash.
- PLECS itself has never been run here.

**The assistant is "experimental"** (AI-N30): it does not meet its pre-registered benchmarks, and its free text can state false things. It launches nothing until you confirm.

**Cloud models are "optional, not benchmarked".** By default the assistant runs locally (Ollama) and nothing leaves your computer. A cloud model is an option, with your own account; no cloud provider has been benchmarked with SPADE, and the check with a real key (β11) has not been executed.

**Windows and macOS validated on CI runners following INSTALL.md; not yet on users' machines.**

**The stable release that closes stage 1.** Decision D5 of Luciano Radrigan, 2026-12-06: version `0.3.0`, its push to `main`, the tag `v0.3.0` and this release were authorized once, only if release gates G1–G8 pass on the commit. Evidence: `docs/audit/release/v0.3.0_gates.md`. What was validated, and how, and what was not: [STAGE1_CLOSURE.md](STAGE1_CLOSURE.md).

- **Package version:** `0.3.0`, as `spade doctor` and the sidebar show it.
- **Replaces** the betas `v0.3.0b1` and `v0.3.0b2` and the stable `v0.2.4`.

Install: [INSTALL.md](INSTALL.md) (`git checkout v0.3.0`). Test and report: [BETA_TESTING.md](BETA_TESTING.md).

## Stage 1 in short (v0.2.0 → v0.3.0)

- **v0.2.0 (2026-11-12):** simulator options to describe another motor (Phase 0) and the plant catalog; the v2 DC plants, which correct the converter artifact S-21 and are the default; dc_motor classifiers retrained without the artifact for PC and RPi5 (AI-N27); the assistant as an internal demo, local model pinned by tag and digest; every run records its sample rate (AI-N26).
- **v0.2.1 (2026-11-15):** the Assistant page finishes a turn in a real browser (AI-N39); truthful labels; Phase 0 options in the DC Motor and PMSM pages; the MCP server of the assistant's tools; the C2000 visit kit.
- **v0.2.2 (2026-11-16):** no diagnosis outside a classifier's trained speed range (AI-N40); the AI Diagnostics classifier selector (AI-N42) and the ESP32 notice (AI-N43) fixed.
- **v0.2.3 (2026-12-01):** new PC and RPi5 classifiers trained down to 40 rad/s (B4, AI-N29 corrected for them); release gates as a script; claims audit; physics invariants; out-of-envelope map.
- **v0.2.4 (2026-12-03):** UTF-8 on Windows (AI-N45, AI-N47); the assistant timeout set by hardware; the no-GPU warning; the `spade` command (`spade gui`, `spade doctor`, `spade mcp`); the tester kit; one install guide for Linux, Windows and macOS; measured hardware requirements; the interface in a real browser on the 3 OS in CI.
- **v0.3.0b1 and v0.3.0b2 (2026-12-06, pre-releases):** below.

## Changes since v0.2.4

- **Cloud models, as an option** (decisions D7–D12 of 2026-12-02). Without a GPU the local model takes 8–10 minutes per turn, so the assistant can use a commercial model **with your own account**:
  - **your own MCP client:** Claude Code, Claude Desktop, Codex CLI or Gemini CLI, with `spade mcp` (guides in `assistant/MCP.md`);
  - **your own API key in the Assistant page:** Anthropic, OpenAI, Google Gemini, or an endpoint compatible with OpenAI (the optional extra `[cloud]`).

  Cloud mode is chosen per session after a notice; a badge stays on screen; each answer shows its tokens and an estimated cost (or "cost unknown", never an invented price). Only the chat, the configurations, the simulated results and SPADE's documentation are sent, never your files. Keys are never written anywhere (tested). SPADE has no account login and never uses a subscription as its engine. Sources and data policies: `assistant/PROVIDERS.md`.
- **Confirmation in SPADE's GUI** for MCP clients without confirmation dialogs; such a run records "confirmed via GUI ticket", the time and the draft hash.
- **The proposal card** has a collapsed "Defaults used (N)" section listing every value SPADE will use by default.
- **Corrected or mitigated:**
  - **AI-N48 (Medium), mitigated:** with part of the model on the CPU the answers change; doctor and the Assistant page warn "Model partially on CPU: assistant quality degrades significantly (AI-N48)"; benchmarks and the release gate refuse such runs; SPADE never stops another program.
  - **AI-N50 (Low):** in cloud mode the prompt no longer says it runs on a local model (the local prompt is unchanged, byte for byte).
  - **AI-N51 (Low):** over MCP, a launch without a new proposal says "nothing to confirm … call propose_experiments".
  - **AI-N52 (Low):** values accepted with `use_defaults` are shown in the proposal, over MCP and in the GUI.
  - **AI-N53 (Low):** `spade doctor` no longer prints RAM just under 16 GB as "16.0 GB, below the 16 GB".
  - **AI-N54 (Medium):** with OpenAI-compatible providers, an empty model reply no longer breaks the next request (HTTP 400).
- **Documentation:** the beta guides, including the maintainer's β12 and β11 checks ([BETA_TESTING.md](BETA_TESTING.md)); a manual CI workflow that follows INSTALL.md word for word on Windows and macOS with Apple Silicon (`beta-install-proxy.yml`); [STAGE1_CLOSURE.md](STAGE1_CLOSURE.md); an invitation for testers ([BETA_INVITATION.md](BETA_INVITATION.md)).

No prompt, tool, threshold, envelope or default of the local assistant changed in the corrections above, except where stated.

## Hardware ([HARDWARE.md](HARDWARE.md), measured on one machine)

| | Minimum (works, slowly) | Recommended |
|---|---|---|
| RAM | 16 GB | 32 GB |
| GPU | None: the local assistant then takes about 8 minutes per turn on a 6-core CPU (not recommended; use a cloud model) | An NVIDIA GPU with at least 8 GB of VRAM (the model takes about 7.1 GB; a turn takes about 17 s) |
| Disk | About 3 GB for SPADE, plus 6.6 GB for the model | Same |
| CPU | 64-bit, 4 cores | 6 cores or more |

SPADE without the assistant needs no GPU.

## Known issues

| ID | Severity | Status | What it means for you |
|---|---|---|---|
| **AI-N30** | High | Open | The assistant does not meet its benchmarks: it is experimental |
| **AI-N28, AI-N36** | High | Open | The ESP32 int8 classifier is fragile, mostly at low speed |
| **AI-N29 (ESP32)** | High | Open for the ESP32 tier | Corrected for PC and RPi5 in v0.2.3 |
| **S-21** | Major | Open in the frozen v1 plants | When braking with a light load, the v1 plants keep a converter artifact. It is corrected in v2, the default |
| **AI-N26** | Medium | Mitigated in software | The C2000 re-measurement at 10 kHz is pending |
| **AI-N48** | Medium | Mitigated | With part of the model on the CPU the answers change. Doctor and the page warn |
| **Envelopes** | — | By design | Outside its trained speed range (40–220 rad/s for the PC and RPi5 classifiers) the interface gives no diagnosis |
| **GUI confirmation (C2)** | — | Documented limit | An MCP client whose model may edit files or run commands without asking you could confirm a launch by itself. Keep the client's permission prompts on, and do not use "never ask" modes (`assistant/MCP.md`) |
| **Cloud providers** | — | Optional, not benchmarked | Their quality with SPADE has not been measured; β11 (a real key) not executed. Gemini goes through Google's endpoint compatible with OpenAI, which Google marks beta. Ollama's own `/v1` endpoint runs with a 4096-token context (`assistant/PROVIDERS.md`) |
| — | — | Not tested by a person | Windows and macOS on users' machines (β5, β6: CI runners only); a cloud provider with a real key (β11); an MCP launch accepted by a person (β12: agent-operated only); AMD and Intel GPUs; Apple Silicon for the local assistant |
| — | — | Not on hardware | No model has run on an ESP32 or a Raspberry Pi 5; no real data |

The other open findings: [STAGE1_CLOSURE.md](STAGE1_CLOSURE.md) §3.

Everything is simulated.
