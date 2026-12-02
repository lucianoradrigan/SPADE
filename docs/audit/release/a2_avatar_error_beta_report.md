# A2 (round 2026-12-02): AI-N49 corrected, and the beta report as a GitHub issue

Decisions of Luciano, 2026-12-02: **D3** the avatar's error is cleared when a turn ends normally; **D4** beta reports go through a GitHub issue template ("Beta report") with the zip attached, and the zip contains no personal paths, user names, computer name or environment variables. Everything SPADE produces is SIMULATED.

## AI-N49

- `viz/adapters/assistant_adapter.py::avatar_state`: `turn_ended` with `stopped` None clears the error and its label; a turn stopped by a limit or by repeated errors keeps it. Details in `docs/AI_TECHNICAL_AUDIT.md` §13.22.
- Real browser (`pytest --run-browser tests/browser/test_gui_cross_os.py -k ai_n49`, Chrome 2026-12-02, Linux): a recorded turn where `update_draft` fails with the finding's exact message and the model recovers. **Without the correction:** `AssertionError: [['error', 'controller_type is set by the draft itself (use set_plant / set_controller)'], ['error', …]]` (both avatars, side and compact header). **With it:** passed. The test also runs in the CI job `gui-browser` on Ubuntu, Windows and macOS.
- Changed existing test: `tests/assistant/test_assistant_events.py::test_tool_error_shows_until_the_next_turn` asserted the AI-N49 behaviour (error still shown after a turn that ended normally); it now asserts that the error is shown during the turn and cleared at its normal end (D3).

## Beta report

- `.github/ISSUE_TEMPLATE/beta_report.yml` ("Beta report"): a public-issue warning at the top; OS, CPU, RAM, GPU/VRAM, SPADE version, how the assistant was run (local GPU / local CPU / cloud key / MCP / not used), the five tasks of `docs/BETA_TESTING.md` (done or not, comments) and the zip.
- `docs/BETA_TESTING.md`: "Where to send it" is now the issue link (the `<por definir por Luciano>` placeholder is gone) with the warning that the issue is public; the CPU time per turn now quotes `docs/HARDWARE.md` (median 8.3 min, p90 10.6 min; it said 7.8 min, which matched no measured statistic).
- `driveflow/beta_report.py` (`spade doctor --report`): in addition to the home, SPADE and workspace folders and the user and computer names (C7), it now also rewrites a virtual environment's folder as `<python>` (a venv outside the home folder was left readable), removes the values of environment variables named like secrets (`*KEY*`, `*TOKEN*`, `*SECRET*`, `*PASSWORD*`, `*CREDENTIAL*`, `*AUTH*`), and removes anything shaped like an API key (Anthropic, OpenAI, OpenRouter `sk-…`, Google `AIza…`, Hugging Face `hf_…`, GitHub tokens) wherever it appears.
- Tests `tests/test_a2_beta_report_privacy.py`: a real zip generated with keys of five providers in the environment, a marker variable, and a worker log that leaks a key, the user and host names and the venv path: none of them, nor `PATH`, nor any key prefix, is in the zip; the template has the required fields and the public warning.
- Real run on this machine (`spade doctor --report --skip-smoke --skip-assistant`, 2026-12-02): `grep` for the user name, the host name, `/home/` and `/mnt/datos` over the unzipped files: no match.
