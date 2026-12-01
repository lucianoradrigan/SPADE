# SPADE v0.2.3 — release notes

**All results are simulated.** SPADE ingests no measured drive data. No `.tflite` file has run on a Raspberry Pi 5 or an ESP32. The only board measurements are on a TI C2000 (LAUNCHXL-F28379D), replaying simulated windows from flash; PLECS itself has never been run here. **The assistant is experimental / internal demo** (AI-N30): it does not meet its benchmarks and can state false things in free text (see AI-N44 below).

Follows v0.2.2 (`987e83b`). Evidence: `docs/VALIDATION_SUMMARY.md` §14.9–§14.10 and the files under `docs/audit/`.

## Changed

- **New promoted dc_motor classifiers (PC and RPi5), trained down to 40 rad/s (B4).** `pc_server_5class_w2048/2026-11-10_run01` and `rpi5_resnet1d_se_5class_w2048/2026-11-10_run01` replace the 2026-11-04 runs. They were trained on the v2 plant (`dcm_exact` converter) over **40–220 rad/s**, which is their declared **trained envelope**: outside it the interface shows no diagnosis (the AI-N40 rule). This corrects **AI-N29** for the PC and RPi5 tiers (the previous PC classifier was confidently wrong at 50 rad/s) and **AI-N34, AI-N35**. On the AI Diagnostics default sample, at 40, 60, 80, 150 and 220 rad/s, the healthy motor reads `normal` and each fault is detected; at 300 and 350 rad/s there is no diagnosis (`docs/audit/b4/b4_promotion.md`). Known limits, also in each run's `audit_findings.json`:
  - `cage` is weak near 45 rad/s (PC 0.85, RPi5 0.75 confidence on the default sample at 40 rad/s);
  - the RPi5 E1 confidence interval does not establish non-inferiority against the previous model;
  - `ball` and `cage` are synthetic-only (uncalibrated amplitude);
  - the abstention rule was changed after B4 and confirmed on new data (E4c);
  - everything is simulated.
  The **ESP32** model is unchanged (AI-N29 stays open there, with AI-N28 and AI-N36).
- **DC Motor page: default speed 150 rad/s** (was 300 rad/s, above every classifier's envelope, so its AI card opened on "no diagnosis"). Page only: `Scenario`, the data generators and the data scripts are unchanged. Every page with a prediction now shows one with its default values (`docs/audit/release/a1_dcmotor_default.md`).
- **Documentation:** `VALIDATION_SUMMARY.md` §2 states the PMSM's current default solver (Euler with 10 substeps since 2026-10-20, S-13), not the 3-substep one of 2026-10-19 (found by the claims audit, B2).

## New (verification tools; no model, default or threshold changed by them)

- **B1 — release gates as a script:** `scripts/release_gates.py` runs G1–G8 and writes their evidence; a gate it cannot run is reported "manual", never "pass" (`docs/RELEASING.md`).
- **B2 — claims audit:** 24 numeric claims of the README and `VALIDATION_SUMMARY.md` checked against their evidence: 13 reproduced, 9 backed by evidence only, 1 stale (now corrected, above), 1 false (AI-N43, corrected in v0.2.2).
- **B3 — physics invariants:** energy balance, DC-motor steady state against the analytic solution, sign and limit checks, PMSM dq torque. Every v2 plant passes; the frozen v1 plants violate energy balance and "no energy created by the converter" (S-21, strict xfails).
- **B4 — out-of-envelope map** (exploratory; its data are burned and never used to choose models): inside each declared envelope confident-and-wrong ≈ 0; outside, up to 0.63. The envelopes are correct and somewhat conservative.
- **B5 — assistant regression check against F1.13:** found AI-N44 (below).
- **B6 — synthetic datasheet generator** for phase 2 of the assistant (no LLM run on it).
- AI-N42 (classifier selector) and AI-N43 (ESP32 notice) were corrected in v0.2.2; G6 now checks that the evaluated model is the selected one.

## Known issues

| ID | Severity | Status | What it means for you |
|---|---|---|---|
| **AI-N44** | Medium | **Open** (being investigated) | The assistant regressed against its last benchmark (F1.13) on two criteria: rejecting an impossible request with an alternative, and asking for a missing value. Example: asked for a stepper motor, it may answer that the available motors are "mainly DC" (SPADE also has a PMSM) |
| **AI-N47** | Medium | Open in this release; fix prepared on `dev` | On **Windows**, text files are read with the system encoding: the assistant's documentation cards, glossary, notices and run metadata can show garbled characters ('â†’' for '→'). Same workaround as AI-N45 (`PYTHONUTF8=1` in the environment) |
| **AI-N45** | Medium | Open in this release; fix prepared on `dev` | On **Windows**, the MCP server (`python -m driveflow.assistant.mcp_server`) stops at the first answer with a character outside cp1252. Workaround (Python's UTF-8 mode; not tried on a Windows machine): add `"PYTHONUTF8": "1"` to the server's `env` in the MCP client configuration |
| **S-21** | Major | Corrected in v2 · **open in v1** | The v1 (GEM-faithful) plants keep the converter artifact when braking with a light load |
| **AI-N26** | Medium | Mitigated in software · board re-measurement pending | At 10 kHz the 512-sample ESP32 classifier does not keep up on the C2000 |
| **AI-N28, AI-N36** | High | **Open** (notice in the GUI) | The ESP32 int8 classifier is fragile, mostly at low speed |
| **AI-N29 (ESP32)** | High | **Open** for the ESP32 tier | Corrected for PC and RPi5 in this release |
| **AI-N30** | High | **Open** | The assistant does not meet its benchmarks |

Full lists: `docs/SIMULATION_STABILITY_REPORT.md` and `docs/AI_TECHNICAL_AUDIT.md`.

## Compatibility

- **Python** 3.11 or 3.12.
- **No new dependencies.**

## Verification (gates G1–G8, `docs/audit/release/v0.2.3_gates.md`)

Run on `dev` at `a9e3670`, 2026-12-01, Linux, Python 3.12. The release commit adds only the version number, these notes, the gate evidence and the registration of AI-N47 as a known issue; its CI is in `v0.2.3_published.md`. A first run on `1d33493` failed G6 because of a defect of the gate script itself (AI-N46, corrected before this run; evidence kept).

| Gate | Result |
|---|---|
| G1 full suite | 2172 passed, 1 skipped, 11 xfailed, 0 failed (each xfail cites an open finding) |
| G2 smoke `--launch` | 7/7 |
| G3 CI | 5/5 (run 46748241911) |
| G4 fresh clone from GitHub (no `data/` or `workspace/`, Ollama unreachable) | smoke ok; 18/18 pages open without exception |
| G5 assistant with the real model | LLM test passes; one real turn in Chrome (reply in 40 s, with other GPU work paused around it) |
| G6 AI Diagnostics, every selectable classifier | 60/60 cases as expected (inside the envelope a prediction, healthy normal; outside the no-diagnosis box, no prediction; the evaluated run is the selected one). In Chrome: default → prediction, 350 rad/s → no diagnosis. DC Motor and Monitoring: a prediction at their 150 rad/s default and the box at 300 rad/s (G1 tests) |
| G7 byte-for-byte tests | unchanged since v0.2.2 and passing |
| G8 absolute paths | none |

The version in the package, the citation and the README is **0.2.3**.
