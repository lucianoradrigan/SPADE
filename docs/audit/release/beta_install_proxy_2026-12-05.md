# β5/β6-CI-proxy: INSTALL.md word for word on GitHub's Windows and macOS (Apple Silicon) runners (2026-12-06)

Round 2026-12-05, task T6, decision D7. **This is a proxy.** A fresh CI runner is not a person's computer, so **β5 (real Windows) and β6 (real Mac) stay pending (real machines).** Everything SPADE produces is simulated.

- **Workflow:** `.github/workflows/beta-install-proxy.yml`. It runs only by hand (`workflow_dispatch`), with the input `ref` (default `v0.3.0b1`). Jobs: `windows` on windows-latest, and `macos` on macos-latest, arm64 (Apple Silicon), checked with `uname -m`.
- **Steps:** each step "guide N" runs the commands of that step of `docs/INSTALL.md` as written. The steps marked "check" are not part of the guide.

## Runs

| Run | Trigger | Ref installed | Windows | macOS (arm64) |
|---|---|---|---|---|
| [47623125301](https://github.com/lucianoradrigan/SPADE/actions/runs/47623125301) | `gh workflow run beta-install-proxy.yml --ref feat/T6-install-ci-proxy -f ref=v0.3.0b1` | `v0.3.0b1` | **success** (13 min 53 s) | **success** (8 min 1 s) |
| [47623066014](https://github.com/lucianoradrigan/SPADE/actions/runs/47623066014) | push: a one-time trigger to register the workflow (see below) | `v0.3.0b1` (fallback) | success | success |

**Artifacts of 47623125301:** `beta-install-proxy-windows` and `beta-install-proxy-macos`. Each holds the `spade doctor --json` outputs, the browser JUnit file, the Ollama connection report, the Ollama server log, and the `spade doctor --report` zip. Artifacts expire after GitHub's retention period.

## What was checked

| | Windows | macOS (Apple Silicon) |
|---|---|---|
| **Guide steps 1–4** (Git, uv, clone at the tag, install) | Worked as written | Worked as written |
| **`spade doctor` before Ollama** | No FAIL. WARN `assistant` (no Ollama: expected) and WARN `ram` (see AI-N53). Version `driveflow 0.3.0b1` | No FAIL. WARN `assistant` (expected) and WARN `ram` (7.0 GB on the runner). Version 0.3.0b1 |
| **Ollama** (winget on Windows, brew on macOS) and a small model | Installed; `qwen3:0.6b` pulled | Installed; `qwen3:0.6b` pulled |
| **`spade doctor` after Ollama** | No FAIL. WARN `assistant model`: the pinned qwen3.5:9b is not downloaded, as expected here | Same |
| **`spade gui` in a real Chromium** (`tests/browser`) | **24 passed, 0 skipped** | **24 passed, 0 skipped** |
| **A real assistant turn through Ollama** (small model, connection only) | Connection OK: 6 model calls; the turn stopped at the error limit | Connection OK: 2 model calls |
| **`spade doctor --report` zip** | Written: MANIFEST, doctor, version, smoke, assistant turn, collector log | Written |

**The browser tests cover:**
- the 18 pages, with one simulation on each page that has one;
- the SIMULATED and AI SUGGESTION labels;
- the no-diagnosis box at 350 rad/s;
- a whole assistant turn on a recorded conversation;
- AI-N49;
- AI-N52 ("Defaults used (N)");
- cloud mode with a simulated provider.

**About the small model:** qwen3.5:9b (6.6 GB, about 7.1 GB in memory) does not fit in these runners' memory together with SPADE. So the job pulls `qwen3:0.6b` **only to test the connection to Ollama**. Its answers say nothing about the assistant's quality. On Windows the 0.6B model made tool errors until the turn stopped at its limit; the connection itself worked.

## Steps of INSTALL.md that needed a correction

**None.** No step of the Windows or macOS section failed as written on these runners.

Where a person would act, the workflow does the equivalent and says so in the step:
- **"Close and reopen PowerShell" after installing uv:** a new step is a new shell, and the installer's PATH entry is passed on with `GITHUB_PATH`.
- **winget's agreement prompts:** a person answers Y; the workflow uses `--accept-source-agreements --accept-package-agreements`.
- **Starting the server:** on a desktop the Ollama app starts it (Windows), or the user runs `ollama serve` in another terminal (macOS). On the runners it is started in the background.
- **Not guide steps:** installing `pytest` and `playwright` (the `[dev]` extra) to drive a browser.

## Finding

**AI-N53 (Low):** on Windows, doctor said "16.0 GB, below the 16 GB the assistant needs". The runner has just under 16 GB, and the value was rounded up to the limit. It was corrected after the tag (two decimals near the limit; the threshold is unchanged) and is a candidate for `v0.3.0b2`. See `AI_TECHNICAL_AUDIT.md` §13.26.

The tag `v0.3.0b1` was not moved.

## Deviation: how the workflow was registered

GitHub dispatches a workflow by hand only once it knows it: from the default branch (`main`, which this round may not push to), or after one run on a branch. To get that one run:
- **commit `417bb1f`** added a `push` trigger limited to the branch `feat/T6-install-ci-proxy` and to the workflow file itself;
- **commit `2337c7e`** removed it.

The workflow left on the branch, and merged to `dev`, has only `workflow_dispatch`, so it never runs on a push (D7). To run it again before it reaches `main`:

    gh workflow run beta-install-proxy.yml --ref dev -f ref=v0.3.0b1
