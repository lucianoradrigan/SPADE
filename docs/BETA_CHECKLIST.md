# SPADE beta (v0.3.0b1, v0.3.0b2) and stage 1 closure (v0.3.0): criteria and their state

Round 2026-12-01, task C8 (decision D7: everything is prepared; **the beta tag is not created** until Luciano's own tests on a real Windows and a real macOS computer). Each criterion says how it is checked and where its evidence is. **Everything SPADE produces is simulated.**

State on 2026-12-03 (pre-release `v0.3.0b1-rc1` = `d0efb79` on `dev`: v0.2.4 + cloud providers C1–C9 + AI-N48 mitigated, AI-N50 corrected, GUI-ticket record; G1–G8 pass, `audit/release/v0.3.0b1-rc1_gates.md`):

| # | Criterion | How it is checked | State | Evidence |
|---|---|---|---|---|
| β1 | G1–G8 green on the candidate commit | `scripts/release_gates.py --label v0.3.0b1-rc1` | **met**: G1–G8 pass on `d0efb79` (2026-12-03; G5 with the whole model on the GPU, 9/9 readings), published as the pre-release `v0.3.0b1-rc1`. Earlier candidate `7ed14db`: also met (G3 after a re-run of cancelled macOS jobs) | `audit/release/v0.3.0b1-rc1_gates.md`; earlier `audit/release/v0.3.0b1-candidate-2026-12-02_gates_attempt1.md`, `…-G3rerun_gates.md` |
| β2 | The whole interface on the 3 OS (CI, with cassettes) | CI job `gui-browser` (C3) on `dev` | **met** (Ubuntu, Windows, macOS) | CI run 46768810395 on `integration/2026-12-01`, jobs `gui-browser` 3/3 |
| β3 | `spade doctor` and `spade gui` on the 3 OS (CI) | CI `smoke` job: doctor without Ollama, `spade` command, compat tests from a folder with spaces and non-ASCII characters, cmd and PowerShell (C1, C2) | **met** (Ubuntu, Windows, macOS) | CI run 46768810395, jobs `smoke` 3/3 (doctor without Ollama, `spade --version`, `spade doctor`, `tests/compat/test_spade_cli.py`, `tests/assistant/test_ai_n45_mcp_utf8.py`) |
| β4 | A real turn with `qwen3.5:9b` on **Linux** | G5 (one real turn in Chrome) | **met**: one real turn in Chrome, 26 s (2026-12-03; another session held about 11.5 GB of the GPU) | `audit/release/v0.3.0b1-candidate-2026-12-02_gates_attempt1.md` (G5) |
| β5 | A real turn with `qwen3.5:9b` on **Windows** | **Manual, Luciano**, with the tester kit (`spade doctor --report`, BETA_TESTING.md) | **pending (real machines)**. β5/β6-CI-proxy (2026-12-06, a proxy, not this criterion): INSTALL.md word for word on GitHub's Windows runner, success, 24/24 browser tests, no guide step to correct (`audit/release/beta_install_proxy_2026-12-05.md`) | — |
| β6 | A real turn with `qwen3.5:9b` on **macOS** | **Manual, Luciano or a tester**, with the tester kit | **pending (real machines)**. β5/β6-CI-proxy (2026-12-06, a proxy, not this criterion): INSTALL.md word for word on GitHub's macOS runner (Apple Silicon), success, 24/24 browser tests, no guide step to correct (`audit/release/beta_install_proxy_2026-12-05.md`) | — |
| β7 | AI-N44 corrected or "not confirmed" with evidence | Block B | **met: not confirmed** (the drop follows the model server's session, not SPADE's code; AI-N48 opened) | `audit/assistant/ai_n44.md` |
| β8 | INSTALL followed from scratch on Linux without improvising | C6, a clean Ubuntu 24.04 container, new user | **met** after one fix to the guide (the Ollama installer needs `zstd`, now in step 1) | `audit/install/install_guide_2026-12-01.md` |
| β9 | Hardware requirements measured and published | C5 | **met** (one machine; GPU and CPU only; what was not measured is listed) | `HARDWARE.md`, `audit/install/c5_hardware.json` |
| β10 | Known issues listed (AI-N28, AI-N30, AI-N36, ESP32, envelopes, all simulated) | Draft notes | **met** | `RELEASE_NOTES_v0.3.0b1.md` (DRAFT) |
| β11 | Cloud mode with a **real** provider and a real key (round 2026-12-02, D11) | **Manual, Luciano, with his own key**: `export ANTHROPIC_API_KEY=...` (or another provider's), `spade doctor --check-cloud`, the Assistant page in cloud mode for tasks 4–5 of BETA_TESTING.md; then `python experiments/benchmark_assistant_providers.py --max-usd 2` | **pending (real provider, Luciano's key)**. β11-local-proxy (2026-12-06, a proxy, not this criterion): cloud mode against the local Ollama's /v1 with a fake key: notice, badge, AI-N50 phrase, cost without an invented price, origin label of a confirmed run and no key in any written file all checked; found AI-N54 (corrected after the tag) | `audit/assistant/b11_local_proxy.md`; `audit/assistant/providers_benchmark.md` (not executed: no API keys) |
| β12 | MCP with a real client, a launch **accepted** interactively | The real Claude Code TUI: on `v0.3.0b1-rc1` (2026-12-04) and on `v0.3.0b1` (2026-12-06, T4). Accept queued 1 job; a repeated launch (answer `NOTHING_TO_CONFIRM`, AI-N51 resolved) and a Decline launched nothing | **met (agent-operated); human pass pending**: the keys in the real dialog were pressed by Claude Code (the agent), not by a person. Luciano's own pass: `BETA_TESTING.md`, "β12 by hand (5 minutes)" | `audit/assistant/b12_claude_code_interactive.md`, `audit/assistant/b12_recheck_2026-12-05.md` |

**Closure of stage 1 (2026-12-06, decisions D3 and D4 of Luciano):** β5, β6, β11 and the human pass of β12 **do not block** `v0.3.0`. They move to stage 2, as beta reports. Their evidence stays what it is:
- **β5, β6: proxy.** GitHub's Windows and macOS (Apple Silicon) runners, following INSTALL.md word for word; the notes say "Windows and macOS validated on CI runners following INSTALL.md; not yet on users' machines."
- **β11: not executed: no API key.** The cloud is "not benchmarked". Only the local proxy without a key was run.
- **β12: met (agent-operated); human pass pending.**

None of them is marked met by a proxy or by the agent. Summary with every evidence type: [STAGE1_CLOSURE.md](STAGE1_CLOSURE.md) §2. Betas: `v0.3.0b1` and `v0.3.0b2` (pre-releases; gates `audit/release/v0.3.0b2_gates.md`); stable: `v0.3.0` (gates `audit/release/v0.3.0_gates.md`).

**Verdict (2026-12-04): β1–β4, β7–β10 and β12 (agent-operated) are met. Still pending, and they cannot be done on this Linux machine: β5 and β6 (real Windows and macOS) and β11 (a real cloud provider: no API key in the environment). Pre-release `v0.3.0b1-rc1` published; final tag `v0.3.0b1` not created.**

## What Luciano does for β5 and β6

1. On the Windows computer: follow [INSTALL.md](INSTALL.md), section Windows, from the start (Git, `uv`, clone, `uv pip install -e ".[viz]"`, `spade doctor`, Ollama, `ollama pull qwen3.5:9b`, `spade doctor` again: the `assistant model` line must say the digest matches).
2. `spade gui`, then the five tasks of [BETA_TESTING.md](BETA_TESTING.md); task 4 is the real turn with `qwen3.5:9b` (β5).
3. `spade doctor --report` and keep the zip (it lists what it contains in `MANIFEST.md`).
4. The same on the Mac (β6), section macOS.
5. If both pass, the beta can be tagged: run the gates on the candidate, then the publication steps of [RELEASING.md](RELEASING.md) with the tag `v0.3.0b1` (a prerelease).
