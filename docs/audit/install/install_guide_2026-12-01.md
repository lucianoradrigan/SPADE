# docs/INSTALL.md followed word for word on Linux (task C6, 2026-12-01)

**Machine:** a clean `ubuntu:24.04` Docker container (no GPU, its own network: it cannot see the host's Ollama), a new user `tester` with `sudo` and an empty home folder. The commands of the Linux section were run as written, in order, in one shell (the transcripts are `/mnt/datos/spade/r1201/c6/steps_*.log`, outside git). Everything SPADE produces is simulated.

## Where I had to improvise (and what changed in the guide)

| Step | What happened | Change |
|---|---|---|
| 1 → 6 | `curl -fsSL https://ollama.com/install.sh \| sh` stopped: "ERROR: This version requires zstd for extraction". A clean Ubuntu has no `zstd` | Step 1 now installs `git curl zstd` |
| 3 | The beta tag `v0.3.0b1` does not exist yet (D7), and `dev` did not have the `spade` command yet; the test used `git checkout integration/2026-12-01` (the branch with C1–C7) | The guide already says "until the beta tag exists, use `git checkout dev`" |
| 6 | No systemd in a container: Ollama does not start as a service | The guide already says "start it in another terminal with `ollama serve`" |
| 7 | `spade gui --host 0.0.0.0` instead of `spade gui`, only so that the host could open the container's page | None (a container detail, not a user step) |

A first pass of steps 1–5 in a container that shared the host's network showed the host's Ollama in `spade doctor` (assistant OK before step 6); that pass was repeated in an isolated container, where the doctor says `WARN assistant unavailable`, as the guide says.

## Results

| Step | Result |
|---|---|
| 1–2 | `uv 0.11.x` installed |
| 3–4 | clone, `uv venv --python 3.12`, `uv pip install -e ".[viz]"`: Python 3.12.16, TensorFlow 2.22.0, Streamlit 1.68.0; **2.9 GB** for the SPADE folder |
| 5 | `spade doctor`: 8 OK, 1 WARN (`assistant unavailable`), 0 FAIL, exit 0 |
| 6 | Ollama 0.40.19 installed (after adding `zstd`); `ollama pull qwen3.5:9b`: 6.2 GB; `spade doctor`: `assistant model … digest matches the pinned 56671c2ab938…` |
| 7 | `spade gui`: `/_stcore/health` answers `ok`; DC Motor → Run simulation works; the interface process uses 1.06 GB RSS after one simulation |
| 8 | First use of the assistant in a real Chrome (from the host): "Run the standard DC motor with a PI controller at 120 rad/s for 0.3 s" → the turn finished in **464.6 s on the CPU only** (no GPU in the container); the draft shows plant `dc_perm_ex_v2`, PI, 120 rad/s and 0.3 s with origin USER. Screenshot: `install_guide_2026-12-01_step8.png` |

**Observed in step 8** (the assistant is experimental, AI-N30; outcomes vary between sessions, AI-N48): it answered in Spanish to an English request; it asked "¿Confirmas…?" without proposing, so the **Run** button stayed disabled (BETA_TESTING.md now tells testers to answer the question); and the avatar kept showing an internal tool message ("controller_type is set by the draft itself…") after the turn had recovered (**AI-N49**, new).

**Verdict for β8:** the Linux guide, with the `zstd` fix, can be followed from scratch without improvising.

Not executed: the Windows and macOS sections (no such machines; β5, β6), the uninstall steps (they delete what was just measured; the container was removed instead).
