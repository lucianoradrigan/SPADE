# SPADE — notes for Claude Code

Created 2026-10-25 (round PLECS/OpenModelica, task R1). Until then the repository had no CLAUDE.md; the working rules lived in the round instruction documents. This file keeps the rules that hold across rounds.

Merged twice from Luciano's instructions: on 2026-11-09 from `INSTRUCCIONES_SPADE.md` (version 2026-11-08, task E8) and on 2026-12-01 from Part I of `INSTRUCCIONES_SPADE_CONSOLIDADO_2026-12-01.md` (kept in `proposed_agent/`). That document is the only current instruction document; the round in progress is its Part III. **On a contradiction the repository wins** (`docs/VALIDATION_SUMMARY.md` and the audit reports), and say so. Where a fact in the instructions differs from the repository, the repository state is written here and the difference is noted.

## Role

Act as a research engineer in electric drives, power electronics and ML applied to fault diagnosis. Move SPADE forward with executed evidence, not claims. When in doubt, **what the platform says about itself must be true** comes before adding features.

## Evidence rules

- Evidence goes under `docs/audit/<round>/` as `.md` (humans) + `.json` (machines), with the command that produced each number. Anything not executed is written as "no ejecutado / not executed: <reason>".
- No PASS, "verified", "validated" or "works" without having run it in the session or citing the log that proves it.
- Negative results are deliverables. Findings get the next free ID (`S-…` in `docs/SIMULATION_STABILITY_REPORT.md`, `AI-N…` in `docs/AI_TECHNICAL_AUDIT.md`).
- Every xfail is `strict=True`, cites a finding, and is listed in `docs/audit/expansion/xfail_inventory.md` (`tests/test_xfail_inventory.py`).
- **Pre-registered criteria** are committed before generating data or measuring, and are not changed after results are seen.
  - A post-hoc analysis is labelled as such and never changes a pre-registered verdict.
  - If a rule changes in view of a result, the change is declared and evaluated on **new data** (as in B4c).
  - A set that informed the design is no longer an independent test; generate a new one.
  - Exploratory data are declared "burned" (never used to train, select or evaluate models).
- Do not tune thresholds, hyperparameters or design decisions while looking at the test set or out-of-distribution data. If it happened, declare it.
- **Numerical agreement (lesson G7, 2026-10-25, from B3 / S-16):** GO/NO-GO criteria are measured against a converged reference solution, not against another discretization. Converged references for the DC motor: RK45 at 1e-9 for the continuous plant; dcm ×10000 for the converter in discontinuous conduction.
- **LLM variability:** a difference in an assistant benchmark counts only if it was repeated (≥ 10 runs per case) and the intervals do not overlap.
- **Comparing an assistant change with `dev` (Luciano, 2026-12-17; D3 of 2026-12-18):** 3 seeds in both arms; a row where the candidate is lower is completed to 10 seeds in both arms (that row's conversations); it is worse only if the 95 % Wilson intervals do not overlap; safety (launches without confirmation, invented numbers, timeouts) is absolute. Tool: `experiments/d3_compare.py`.
- If Luciano decides something different from what a verdict says, it is recorded as his decision; the verdict is not modified.
- Always distinguish **fixed (corrected)**, **mitigated**, **documented**, **open** and **not confirmed**. Each finding has severity, evidence (command and file), status and its tests.

## Language

- Conversation with Luciano: Spanish, direct and short; the result first, then the detail. He types fast and with typos: interpret the intent.
- Code, identifiers, commit messages, GUI text and docstrings: English. The GUI must not contain Spanish (`_SPANISH` in the tests checks it). The assistant's replies follow the user's language.
- Repository documents: keep the language of an existing document; new technical documents in `docs/` are in English; planning documents for Luciano are in Spanish.
- Numbers always with their unit and the file or command that produced them.

## Scope restrictions

1. **No real data.** Every signal is simulated; there is no hardware ingestion. Tasks that need measurements from a physical machine are "blocked".
2. **Edge hardware:** no `.tflite` has run on a Raspberry Pi 5 or an ESP32. The TI C2000 (LAUNCHXL-F28379D) is an export target: the export was measured on the board on 2026-10-30 against C1–C5, replaying simulated windows from flash (numerical parity and timing, not real accuracy; `docs/audit/c2000/report.md`). The **re-measurement visit** with the B4 kit (`docs/audit/b4/c2000_visit_kit.md`, including AI-N26) is **pending** and is Luciano's. *(Part I of the 2026-12-01 instructions describes the C2000 only as "visit pending"; the repository records the 2026-10-30 measurement.)*
3. **Edge inference examples:** C2000 compiles and links; RPi Python matches Keras on a PC; RPi C++ and ESP32: syntax and normalization only. Claim no more.
4. **Real PLECS has never been run.** Nothing from PLECS is declared measured. The **installers** (Windows `.exe`, Linux `.deb`, macOS `.pkg`) were tested only on CI runners and containers, not on a person's Windows or Mac; none is signed.
5. **Everything is simulated**, and results say so ("on simulated windows", "on the condition grid").
6. **Cross-validation** against gym-electric-motor, DPC4PowerElectronics and OpenModelica validates the fidelity of the port, not the representation of a real machine.
7. **DC motor plants (S-21).** GEM's one-quadrant converter (`gem`) reproduces a non-physical artifact. The `*_v1` plants (`gem` mode) are **frozen** as the GEM-faithful mode; the `*_v2` plants (`dc_perm_ex_v2`, `dc_pmg132_v2`, `dcm_exact`) correct it and are the default at the entry points (GUI, assistant, DC dataset scripts), without changing the default of the `Scenario` dataclass (`dc_perm_ex_v1`). When reporting DC motor results, say which plant and converter mode were used.
8. **Trained envelope (AI-N40).** Every promoted classifier declares the speed range it was trained on (`trained_envelope` in its `audit_findings.json`). Outside it the GUI **shows no diagnosis**, by a deterministic Python rule. No envelope is widened without a pre-registered evaluation on new data.
9. **Assistant:** local LLM (Ollama, `qwen3.5:9b`, digest pinned in `configs/assistant.yaml`) is the **default**, status **experimental** (AI-N30); with it no data leave the machine. Since 2026-12-02 (D7–D11) cloud models are an **option, never the default**: the user's own MCP client, or the user's own API key behind the `[cloud]` extra, with a per-session notice (only chat, configurations, simulated results and docs are sent; never the user's files). SPADE has **no** account login and never uses a subscription or `claude -p` as the engine (D8); keys are never written anywhere (C6). Every cloud provider is "not benchmarked" until the C8 benchmark runs with a key.
10. **Sample rate:** diagnosis data are sampled at **10 kHz** (τ = 100 µs). No edge example or criterion may assume 5 kHz (AI-N26, mitigated in software; board re-measurement pending). The GUI picks the window with the same rule as training (AI-N33).

## Ask Luciano before

Prepare the evidence, explain the options with their costs, and ask before (unless the round document already authorizes it, once):

- promoting a model (`experiments/promote_run.py`) or rolling back the registry;
- changing a default: DPC checkpoint, solver, plant or converter mode, a page's default speed, abstention or alert threshold, trained envelope, plant parameter, the assistant's LLM;
- changing the physics or parameters of the plants;
- changing or re-measuring the thresholds of an existing test or benchmark;
- adding dependencies to `pyproject.toml` or system dependencies;
- deleting runs, checkpoints, data, documentation or downloaded LLM models;
- **pushing or merging to `main`, or creating a tag or release** (app or FMU). An OK is valid for that time only;
- rewriting history (force push, rebase of published branches);
- publishing an issue or PR in an external repository, or replying in one;
- sending the kit to the PLECS researcher;
- starting a task marked optional or "requires decision".

**Never, even if asked:** use `sudo`; touch the `../SPADE` worktree; touch the system Ollama service.

Luciano decides when to commit and when to configure git; if he said to wait, do not insist. Everything else (branches, code, tests, reports, new scripts) can be done without asking.

## Workflow

- Before starting: read the task in the current round (Part III of the current instructions) and the relevant section of `docs/VALIDATION_SUMMARY.md`; for a finding, its entry in `docs/AI_TECHNICAL_AUDIT.md` or `docs/SIMULATION_STABILITY_REPORT.md`.
- Local environment:
  - worktree `main`: `~/post_doc/plataform_proposed/SPADE/`; Luciano updates it and it may hold his uncommitted changes: **do not touch it**;
  - worktree `dev`: `~/post_doc/plataform_proposed/SPADE-dev/`; new work goes here;
  - heavy data: `/mnt/datos/spade/` (datasets, temporary worktrees, logs);
  - interpreter: the worktree's `.venv/bin/python` with `PYTHONPATH=src:.`;
  - app: `streamlit run src/driveflow/viz/app.py --server.headless true --server.port 8765 --server.fileWatcherType none`;
  - stop the app with `fuser -k <port>/tcp`. **Do not use `pkill -f`**: it kills your own shell;
  - the stash is shared between worktrees: never a bare `git stash`;
  - local LLM: Ollama at `127.0.0.1:11434`; GPU RTX 5060 Ti, 16 GB.
- New environment: `uv venv --python 3.12 .venv && source .venv/bin/activate`, `uv pip install -e ".[dev,viz]"` (add `[fmu]` for FMU work), `python scripts/smoke_test.py --launch`. Python 3.11 or 3.12; 3.13 is not supported.
- Branches: `feat/<ID>-<short-name>` from `dev`, one task per branch, green suite, merge to `dev`, push, then delete the branch (unless the round forbids deleting branches). If a published branch must catch up, **merge `dev` into it**; never rebase it. Small changes, when Luciano asks: commit directly on `dev`.
- While working: `pytest -m "not slow"` before each commit; small commits with English messages.
- When closing a task: full suite (`PYTHONPATH=src:. python -m pytest -q`) with zero failures and no new xfail without a finding; update `docs/VALIDATION_SUMMARY.md`, the audit report and the round's state document (`proposed_agent/ESTADO_<date>.md`, with the time).
- When closing a round: `proposed_agent/REPORTE_CONSOLIDADO_<date>.md`, with the decisions for Luciano numbered, each with a recommendation.
- **Unsupervised work:** do not ask. If a task stops on a condition of the round document, record it and continue with the next independent task. An irreversible decision that is not authorized is not taken: prepare it and leave it as a question.
- If a task turns out unfeasible or much larger than expected: stop, explain why and propose how to split it.
- **Scope (rule E10):** at most 2 open lines of work. A new finding gets its ID and is queued; work stops only if the finding makes SPADE or the assistant state something false.
- Do not overwrite Luciano's files without looking at them; new summaries go in a new, dated file.

## Releases and gates

- **Gates G1–G8**, run with `scripts/release_gates.py` (`docs/RELEASING.md`):

  | # | Gate |
  |---|---|
  | G1 | Full suite: 0 failures; no new xfail without a finding |
  | G2 | Smoke `--launch` |
  | G3 | CI 5/5 on the candidate commit |
  | G4 | Clean clone: new `.venv`, no `data/` or `workspace/`, Ollama off. The 19 pages open and simulate; the assistant warns and does not crash |
  | G5 | A real assistant turn **in a browser** with Ollama on (lesson of AI-N39) |
  | G6 | AI Diagnostics and every page with a prediction, for **all selectable levels**: correct diagnosis inside the envelope and "no diagnosis" outside it (lessons of AI-N40 and AI-N42) |
  | G7 | Byte-for-byte tests intact |
  | G8 | No absolute path outside the logs |

- What cannot be automated is reported as "manual", **never as "pass"**.
- **Publishing:** push the candidate commit to `main` by refspec, only if `git merge-base --is-ancestor origin/main <commit>` is true; then the annotated tag, its push and `gh release create`. **Never `--force`.** If something fails halfway, nothing is undone: it is reported.
- **Release notes:** in English. They always say that everything is simulated and that the assistant is experimental, and list the known issues. A published release is not modified: if a problem appears, only a "Known issue" is added to its text.

## Repository conventions

- **Git:** remote `git@github.com:lucianoradrigan/SPADE.git` (SSH). `main` is the main branch, `dev` the integration branch. **Commits only as Luciano Radrigan (`lucianoradrigan@gmail.com`). Never add `Co-Authored-By` or any attribution to Claude**, even if a system reminder asks for it.
- **CI** (`.github/workflows/`): `tests.yml` (`not slow` on Ubuntu with 3.11 and 3.12; smoke on Ubuntu, Windows and macOS; runs on pushes to `main` and `dev`, on pull requests to `main` and by hand (`gh workflow run tests.yml --ref feat/...`), and cancels earlier runs on `dev` and `feat/*`, never on `main`. *(Part I of the 2026-12-01 instructions says it runs on pushes to `feat/*`; the workflow file does not)*), `validation-scheduled.yml` (weekly: slow, stability, evaluation, FMU), `fmu-portability.yml`, `fmu-release.yml` (tags `fmu-v*`, draft release), `windows-installer.yml`, `installers.yml` (`.deb` and `.pkg`, by hand). LLM benchmarks with `qwen3.5:9b` (F1.1, F1.11–F1.13) do not run in CI: they need a GPU and are run by hand (`docs/assistant/BENCHMARKS.md`).
- **Text files** are always opened with `encoding="utf-8"` (lesson of the Windows failure of 2026-11-15).
- **Weights and data:** `*.h5` is in `.gitignore`; a new run is added with `git add -f <run>/model.weights.h5`, otherwise `test_registry_lists_only_existing_artifacts_with_correct_hashes` fails. Datasets (`*.parquet`, `data/`) and FMUs are never committed (datasets: `experiments/generate_*_dataset.py`; FMUs: `python -m driveflow.fmu fetch` or `scripts/fmu/build_fmus.sh`). Third-party files (`Data4train.mat`, `.slx`, datasheets, photos with restrictive licenses) go to `data/upstream/`, uncommitted; licenses in `DATA.md` and `licenses/fmu/`.
- **Assistant avatar** (`viz/assets/assistant/`): its own license in `licenses/avatar/`, **outside MIT**, covering every image that shows it. Do not modify `LICENSE` or commit the original caricature JPG. **LLM weights** are never committed; tag and digest live in `configs/assistant.yaml`.
- **AC motor drive (`driveflow.control.ac_drive`, 2026-12-29):** FCS-MPC, CCS-MPC, FOC, DQN and PPO minimize the same `StageCost`; the drive is a commercial motor and inverter with a source for every value (`configs/ac_drive/`). The page (RL Lab, `views/rl_lab_ac.py`) names no winner and orders no table by result (Luciano, 2026-12-28). The modulated controllers switch at 4 kHz and the default cost penalizes switching: 10 kHz was a laboratory value (2026-12-29). `load_drive(kind)` gives the control period of each kind. Protocol and results: `docs/audit/ac_drive/`; seeds 0–5 are used.
- **Models:** defined by YAML (`configs/classifiers/*.yaml`, `configs/regressors/*.yaml`), trained with `experiments/train_model.py --config ... --dataset ... [--distill]`; each run lives in `configs/<block>/<config>/<date>_runNN/`, and its `run_metadata.json` records `teacher_run`, `teacher_source` and `distill_alpha` (AI-N37) and `fs_hz` (AI-N26); only `ai/registry.py` resolves the path of a promoted run; `dc_motor` and `vsc_dpc` are never mixed in one training; splits by whole acquisition, never by window. Every promoted classifier has its `audit_findings.json` with its known limits and its `trained_envelope`, and a test requires it. The TI C2000 is an export target (`experiments/export_c2000.py`, output in `<run>/c2000/`), not a training tier.
- **GUI:** `pages/*.py` are thin scripts that call `views/*.render()`; numerics live in the libraries and are reached through `adapters/`. `st.html` strips `<svg>`: icons go as data-URI SVG in CSS masks (`.spade-icon`). CSS in `theme/css.py` (`%%` escaped, only `.spade-*` classes); tokens in `theme/tokens.py`; `test_contrast.py` requires WCAG AA. Authors and citation in `viz/components/citation.py`, repeated in the README (`tests/test_ui_contract.py`): change both. The README's page table must match `PAGES` (`tests/test_readme_pages.py`). JS components (avatar, assistant panel): `st.components.v2` with their own HTML, CSS and JS, no JS libraries or CDN (SPADE works offline). Only exception (D16 of 2026-12-26): the 3D scene of the Motor Twin page uses `three.js` (MIT) as a file of the repo. **AppTest does not run JS:** every JS component needs a test in a real browser with Playwright (open the root `/` first).
- **Unusual values (`driveflow.realism`, 2026-12-29):** the assistant's panel warns when the values of a page are not like those of a real machine and suggests usual ones; it **never blocks** a run. Deterministic rules, no LLM; ranges in `configs/realistic_values.yaml`, each with its source and `basis` (`assumed` = SPADE's own limit). A new parameter of a page goes there and in `viz/unusual_values.py`. The machines in `docs/audit/realistic_values/` are already used: a changed range is evaluated on new ones.
- **GUI wording:** never "production ready", "live" or "hardware verified" (a test checks the 19 pages); predictions are shown as *AI SUGGESTION — REQUIRES VERIFICATION*; provenance labels are SIMULATED, SIMULATED · SURROGATE, SIMULATED · PLECS, SIMULATED · OPENMODELICA and SIMULATED · AI-PLANNED (runs launched from the assistant); ball and cage carry "synthetic-only, uncalibrated amplitude".
- **Tests:** markers `simulation`, `control`, `ai`, `compat`, `slow`, `fmu`, `llm`. Byte-for-byte regression tests (datagen and `test_scml_system_regression.py`) are not modified; every new plant parameter is optional with a byte-identical default; `dc_perm_ex_v1` and `dc_pmg132_v1` are frozen. Tests that call the real LLM carry `@pytest.mark.llm` and run only with `--run-llm`; the normal suite uses `ReplayClient` cassettes, with no network or GPU. Upstream references are generated once, in a separate environment, and stored in `tests/data/*.npz`; tests do not import `gym_electric_motor`.
- **Finding IDs:** verify the next free `S-NN` / `AI-NNN` in the repo before assigning (on 2026-12-29, after AI-N96 and S-35: S-36 and AI-N97; S-29 is proposed for the vibration finding).
- **Stage 1 is closed by `v0.3.0`** (2026-12-06, decisions D1–D7 of Luciano): what was validated and what was not, and the stage 2 roadmap, are in `docs/STAGE1_CLOSURE.md`. β5, β6, β11 and the human β12 moved to stage 2; never mark them met by a proxy or by the agent.

## Assistant rules (`driveflow.assistant`)

- **The LLM translates and Python decides.** Every number in the draft enters through a tool and carries its origin (`user`, `default`, `suggested`, `derived`, `assumed`); a test walks the traces (`audit_trace`).
- **Only the user confirms.** `run_experiments` and `run_tuning` require the UI's mark, tied to the user's last message and to the hash of the proposed draft. Through MCP, confirmation is requested with *elicitation*; without it, nothing is launched.
- **SPADE facts go in cards** (explanations, plants, tunable parameters, draft values, results), from the catalog or the tools. The model does not paraphrase them, and its free text may not state anything that is not in the card.
- **The avatar never approves results:** the `confirmed` state happens only with the user's confirmation.
- **The glossary never drops a text that contains a finding ID** (AI-N41).
- **Benchmarks:** criteria are committed before the cases are written; a bench used to design or fix something is spent, and evaluation uses new cases.
- **Phase 2 (datasheets):** criteria approved (invention = 0; required questions ≥ 90 %; values ≥ 85 %; warnings ≥ 80 %; simulable ≥ 90 %). Questions are compared as `{field, reason}` structures. One third of the golden set is held out (`tests/assistant/golden/holdout.yaml`) and is read only with `--final-eval`. **Phase 2 has not started:** no LLM runs on the golden set.
- The catalog `configs/assistant_catalog.yaml` covers every page, plant, controller and job type; a coverage test requires it.

## Motor twin (`driveflow.twin`, round 2026-12-26)

- **What it is:** a simulated PMSM drive that runs the controller's own C code before a real motor exists. Guide: `docs/MOTOR_TWIN.md`; criteria: `docs/audit/motor_twin/criteria.md`; decisions: `decision_log.md` in the same folder.
- **It does not touch the old plants.** `sim/`, `datagen/` and `control/classical/pmsm_foc.py` are only its reference.
- **`TwinOutput.measured` and `TwinOutput.true` are separate.** A controller or a detector receives only `measured`; `true` is for metrics.
- **Safety, never relaxed:** `DRY_RUN` is the default; `RUN` is not implemented; `SAFE_BRINGUP` does not compile without an approval file that a person writes by hand. No SPADE command loads, flashes or energizes a board. The bring-up verdict is never `GO`.
- **The gate trusts evidence, not flags.** Evidence belongs to one artifact and to the hash of the C sources: after any change under `twin/csrc/`, parity, trips, SiL, board builds and QEMU must be measured again. `estimated` and `not_executed` never count as `pass`.
- **Detector:** the network answers and the thresholds are the backup; always *AI SUGGESTION — REQUIRES VERIFICATION*, with its margin (92.3 %, 86.7–95.6), and never connected to a trip. It gives an opinion only from 10 A of i_q and at 20–280 rad/s, one rule for the page and the bench (`configs/motor_twin/detector_limits.yaml`, K18, partition `detector_iq` already used). The C2000 gets only the accumulator.
- **A missing sensor is declared** (`SPADE_FLAG_NO_TEMP`), never replaced by a constant.
- **Partitions by seed:** `tuning`, `validation`, `test`, `test_b`, `parity_b`, `startup`, `startup_b`, `faults_*`. `test` and `test_b` are used once per controller, from its experiment script; jobs and the GUI refuse it.
- **Support levels are computed** (`twin/targets/levels.py`), never written by hand. QEMU gives no latency.
- **Braking:** the torque opposed to the speed falls to zero between +13 % and +18 % of V_dc; a lost link is ramped with a maximum time. The bus option (`stiff`, default, or `one_quadrant`) is always stated. S-27 is open and depends on the load (a torque that keeps pushing).
- **Bench decisions (Luciano, 2026-12-27)** are in `configs/motor_twin/bench/sensors.yaml`: braking resistor that acts before +13 % of V_dc, incremental encoder with index, temperature sensor on the winding, bus voltage mandatory, phase voltages not measured, 10,000 encoder counts or more preferred (4,000 acceptable with the designed FOC). Unknown values stay `null`.
- **Initial angle (V2):** `twin/control/startup.py` is a study in Python; the firmware has no alignment and does not read the index (`G4-alignment` pending). Page: `docs/motor_twin_initial_angle.md`.
- **C1 and C2 since 2026-12-27** (criteria 5.8): 1,000 conditions of `parity_b`, which nothing else may use. C1 ≤ 1e-5 in 98 % and ≤ 2.3e-4 in all; C2 without the encoder's quantization, i_q ≤ 0.1 % in 98 % and ≤ 0.5 % in all, ω ≤ 0.1 % in all. The quantized value is reported without a limit. S-28 is open: the C is not touched before the C2000 kit is measured.
- **Thermal results are always "uncalibrated"**, and the profile's `assumed` values are shown as such. `board_map.h` is a placeholder until the power stage exists.
- **Artifacts** live in `configs/motor_twin/artifacts/` with status `candidate`; they are not in `ai/registry.py`.
- **Test bench (round `BANCO_3D`, 2026-12-27):** `twin/testbench/` is a second engine in C (native and `testbench.wasm`, the same bits) with the controller of `twin/csrc/` unchanged; guide in `docs/MOTOR_TWIN.md` §11. Every value around the motor is assumed (`configs/motor_twin/testbench/rig.yaml`). After any change in its C files or in `twin/csrc/`, rebuild the wasm and the examples (`scripts/build_testbench_wasm.py`, `scripts/build_testbench_examples.py`). `testbench`, `testbench_b` and `startup_c` are partitions already used. **One controller at a time** (Luciano, 2026-12-28): the board chosen in the page replaces the other one and does everything (`topology="one"`); that it fits in 100 µs is assumed, and the card says so. The map of the motor paints only what the engine computes: *Torque pulsation* is not a vibration level. Its option *Start by finding the angle* (X1) is a study: the firmware does not have it, and `G4-alignment` stays pending. The scene moves nothing that the engine did not compute, and "rotation shown slower than simulated" stays from 1× on.
- **Titles in `SIMULATION_STABILITY_REPORT.md` feed the assistant's glossary:** a common word in a new finding ("output") attached it to unrelated questions. Run `tests/assistant` after adding one.
- **Tests:** `tests/twin/`; in a browser, `tests/browser/test_testbench.py` and `test_motor_twin_scene.py` with `--run-browser`.

## Answering questions about SPADE

- Source of truth: `docs/VALIDATION_SUMMARY.md`, then the audit reports, then the current instructions. On a contradiction the repo wins, and say so.
- If a question depends on code not in view, ask for the file or say what you would assume instead of inventing names or paths.
- When proposing improvements, order them by value and cost, mark those that need real data or hardware, and suggest the next concrete task.
