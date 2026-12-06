# SPADE stage 1: closure (v0.3.0)

Written 2026-12-06 (round "closing stage 1", task E3). Decisions D1–D7 of Luciano Radrigan, 2026-12-06. **Everything SPADE produces is simulated.**

`v0.3.0` closes stage 1. This page says what SPADE is in that version, how each beta criterion was checked, which findings are still open, what is **not** validated, and the plan for stage 2.

## 1. What SPADE is in v0.3.0

SPADE (**S**imulation **P**latform for **A**nalysis, **D**iagnosis & **E**lectric drives) is a workbench that simulates electric drives and power converters, tunes their controllers and diagnoses simulated faults.

- **Plants** (`configs/plant_catalog.yaml`):
  - permanently excited DC motor, with a one-quadrant converter: the v2 plants (`dc_perm_ex_v2`, `dc_pmg132_v2`, S-21 corrected, the default) and the frozen v1 plants (`dc_perm_ex_v1`, `dc_pmg132_v1`, GEM-faithful);
  - salient PMSM (dq current control);
  - voltage source converter with an L-C filter;
  - averaged synchronous buck converter;
  - external circuit plants as FMUs (OpenModelica; PLECS FMUs are supported but PLECS itself has never been run here).
- **Controllers:** PI (DC motor, buck), MPC (DC motor, VSC), FOC with MTPA (PMSM), DPC (a neural controller for the VSC) and RL policies (DQN, DDPG) in the RL Lab. Tuning Studio tunes them in simulation.
- **Diagnosis:** small neural classifiers of simulated DC-motor faults for three tiers (PC, Raspberry Pi 5, ESP32), each with its declared speed envelope (outside it, no diagnosis), plus exported `.tflite` and C2000 C kits.
- **Assistant ("PhD. Radrigan"), experimental:**
  - **local by default:** `qwen3.5:9b` through Ollama, pinned by tag and digest; nothing leaves the computer;
  - **cloud, optional:** your own API key (Anthropic, OpenAI, Google Gemini, an endpoint compatible with OpenAI) or your own MCP client; not benchmarked;
  - it drafts simulations and tuning runs, and launches nothing until you confirm.
- **MCP:** `spade mcp` exposes the assistant's tools to an MCP client (Claude Code, Claude Desktop, Codex CLI, Gemini CLI). A launch needs the client's confirmation dialog or a ticket confirmed in SPADE's GUI.
- **`spade doctor`:** checks the computer (Python, packages, RAM, GPU, Ollama, the pinned model and where it is loaded) and says what to do. `spade doctor --report` writes an anonymized zip for beta reports.
- **`spade gui`:** the Streamlit interface, 18 pages.

## 2. Beta criteria β1–β12

Evidence types:
- **real**: run here, on this project's own machine or CI, for this exact criterion.
- **agent-operated**: a real program, but operated by Claude Code (the agent), not by a person.
- **proxy**: a stand-in, not the criterion itself (for example a CI runner instead of a user's computer).
- **not executed**: with the reason.

| # | Criterion | Evidence type | State | Evidence |
|---|---|---|---|---|
| β1 | G1–G8 green on the release commit | real | met | [`audit/release/v0.3.0_gates.md`](audit/release/v0.3.0_gates.md); betas: [`v0.3.0b2_gates.md`](audit/release/v0.3.0b2_gates.md), [`v0.3.0b1_gates.md`](audit/release/v0.3.0b1_gates.md) |
| β2 | The whole interface on the 3 OS | real (CI, recorded conversations) | met | CI job `gui-browser` on Ubuntu, Windows and macOS (`.github/workflows/tests.yml`) |
| β3 | `spade doctor` and `spade gui` on the 3 OS | real (CI) | met | CI job `smoke` on Ubuntu, Windows and macOS |
| β4 | A real turn with `qwen3.5:9b` on Linux | real | met | G5 of each gate run (one real turn in Chrome, whole model on the GPU) |
| β5 | A real turn with `qwen3.5:9b` on Windows | **proxy** | not met on a user's machine; does not block the closure (D3) | [`audit/release/beta_install_proxy_2026-12-05.md`](audit/release/beta_install_proxy_2026-12-05.md): INSTALL.md word for word on GitHub's windows-latest runner, success, 24/24 browser tests, the Ollama connection with a small model |
| β6 | A real turn with `qwen3.5:9b` on macOS | **proxy** | not met on a user's machine; does not block the closure (D3) | Same file: GitHub's macOS runner with Apple Silicon, success, 24/24 browser tests |
| β7 | AI-N44 corrected or "not confirmed" | real | met (not confirmed) | [`audit/assistant/ai_n44.md`](audit/assistant/ai_n44.md) |
| β8 | INSTALL.md from scratch on Linux | real (clean container) | met | [`audit/install/install_guide_2026-12-01.md`](audit/install/install_guide_2026-12-01.md) |
| β9 | Hardware requirements measured | real (one machine) | met | [`HARDWARE.md`](HARDWARE.md) |
| β10 | Known issues listed | real | met | [`RELEASE_NOTES_v0.3.0.md`](RELEASE_NOTES_v0.3.0.md) |
| β11 | Cloud mode with a real provider and key | **not executed: no API key** (proxy only) | the cloud is "not benchmarked"; does not block the closure (D4) | Proxy: [`audit/assistant/b11_local_proxy.md`](audit/assistant/b11_local_proxy.md) (cloud mode against the local Ollama's `/v1`, a fake key, no cost); [`audit/assistant/providers_benchmark.md`](audit/assistant/providers_benchmark.md) (not executed: no API keys) |
| β12 | MCP with a real client, a launch accepted interactively | **agent-operated** | met (agent-operated); human pass pending (D4) | [`audit/assistant/b12_claude_code_interactive.md`](audit/assistant/b12_claude_code_interactive.md), [`audit/assistant/b12_recheck_2026-12-05.md`](audit/assistant/b12_recheck_2026-12-05.md) |

Details and history: [`BETA_CHECKLIST.md`](BETA_CHECKLIST.md).

## 3. Open findings

Full lists: [`AI_TECHNICAL_AUDIT.md`](AI_TECHNICAL_AUDIT.md) (`AI-N…`) and [`SIMULATION_STABILITY_REPORT.md`](SIMULATION_STABILITY_REPORT.md) (`S-…`). Next free IDs: S-25 and AI-N55.

| ID | Severity | State in v0.3.0 |
|---|---|---|
| **S-21** | Major | Corrected in the v2 plants (the default); **open in the frozen v1 plants**, which keep a converter artifact when braking with a light load, with a warning |
| **AI-N30** | High | **Open.** The assistant does not meet its pre-registered benchmarks: it is experimental |
| **AI-N28, AI-N36** | High | **Open.** The ESP32 int8 classifier is fragile (int8 quantization; the B4 retraining failed its gate) |
| **AI-N29** | High | Corrected for PC and RPi5; **open for the ESP32** (low speed) |
| **AI-N27** | High | Mitigated for PC and RPi5; open for the ESP32 (trained on data with S-21) |
| **AI-N26** | Medium | Mitigated in software (runs record their sample rate, 10 kHz); **the C2000 re-measurement is pending** (the visit) |
| **AI-N48** | Medium | **Mitigated.** With part of the model on the CPU the assistant's answers change; doctor and the page warn, and the gates refuse such runs |
| AI-N13, AI-N17 | High | Open: no usable out-of-distribution detector for ball/cage faults; the 5-class classifier carries none |
| AI-N20, AI-N21 | High | Open: the distilled residual detectors for RPi5/ESP32 fail their criteria |
| AI-N14, AI-N15, AI-N16, AI-N24, AI-N25 | Medium | Open: low-speed generalization (an earlier model), VSC PINN bias and coverage, C2000 latency and arena of two models |
| S-17, S-18 | Low, Medium | Open: Euler sub-step clock; the single Euler step of the native DC plant changes what diagnosis sees (datasets regenerated with the reference) |
| **Envelopes** | — | By design: outside a classifier's trained speed range the interface gives no diagnosis |
| **C2 (GUI confirmation)** | — | Documented limit: an MCP client whose model may run commands without asking could confirm a launch by itself; keep permission prompts on |

Corrected in this stage's last betas: AI-N50, AI-N51, AI-N52 (v0.3.0b1), AI-N53, AI-N54 (v0.3.0b2).

## 4. What is not validated

- **Windows and macOS only on CI.** They were validated on GitHub's runners following `INSTALL.md` word for word, not yet on users' machines (β5, β6).
- **The cloud is not benchmarked and β11 was not executed** (no API key). Only a local proxy without a key was run.
- **β12 has no human pass.** The real Claude Code dialog was operated by the agent.
- **No model has run on an ESP32 or a Raspberry Pi 5.** The `.tflite` files are exported, not hardware-verified.
- **The C2000 work is pending:** the visit to re-measure with the 10 kHz manifest (AI-N26) and the B4 kits has not happened.
- **No real data.** SPADE ingests no measured drive data.
- **Everything is simulated.** No result is a measurement of a real machine.
- Also not measured: Apple Silicon and AMD or Intel GPUs for the local assistant (`HARDWARE.md`), and the Phase 2 of the assistant (datasheets: criteria approved, not executed).

## 5. Stage 2 roadmap

1. **Human beta checks and reports:** β5 (Windows) and β6 (macOS) on real machines, β11 with a real key, β12 by hand; the testers' "Beta report" issues on `v0.3.0` ([`BETA_INVITATION.md`](BETA_INVITATION.md), [`BETA_TESTING.md`](BETA_TESTING.md)).
2. **The visit to the C2000:** re-measure with the corrected manifest ([`audit/b4/c2000_visit_kit.md`](audit/b4/c2000_visit_kit.md)).
3. **Phase 2 of the assistant (datasheets):** it needs the maintainer's own photos and datasheets.
4. **The pre-registered widening of the envelopes.**
5. **The ESP32 round** (AI-N28, AI-N29, AI-N36).
6. **The induction motor.**

Everything is simulated.
