# SPADE v0.3.0b1: beta (pre-release)

> **Superseded by v0.3.0b2** (2026-12-06): AI-N53 and AI-N54 corrected; see [RELEASE_NOTES_v0.3.0b2.md](RELEASE_NOTES_v0.3.0b2.md).

**All results are simulated.**
- SPADE ingests no measured drive data.
- No `.tflite` file has run on a Raspberry Pi 5 or an ESP32.
- The only board measurements are on a TI C2000 (LAUNCHXL-F28379D), replaying simulated windows from flash.
- PLECS itself has never been run here.

**The assistant is experimental** (AI-N30): it does not meet its benchmarks, and its free text can state false things.

**Cloud models are optional and "not benchmarked".**
- By default the assistant runs locally (Ollama), and nothing leaves your computer.
- A cloud model is an option, with your own account.
- No cloud provider has been benchmarked with SPADE.

**A beta, published as a GitHub pre-release.** Decisions D2 and D3 of Luciano Radrigan, 2026-12-05: this version, its tag and its pre-release were authorized once, only if release gates G1–G8 pass. Evidence: `docs/audit/release/v0.3.0b1_gates.md`.
- **`main` is unchanged** and stays at v0.2.4. The stable `v0.3.0` will come after the beta tests, with a separate approval.
- **If the tests find problems,** the next beta is `v0.3.0b2`.
- **Package version:** `0.3.0b1`, as `spade doctor` and the sidebar show it.
- **Replaces `v0.3.0b1-rc1`,** a pre-release of 2026-12-03.

Install: [INSTALL.md](INSTALL.md) (`git checkout v0.3.0b1`). Test and report: [BETA_TESTING.md](BETA_TESTING.md).

## New for beta testers (since v0.2.4)

- **Cloud models, as an option** (decisions D7–D12 of 2026-12-02). Without a GPU the local model takes 8–10 minutes per turn, so the assistant can use a commercial model **with your own account**, in either of two ways:
  - **Your own MCP client:** Claude Code, Claude Desktop, Codex CLI or Gemini CLI. Run `spade mcp`; guides are in `assistant/MCP.md`.
  - **Your own API key in the Assistant page:** Anthropic, OpenAI, Google Gemini, or an endpoint compatible with OpenAI. This needs the optional extra `[cloud]`.

  How cloud mode works:
  - **Choosing it:** cloud mode is chosen per session, after a notice.
  - **While it is on:** a badge stays on screen, and each answer shows its tokens and an estimated cost.
  - **What is sent:** only the chat, the configurations, the simulated results and SPADE's documentation. Never your files.
  - **Keys:** never written anywhere (tested).
  - **What SPADE does not do:** it has no account login, and it never uses a subscription as its engine.

  Sources and data policies: `assistant/PROVIDERS.md`.
- **Confirmation in SPADE's GUI for MCP clients without confirmation dialogs.** A run confirmed this way records "confirmed via GUI ticket", the time and the draft hash.
- **The `spade` command:** `spade gui`, `spade doctor` and `spade mcp`.
- **The tester kit:** [BETA_TESTING.md](BETA_TESTING.md), plus `spade doctor --report` (a zip with no personal paths, user names, environment variables or API keys).
- **One installation guide** for Linux, Windows and macOS.
- **Measured hardware requirements** (below).
- **The proposal card in the Assistant page** has a collapsed **"Defaults used (N)"** section. It lists each value SPADE will use by default, including the stock motor values accepted with `use_defaults`.

## Fixed or mitigated

- **AI-N48 (Medium): mitigated.** If another program holds GPU memory, the model may load partly on the CPU, and then its answers change.
  - `spade doctor` and the Assistant page say "Model partially on CPU: assistant quality degrades significantly (AI-N48)".
  - Benchmarks and the release gate refuse runs that do not have the whole model on the GPU.
  - SPADE never stops another program.
- **AI-N50 (Low): corrected.** In cloud mode the assistant's prompt no longer says it runs on a local model. The local prompt is unchanged, byte for byte.
- **AI-N51 (Low): corrected.** Over MCP, asking to launch without a new proposal now says "nothing to confirm … call propose_experiments". Before, it listed tools that MCP does not offer.
- **AI-N52 (Low): corrected.** Values accepted with `use_defaults` are now shown in the proposal, both over MCP (`defaults_used`) and in the GUI ("Defaults used (N)").
- **Released before, in v0.2.4:** AI-N45 and AI-N47 (UTF-8 on Windows), AI-N49 (the avatar) and the assistant timeout by hardware.

## Hardware ([HARDWARE.md](HARDWARE.md), measured)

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
| **Envelopes** | — | By design | Outside its trained speed range (40–220 rad/s for the PC and RPi5 classifiers) the interface gives no diagnosis |
| **GUI confirmation (C2)** | — | Documented limit | An MCP client whose model may edit files or run commands without asking you could confirm a launch by itself. Keep the client's permission prompts on, and do not use "never ask" modes (`assistant/MCP.md`) |
| **AI-N48** | Medium | Mitigated | With part of the model on the CPU the answers change. Doctor and the page warn |
| **Cloud providers** | — | Not benchmarked | Their quality with SPADE has not been measured. Gemini goes through Google's endpoint compatible with OpenAI, which Google marks beta |
| — | — | Not tested by a person | Windows and macOS on real computers (β5, β6); a cloud provider with a real key (β11); an MCP launch accepted by a person (β12, so far only operated by the agent); Apple Silicon and AMD GPUs |

Everything is simulated.
