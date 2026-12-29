# Releasing SPADE

How a SPADE release is checked and published. Written 2026-11-16 (task B1). **Everything SPADE produces is simulated**: the gates check the software, not a machine.

Lesson of AI-N39 and AI-N40: a gate that depends on remembering something will be forgotten. AI-N39 passed every test and still never finished a turn in a real browser. AI-N40 was never evaluated above 220 rad/s while the GUI defaulted to 300 rad/s. Then AI-N42: a G6 that "selected" a model evaluated a different one. The gates are therefore a script, and the script says **manual** when it cannot check something, never **pass**.

## The gates

| Gate | What it checks | Automated by `scripts/release_gates.py` |
|---|---|---|
| G1 | Full suite (`pytest`, slow included): 0 failures; every xfail cites a finding | yes |
| G2 | `scripts/smoke_test.py --launch` | yes |
| G3 | CI (`tests.yml`) on the release commit: every job green | yes, with the `gh` CLI; otherwise manual |
| G4 | Fresh clone of the pushed branch, without `data/` or `workspace/`, Ollama unreachable: smoke, then every page in a real browser without an exception | yes, with Playwright and `uv`; otherwise manual |
| G5 | Assistant with the real model: `pytest --run-llm -m llm`, then **one real turn in a browser** | yes, with Ollama and Playwright; otherwise manual |
| G6 | AI Diagnostics: **every selectable classifier** at 80/150/220/300/350 rad/s. Inside its trained envelope: a prediction, healthy → normal or abstains. Outside: the no-diagnosis box and no prediction. The evaluated run must be the selected one (model badge). Plus the default sample and 350 rad/s in a real browser | AppTest sweep yes; browser part with Playwright, otherwise manual |
| G7 | Byte-for-byte regression tests and `tests/data` unchanged since the previous `v*` tag | yes |
| G8 | No absolute home path in tracked code, except the files listed in `HOME_PATH_ALLOWED` | yes |

## Running them

```bash
# from the dev worktree, with the commit to release checked out and pushed
PYTHONPATH=src:. .venv/bin/python scripts/release_gates.py --label v0.2.3 \
    --browser-python /path/to/a/python/with/playwright
# some gates only (for example after the CI finishes)
PYTHONPATH=src:. .venv/bin/python scripts/release_gates.py --label v0.2.3 --only G3
```

- Output: `docs/audit/release/<label>_gates.md` and `.json` (commit, times, command and result of each gate). Raw logs go to `--work` (a temporary directory by default).
- Exit code 0 only if every requested gate passes.
- Playwright is not a SPADE dependency. Use an interpreter that has it (`--browser-python`); system Chrome at `/usr/bin/google-chrome` is used when present. Every browser check opens the root `/` first.
- The app is stopped by the script itself (its own child process). By hand, use `fuser -k <port>/tcp`, never `pkill -f`.
- The G4 clone and its environment are built in a temporary directory and removed afterwards.

## Publishing (only after the eight gates pass, and with Luciano's OK for that release)

1. Bump the version: `pyproject.toml`, `src/driveflow/viz/components/citation.py` and the README (`tests/test_ui_contract.py` checks they agree).
2. Write `docs/RELEASE_NOTES_vX.Y.Z.md`: what is fixed, what is new, the open findings, "all results are simulated", the assistant's status.
3. Commit on `dev`, push, and wait for CI 5/5.
4. Fast-forward `main`, tag and publish, with no `--force`:

```bash
git fetch origin
git merge-base --is-ancestor origin/main <commit> && echo FF_OK
git push origin <commit>:refs/heads/main
git tag -a vX.Y.Z <commit> -m "SPADE vX.Y.Z"
git push origin vX.Y.Z
gh release create vX.Y.Z --verify-tag --title "SPADE vX.Y.Z" --notes-file docs/RELEASE_NOTES_vX.Y.Z.md
```

5. If `FF_OK` is not printed, or a step fails half way, undo nothing: record the exact output in `docs/audit/release/vX.Y.Z_published.md`.
6. A finding discovered after a release goes into that release's text as a "Known issue" line; the tag is never moved.

## Tags and releases kept on GitHub

Decision of Luciano (2026-12-29): GitHub keeps only the last one of each kind, today `v0.5.2`, `app-v6` and `fmu-v2` (the installer workflows and the FMU download need `fmu-v2`). The older ones were removed; their notes are in `docs/RELEASE_NOTES_*.md`, and the commits of the `v*`, `app-v*` and `fmu-v*` tags are in `main`. Deleting a tag or a release always needs Luciano's OK.

## The installers (`app-v*`)

Three systems, two workflows, started by hand on the same commit:

```bash
gh workflow run windows-installer.yml --ref <branch>     # SPADE-Setup-<version>-<commit>.exe
gh workflow run installers.yml --ref <branch>            # .deb, .pkg for Apple Silicon, .pkg for Intel
gh run download <run> --dir dist                         # both runs
gh release create app-vN --draft --latest=false --target <commit> --notes-file packaging/RELEASE_NOTES.md <the four files>
```

- Each workflow installs what it built on a clean system and checks it: smoke test, the FMU environment, the app on port 8501. The `.deb` is tried on Ubuntu 22.04, 24.04 and 26.04 and on Debian 12.
- What they do not check, and is **manual**: the first opening on a person's computer, with the warning for an unsigned program.
- `--latest=false`: the latest release stays the `v*` one.
- Publishing the draft needs Luciano's OK for that release.
- Linux and macOS: the program is read-only, and SPADE runs from a copy in the user's folder (`packaging/unix/launch.py`). An update replaces `src/`, overwrites the shipped files and keeps the rest; a shipped file that the user changed is first copied to `changed_before_update/`.
