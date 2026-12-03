# SPADE beta v0.3.0b1: criteria and their state

Round 2026-12-01, task C8 (decision D7: everything is prepared; **the beta tag is not created** until Luciano's own tests on a real Windows and a real macOS computer). Each criterion says how it is checked and where its evidence is. **Everything SPADE produces is simulated.**

State on 2026-12-02 (candidate commit `f6c7885` on `dev`):

| # | Criterion | How it is checked | State | Evidence |
|---|---|---|---|---|
| β1 | G1–G8 green on the candidate commit | `scripts/release_gates.py --label v0.3.0b1-candidate` | **met**: G1–G8 all pass (G5 on its re-run: the first run failed because another session held the GPU; see the notes) | `audit/release/v0.3.0b1-candidate_gates.md` |
| β2 | The whole interface on the 3 OS (CI, with cassettes) | CI job `gui-browser` (C3) on `dev` | **met** (Ubuntu, Windows, macOS) | CI run 46768810395 on `integration/2026-12-01`, jobs `gui-browser` 3/3 |
| β3 | `spade doctor` and `spade gui` on the 3 OS (CI) | CI `smoke` job: doctor without Ollama, `spade` command, compat tests from a folder with spaces and non-ASCII characters, cmd and PowerShell (C1, C2) | **met** (Ubuntu, Windows, macOS) | CI run 46768810395, jobs `smoke` 3/3 (doctor without Ollama, `spade --version`, `spade doctor`, `tests/compat/test_spade_cli.py`, `tests/assistant/test_ai_n45_mcp_utf8.py`) |
| β4 | A real turn with `qwen3.5:9b` on **Linux** | G5 (one real turn in Chrome) | **met**: one real turn in Chrome with the pinned model (115 s, GPU shared with another job) | `audit/release/v0.3.0b1-candidate_gates.md` (G5) |
| β5 | A real turn with `qwen3.5:9b` on **Windows** | **Manual, Luciano**, with the tester kit (`spade doctor --report`, BETA_TESTING.md) | **pending (manual)** | — |
| β6 | A real turn with `qwen3.5:9b` on **macOS** | **Manual, Luciano or a tester**, with the tester kit | **pending (manual)** | — |
| β7 | AI-N44 corrected or "not confirmed" with evidence | Block B | **met: not confirmed** (the drop follows the model server's session, not SPADE's code; AI-N48 opened) | `audit/assistant/ai_n44.md` |
| β8 | INSTALL followed from scratch on Linux without improvising | C6, a clean Ubuntu 24.04 container, new user | **met** after one fix to the guide (the Ollama installer needs `zstd`, now in step 1) | `audit/install/install_guide_2026-12-01.md` |
| β9 | Hardware requirements measured and published | C5 | **met** (one machine; GPU and CPU only; what was not measured is listed) | `HARDWARE.md`, `audit/install/c5_hardware.json` |
| β10 | Known issues listed (AI-N28, AI-N30, AI-N36, ESP32, envelopes, all simulated) | Draft notes | **met** | `RELEASE_NOTES_v0.3.0b1.md` (DRAFT) |
| β11 | Cloud mode with a **real** provider and a real key (round 2026-12-02, D11) | **Manual, Luciano, with his own key**: `export ANTHROPIC_API_KEY=...` (or another provider's), `spade doctor --check-cloud`, the Assistant page in cloud mode for tasks 4–5 of BETA_TESTING.md; then `python experiments/benchmark_assistant_providers.py --max-usd 2` | **pending (manual)** | — (`audit/assistant/providers_benchmark.md`: "not executed: no API keys") |
| β12 | MCP with a real client, a launch **accepted** interactively | **Manual, Luciano, with Claude Code**: `claude mcp add --transport stdio spade -- <SPADE>/.venv/bin/spade mcp`, the three checks of `assistant/MCP.md`, accepting the confirmation dialog in check 3 | **pending (manual)**; non-interactive runs of Claude Code and Codex CLI done (confirmation cancelled/declined, nothing launched) | `audit/assistant/c3_mcp_clients.md` |

**Verdict: β1–β4 and β7–β10 are met. Ready for β5 and β6** (listo para β5 y β6).

## What Luciano does for β5 and β6

1. On the Windows computer: follow [INSTALL.md](INSTALL.md), section Windows, from the start (Git, `uv`, clone, `uv pip install -e ".[viz]"`, `spade doctor`, Ollama, `ollama pull qwen3.5:9b`, `spade doctor` again: the `assistant model` line must say the digest matches).
2. `spade gui`, then the five tasks of [BETA_TESTING.md](BETA_TESTING.md); task 4 is the real turn with `qwen3.5:9b` (β5).
3. `spade doctor --report` and keep the zip (it lists what it contains in `MANIFEST.md`).
4. The same on the Mac (β6), section macOS.
5. If both pass, the beta can be tagged: run the gates on the candidate, then the publication steps of [RELEASING.md](RELEASING.md) with the tag `v0.3.0b1` (a prerelease).
