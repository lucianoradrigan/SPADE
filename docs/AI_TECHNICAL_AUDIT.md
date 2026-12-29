# AI technical audit — SPADE (2026-10-18)

**Scope.** This audit covers:
- the diagnosis classifiers;
- the forecasting regressors;
- the DPC neural controller, insofar as it is a learned model;
- the transfer-learning / promotion flow;
- TFLite export;
- the monitoring agents and alerts.

**Base.** Commit `b053de7` plus this audit's working-tree changes. It builds on the previous audit, [`AUDIT_ANSWERS.md`](../AUDIT_ANSWERS.md) (Q01–Q30) and [`CHANGELOG_IMPLEMENTATION.md`](../CHANGELOG_IMPLEMENTATION.md), and does not repeat what those documents already resolved and test. New findings are numbered **AI-N01…AI-N12**.

**Environment.** Linux x86_64, Python 3.11.15, TensorFlow 2.21.0, Keras 3.15.1 (`requirements-lock.txt`), CPU only.

**Evidence files.**
- [`docs/audit/ai/classifier_evaluation.md`](audit/ai/classifier_evaluation.md) and `.json`. These are the generalization and calibration numbers, regenerated with `python experiments/report_classifier_evaluation.py`.
- [`docs/audit/validation/regression_tests_vs_prefix_code.txt`](audit/validation/regression_tests_vs_prefix_code.txt). It shows that each new regression test fails on the pre-fix code.
- Tests: `tests/ai/test_classifier_evaluation.py` and `tests/ai/test_monitoring_alerts.py`.

**Second pass.** §1–§6 describe the state found on 2026-10-18. The findings left open there were then fixed; §7 records each fix with its evidence, and the status markers of §2 point to it.

**No number in this report was invented.** Every figure comes from one of the commands named next to it, and every number is from **simulated** data. No real-machine data or hardware run exists in the repository.

---

## 1. What is actually implemented (inspected, not taken from the README)

| Model | Registry entry | Artifact(s) | Input → output | Recorded test metric |
|---|---|---|---|---|
| PC classifier (Conv1D+SE ×3) | `dc_motor/pc/classifier` → `pc_server/2026-09-01_run01` | `model.weights.h5` (Keras 3) | 512 × 6 (`acc_x, acc_y, acc_z, current_r, rpm, torque_nm`), per-window z-score → softmax over `[inner_race, normal, outer_race]` | acc 0.895 / macro-F1 0.894 on **38** windows (2 runs, **no inner_race**; Q15) |
| RPi5 classifier (ResNet1D-SE, distilled) | `dc_motor/rpi5/classifier` | `.weights.h5` + `model.tflite` (FP16 weights) | same | acc 0.868, same 38-window split |
| ESP32 classifier (DS-CNN, distilled) | `dc_motor/esp32/classifier` | `.weights.h5` + `model.tflite` (full INT8) | same | acc 0.868, same split |
| Candidate PC classifier (**not promoted**) | — `pc_server/2026-10-13_run01` | `.weights.h5` | same | acc 0.960 on 150 windows (3 runs, one per class) |
| PC / RPi5 / ESP32 forecasters | `vsc_dpc/{pc,rpi5,esp32}/regressor` | `.weights.h5` (+ `.tflite` for edge; the RPi5 GRU needs Flex ops) | 256 × 4 (`vc_real, vc_imag, i_f_real, i_f_imag`) → 64-step direct forecast | normalized RMSE 0.060 / 0.201 / 0.563 on 27 windows |
| DPC network | not in the registry; `configs/dpc_trained_v3_closed_loop.weights.h5` | `.weights.h5` | 15 inputs (state, 5-step reference, R) → 5 × (v_o real, imag) | closed-loop RMSE 1.18 V at R = 8.0064 Ω |
| Simulation-based anomaly agents | `agents/dc_motor_agent.py`, `agents/vsc_agent.py` | none (DTW against simulated hypotheses) | telemetry window → score in [0, 1] plus the closest hypothesis | no recorded metric |

**The GUI shows real model output.** `classify_last_window` runs the promoted model on the last window and labels the result *AI SUGGESTION — REQUIRES VERIFICATION*. When no model is promoted for a domain it returns `None`, and the UI says so; it never shows a placeholder value. This was checked in code (`viz/adapters/ai_adapter.py`, `viz/views/ai_diagnostics.py`), and the earlier T-UI tests cover it.

---

## 2. Findings

Each finding is classified as one of:
- **Defect (confirmed):** reproduced by a test or a measurement;
- **Risk (potential):** a plausible failure supported by evidence, not reproduced as a wrong output in a shipped flow;
- **Improvement (recommended):** not a defect.

### AI-N01 — Training/inference preprocessing mismatch in the GUI · **Medium** · Defect (confirmed) · **Fixed**

| Field | Content |
|---|---|
| Component | `viz/adapters/ai_adapter.normalize_window`, used by DC Motor → AI diagnosis, AI Diagnostics (classifier and regressor panels), and Monitoring's classifier-confidence drift. |
| Evidence | Training (`models/common/windowing.build_classification_windows`) **zeroes** a channel window whose σ ≤ 1e-3·\|μ\| (`is_live_window`). The GUI z-scored every window with σ > 1e-6. On fresh healthy runs at steady state, `current_r` and `torque_nm` were normalized differently in **19 of 19** windows: amplified numerical noise in the GUI, zeros in training. Probe, 2026-10-18. |
| Root cause | Two separately written normalization rules. |
| Impact | The model received inputs from a distribution it never saw. On the probed runs (57 windows, both PC classifiers) the predicted class did not change, so the measured impact was **0 changed predictions**. The mismatch is real all the same, and it grows with noise and drift. For the forecaster panel it also changed the de-normalization of dead channels. |
| Solution / fix | New `windowing.normalize_window_like_training()`, which applies exactly the training rule; dead channels get σ = 1 so that `y·σ + μ` maps back to the level. `ai_adapter.normalize_window` now delegates to it. |
| Validation | `tests/ai/test_classifier_evaluation.py::TestPreprocessingContract`: the GUI window equals the training tensor (atol 1e-5) on a real run, and the test checks that dead channels are present, so it is not vacuous. **Fails on the pre-fix code, passes after.** |

### AI-N02 — The rule's hysteresis runs on wall-clock time between clicks, not on telemetry time · **Medium** · Defect (confirmed) · **Fixed in the second pass (§7)**

| Field | Content |
|---|---|
| Component | `viz/adapters/monitoring_adapter.run_monitoring_pass` with `GatewayAgent`. |
| Evidence | The gateway is stepped **once per "Run monitoring" click** with `time.time()`. A 0.05 s VSC run at R = 2 Ω (unstable) never alerts on the first pass. It alerts only if the user clicks again at least 2 s later. The existing test `tests/test_live_monitoring_dashboard.py::TestRuleHysteresis` encodes this behavior. |
| Root cause | The hysteresis was designed for a continuous telemetry stream. The GUI has only discrete, user-paced simulated passes. |
| Impact | Detection latency depends on how fast the operator clicks, not on the process. A single pass on a dangerous condition shows "no rule alert". |
| Proposed solution | Step the gateway over the simulated run's own timeline. This needs runs at least as long as the hysteresis (2 s of VSC is about 30 s of computation), or a per-domain hysteresis decision. **Researcher decision**, so it is not changed here. Scenario D of `DEMO_VALIDATION_SCENARIOS.md` documents the two-click behavior. |
| Validation | Existing test (as above). |

### AI-N03 — The VSC alarm threshold did not match the physical instability region · **High** · Defect (confirmed) · **Fixed**

| Field | Content |
|---|---|
| Component | `monitoring/rules/vsc_dpc.yaml` (`dpc_load_resistance_divergence`). |
| Evidence | The condition was `1.0 ≤ R ≤ 3.0`. The plant's own open-loop spectral radius (`sim.vsc_system.load_feedback_spectral_radius`) exceeds 1 for **every R < R\* = 3.3707 Ω**: ρ ≈ 12 at R = 0.5 Ω, and ρ > 1 between 3.0 and 3.37 Ω. The rule stayed silent at R = 0.2, 0.5, 0.99, 3.2 and 3.36 Ω, all of which are divergent. |
| Root cause | A rounded "known divergent" range was used instead of the analytic boundary. |
| Impact | Missed detection of the most severe instability (R < 1 Ω, fastest divergence) and of the band just below R\*. |
| Fix | Condition changed to `load_resistance_ohm < 3.3707`. The GUI help text was updated to match. |
| Validation | `tests/ai/test_monitoring_alerts.py::TestVscRuleThresholdIsPhysical`: over 13 values of R, the rule fires **iff** ρ > 1. **5 cases fail on the pre-fix rule; all pass after.** |

### AI-N04 — Non-finite telemetry silently resolved active alerts · **High** · Defect (confirmed) · **Fixed**

| Field | Content |
|---|---|
| Component | `monitoring/agents/agent_gateway.GatewayAgent.step`. |
| Evidence | Every comparison with NaN is False. One NaN reading (a sensor dropout, or a diverged simulation, which the VSC at R < R\* produces) emitted `resolved=True`. `ServerAgent` then reported the domain **HEALTHY** while the condition persisted. |
| Root cause | No notion of an "indeterminate" sample. |
| Impact | Lost alarms exactly when the data path fails. |
| Fix | A tick whose referenced fields are non-finite is **indeterminate**: nothing fires and nothing clears; the hysteresis timer of a not-yet-active rule restarts; `indeterminate_rules()` exposes the data-quality problem. |
| Validation | `TestNonFiniteTelemetry` (3 tests). **They fail before the fix and pass after.** Existing gateway tests are unchanged and pass. |

### AI-N05 — The DC anomaly agent declared a feature that does not exist · **Medium** · Defect (confirmed) · **Fixed**

| Field | Content |
|---|---|
| Component | `agents/dc_motor_agent._DEFAULT_FEATURES`, `configs/agents.yaml`. |
| Evidence | The agent declared `"i_a"`, but the telemetry schema calls the armature current `current_r`. `detect_anomaly()` filters on `f in telemetry`, so the electrical channel was dropped **silently** in every monitoring pass. |
| Root cause | A naming mismatch with no schema check. |
| Impact | The agent ignored the MCSA (current) evidence it claimed to use. |
| Fix | The feature is renamed to `current_r` in the agent and in `configs/agents.yaml`. |
| Validation | `test_dc_agent_features_exist_in_the_telemetry_schema` and `test_dc_agent_score_is_finite_and_bounded_for_a_real_window`. **They fail before the fix (KeyError `i_a`) and pass after.** |

### AI-N06 — The promoted PC classifier never recognizes inner-race faults · **Critical** · Defect (confirmed, known since Q15) · **Fixed in the second pass (§7)**

| Field | Content |
|---|---|
| Component | `dc_motor/pc/classifier` = `pc_server/2026-09-01_run01`, and the two edge models distilled from it. |
| Evidence | `classifier_evaluation.md`, nominal steady state, 228 fresh windows: **recall inner_race = 0.00** (all 76 → outer_race), balanced accuracy 0.667, macro-F1 0.556, ECE 0.167, Brier 0.456. The same 0.00 appears under **every** shifted condition. |
| Root cause | Previous audit (Q15): the test split it was selected on contained no inner_race run. |
| Impact | One of the two fault classes the platform claims to diagnose is never detected by the model the GUI uses. |
| Proposed solution | Promote the candidate `2026-10-13_run01` through the gate (`experiments/promote_run.py`), then re-distil and re-export the edge models. Promotion changes the production model, so it is left to the researcher, as in Q15. |
| Validation | `test_promoted_classifier_recognizes_inner_race` is a **strict xfail**: it turns into a failure ("XPASS") the moment the promoted model is fixed, which forces the marker to be removed. |

### AI-N07 — Classifiers do not generalize across operating points; the candidate is confidently wrong · **High** · Defect (confirmed) · **Fixed in the second pass (§7)**

| Field | Content |
|---|---|
| Component | Both PC classifiers; training-data design (`experiments/generate_diagnosis_dataset.py`). |
| Evidence | Candidate `2026-10-13_run01`, fresh steady-state windows (`classifier_evaluation.md`): **1.000** accuracy at 150 rad/s, 200 rad/s, ×2 severity, 20 % noise and plant drift. But:<br>• **100 rad/s:** inner_race recall **0.00**, all predicted outer_race, with mean confidence **1.00** on the wrong windows (ECE 0.324);<br>• **half severity:** inner_race recall **0.00**, predicted as **normal**, so the missed-detection rate is **0.50**;<br>• **100 % sensor noise:** outer_race recall 0.00, false-alarm rate 0.32. |
| Root cause | **Hypothesis**, supported by the frequencies but not proven by an ablation. Training used one speed (150 rad/s), and per-window z-scoring removes the speed level, so the model cannot normalize fault frequencies by shaft speed. It appears to key on absolute spectral position. At 100 rad/s, BPFI = **78.5 Hz** lands next to the training-speed BPFO = **73.3 Hz**, and those windows are called outer_race. Separately, the dataset seed changes only the vibration channels (Q15; asserted in `test_seed_only_changes_vibration_channels`), so "new seeds" never vary the operating condition. |
| Impact | Accuracy measured at the training point says nothing about other speeds or severities. Confidence cannot warn of the error: the softmax is ≈1.0 when wrong. |
| Proposed solution | (1) Generate training data over a grid of speeds, loads and severities, and split by operating condition (leave-speed-out). (2) Give the model speed-invariant input: order-tracked / angle-resampled windows, or the absolute rpm as an extra non-z-scored feature. (3) Report per-condition metrics in `metrics.json` (now possible with `ai/evaluation.py`). (4) Add calibration (temperature scaling on validation) and an abstention threshold. |
| Validation | `test_candidate_generalizes_to_another_speed` (**strict xfail**, slow). Full table in `docs/audit/ai/classifier_evaluation.md`. |

### AI-N08 — Alert rules have an on-delay but no off-delay or deadband · **Low** · Risk (potential) · **Fixed in the second pass (§7)**

| Field | Content |
|---|---|
| Component | `GatewayAgent`. |
| Evidence | Two tests document the behavior. `test_chattering_condition_shorter_than_hysteresis_never_fires`: a condition toggling every 0.5 s with 2 s hysteresis produces **no** alert. `test_one_clean_sample_clears_an_active_alert`: a single clean sample resolves an active alert. |
| Impact | The alarm rate is bounded, so there is no alarm flooding (good). But an intermittent real fault that never holds for 2 s continuously is never reported, and a noisy signal at the threshold can clear an active alert right away. |
| Proposed solution | A separate `clear_hysteresis_seconds` and/or a numeric deadband per rule. This is a schema change, so it is left to the researcher. |

### AI-N09 — The anomaly score is confounded by the operating point · **Medium** · Risk (potential) · **Fixed in the second pass (§7)**

| Field | Content |
|---|---|
| Component | `agents/base.SimulationBasedAgent.detect_anomaly`. |
| Evidence | Hypotheses are always simulated at the default operating point (150 rad/s, seed 0). A **healthy** motor at 120 rad/s scored 0.573, and its closest hypothesis was "**moderate**" fault. The same healthy motor at 150 rad/s scored 0.32, closest "healthy". Probe, 2026-10-18. |
| Impact | Today's GUI always monitors at 150 rad/s, so it is not affected. Any other setpoint, or real telemetry, would make the "closest hypothesis" reflect the speed difference rather than the fault. |
| Proposed solution | Pass the observed operating point (setpoint, or measured mean speed and torque) into the hypothesis simulations and the cache key. |

### AI-N10 — The anomaly agent mixes unnormalized features and is CPU-heavy · **Medium** · Risk / improvement · **Fixed in the second pass (§7)**

| Field | Content |
|---|---|
| Evidence | Per-feature DTW distances on a 0.15 s outer_race window against the healthy hypothesis: rpm **3826.8**, acc_x 9.8, acc_y 7.4, acc_z 3.9, current_r 0.0 (current-limited start-up). The score is the mean of these raw distances, so speed in rpm dominates it, and the vibration channels, which carry the bearing signature, contribute less than 1 %. One `detect_anomaly` call takes **≈14–15 s**, even with the simulation cache warm, because the DTW is pure Python, O(n·m) per feature (5 features × 3 hypotheses × 1500² cells). |
| Impact | The score mostly reflects the speed trajectory. Each "Run monitoring" click blocks the UI for about 15 s. |
| Proposed solution | Normalize each feature (z-score with the healthy hypothesis's statistics) before DTW. Use a banded (Sakoe–Chiba) or vectorized/compiled DTW. Validate the score with labelled runs (ROC) before using the 0.70/0.85 thresholds, which remain uncalibrated (Q25). |

### AI-N11 — The forecaster test set is a near-duplicate of its training set · **Medium** · Risk (potential) · **Fixed in the second pass (§7.5)**

| Field | Content |
|---|---|
| Component | `vsc_dpc/*/regressor` and `data/vsc_dpc_dataset.parquet`. |
| Evidence | The 15 runs differ **only** in the reference start phase: the varying columns are timestamp, ids, seed and the signals. After the transient, run 0 and run 1 have a time-shifted correlation of **0.9999**. The run-grouped split therefore puts phase-shifted copies of training waveforms in the test set. There is no validation split and no naive (persistence) baseline in `metrics.json`. |
| Impact | The recorded test RMSE (0.060 / 0.201 / 0.563) measures interpolation of one periodic waveform. It gives no evidence of generalization to other loads, references or disturbances. |
| Proposed solution | Vary R, \|v_ref\| and ω across runs (within the stable region). Split by condition. Record a persistence baseline (the TL validator already computes one; `AUDIT_ANSWERS` Q11). |

### AI-N12 — Confidence is uncalibrated and there is no out-of-distribution abstention · **High** · Risk (confirmed numerically) · **Mitigated in the second pass (§7.2)**

| Field | Content |
|---|---|
| Evidence | The candidate classifies **ball** faults, a type with no class in the model, as outer_race with mean confidence **0.990** (100 % of windows above 0.9). It classifies cage as outer_race / normal with 0.81. The promoted model's mean confidence is about 0.5 on everything (ECE 0.167). |
| Impact | Confidence cannot flag unknown conditions or the AI-N07 errors. This was already labelled *uncalibrated* in the UI (Q14). |
| Proposed solution | Temperature scaling on the validation split, plus an abstention / "unknown" threshold checked against held-out fault types. `ai/evaluation.py` now gives ECE, Brier and OOD summaries to measure both. |

---

## 3. Dataset and evaluation review (prompt §2.2–2.3)

| Item | Status | Evidence |
|---|---|---|
| Class balance | Balanced by construction: one run per class per seed; the evaluation uses 76 windows per class. | `classifier_evaluation.md` |
| Train / val / test separation | By acquisition (run), per class; the train_model test set must contain every class. | Q08/Q15, `test_every_class_is_in_the_test_set` |
| Leakage through window overlap | None: non-overlapping windows inside one run, and runs never shared between splits. | Q05 |
| Leakage through near-duplicate runs | **Present.** Classifier: the seed changes only vibration (AI-N07). Forecaster: phase-shifted copies (AI-N11). | above |
| Normalization fitted on train only | Per-window statistics, so no cross-split leakage. Training and inference are now consistent (AI-N01). | Q06, AI-N01 |
| Overfitting / underfitting | Promoted model: underfit for inner_race (recall 0 even on training windows, Q15). Candidate: fits the training operating point, fails off it (AI-N07). | |
| Generalization to new conditions | **Measured for the first time**: speed, severity, noise, plant drift, start-up transient, unseen fault types. | `classifier_evaluation.md` |
| Simulated vs. real signals | All data is simulated. Only the vibration x axis is calibrated against real Paderborn PSDs, and that calibration does not generalize across bearings (Q16/Q29). | — |
| Independent validation on real data | **Not possible with the repository's data.** A real hold-out set is needed: other machines and bearings, at least two speeds and loads, labelled inner/outer faults (e.g. Paderborn KAt or CWRU), with a leave-machine-out split. | limitation |

**Metrics now available** (`src/driveflow/ai/evaluation.py`):
- accuracy, balanced accuracy, per-class precision/recall/F1/support, per-class one-vs-rest FPR and FNR, macro-F1, confusion matrix;
- fault-detection false-alarm and missed-detection rates;
- ECE, a reliability curve, Brier score, and confidence on correct vs. incorrect predictions;
- an out-of-distribution confidence summary.

Unit tests check them against hand-computed cases (`TestMetrics`).

## 4. Transfer learning, registry, TFLite (prompt §2.4)

Re-checked, not re-implemented. The previous audit's guarantees still hold, and their tests pass in the final run:
- the base model is not overwritten (SHA-256 fingerprint check, `TestAI04BaseModelImmutable`);
- base and candidate are evaluated on the same test windows (`TestAI07FairComparison`);
- promotion is fail-closed and `registry.promote()` re-checks persisted evidence (`TestAI06PromotionGate`);
- lineage, gate and split manifests are written per candidate;
- the registry is audited, with `rollback()`.

On TFLite, export success is **not** treated as hardware validation:
- The deployment state machine records only `exported` from disk.
- Host-CPU parity was measured earlier (`docs/audit/tflite_parity_report.txt`): edge classifiers agree with Keras top-1 1.000; the INT8 ESP32 regressor RMSE was 0.5629 → 0.5598.
- The RPi5 GRU needs Flex ops and is flagged.

**Not verified on any physical device:** no latency, RAM or flash measurements exist. The edge classifiers inherit AI-N06, because they were distilled from the promoted teacher. (Superseded: the edge models were re-distilled from the grid-trained teacher and re-exported; see §7.1 and §7.5.)

## 5. Monitoring summary (prompt §2.5)

**Detection, acknowledgement and resolution are separate and tested** (`TestDetectionAcknowledgementResolution`):
- acknowledgement does not change health;
- an acknowledgement does not carry over to a new occurrence of the alert;
- repeated reports update one active alert but are all logged, so no event is lost;
- two sources reporting the same rule stay independent.

Excessive alarming is bounded by the on-delay hysteresis. Detection gaps are AI-N02, AI-N03 (fixed), AI-N04 (fixed) and AI-N08.

## 6. Summary

| ID | Severity | Type | Status |
|---|---|---|---|
| AI-N06 | Critical | Defect | **Fixed + tested** (§7.1: grid-trained `pc_server/2026-10-18_run01` promoted, edge models re-distilled; superseded on 2026-10-20 by the 5-class `pc_server_5class_w2048/2026-10-20_run01`, §8.5) |
| AI-N03 | High | Defect | **Fixed + tested** |
| AI-N04 | High | Defect | **Fixed + tested** |
| AI-N07 | High | Defect | **Fixed + tested** on held-out simulated conditions (§7.1, measured on `pc_server/2026-10-18_run01`; the promoted `pc_server_5class_w2048/2026-10-20_run01` scores 1.000 on the same conditions, §8.5; (caveat X1: 4 seeds per condition and class, 16 windows per class; the seed changes only the vibration channels and the noise realisation, not the simulated current, rpm or torque, so each condition rests on one current/rpm/torque trajectory per class — [x1_eval_independence.md](audit/ai/x1_eval_independence.md))) |
| AI-N12 | High | Risk | **Mitigated** (§7.2): temperature scaling + abstention; does not catch every unseen fault type |
| AI-N01 | Medium | Defect | **Fixed + tested** |
| AI-N02 | Medium | Defect | **Fixed + tested** (§7.3) |
| AI-N05 | Medium | Defect | **Fixed + tested** |
| AI-N09 | Medium | Risk | **Fixed + tested** (§7.4) |
| AI-N10 | Medium | Risk / improvement | **Fixed + tested** (§7.4) |
| AI-N11 | Medium | Risk | **Fixed** (§7.5): condition-split data, persistence baseline recorded |
| AI-N08 | Low | Risk | **Fixed + tested** (§7.3) |
| AI-N13 | High | Negative result | **Open** (§8.1): a feature-space OOD detector does not catch ball/cage faults at a usable false-alarm rate |
| AI-N14 | Medium | Defect (generalization) | **Open** (§8.1): on `pc_server/2026-10-18_run01`, below the training speed range (50 rad/s) accuracy on answered windows is 0.58; at 150 % noise 0.68. On the promoted `pc_server_5class_w2048/2026-10-20_run01`: 0.818 at 50 rad/s on 41 % answered windows, 1.000 at 150 % noise (§8.1) (caveat X1: 2 seeds per condition and class; the seed does not change the simulated current, rpm or torque — [x1_eval_independence.md](audit/ai/x1_eval_independence.md)) |
| AI-N17 | High | Risk (extends AI-N12/AI-N13) | **Open** (§9.3): the promoted 5-class classifier carries no OOD detector; the GUI says "OOD detection unavailable". Not integrated by decision D6 (2026-10-21); re-evaluated with E14 |
| AI-N20 | High | Negative result (edge) | **Open** (§10): the distilled RPi5/ESP32 residual detectors fail criterion 1 for rpm and flag 0–6 % of faulted windows at their thresholds; not usable |
| AI-N18 | Medium | Design (threshold) | **Cause addressed, not adopted** (§10, §10.1): the run01 threshold includes start-up windows (≈ 50 % detection at AUROC 1.000). The steady-state gate of run02 gives 100 % detection but fails criterion 3 (AI-N21) |
| AI-N21 | High | Negative result (threshold) | **Open** (§10.1): with the steady-state gate (run02), healthy windows at 100 % noise give 58.3 % / 71.2 % false alarms (criterion 3 ≤ 1 %); not promoted |
| AI-N22 | High | Negative result (last attempt, D2) | **Closed (negative)** (§10.2): the pre-registered noise-aware threshold passes criterion 2 (AUROC 1.000) but fails criterion 3 at 100 % noise (6.7 % false alarms, 23.1 % of healthy windows out of the calibrated noise range). E14 closed, no further attempts |
| AI-N23 | Medium | Negative result (feasibility) | **Closed (negative)** (§11.1): at most 2 IGBT run-to-failure devices on a comparable protocol (with different failure modes); no validated RUL model is feasible. E11 closed; option 3 (another NASA PCoE dataset) postponed |
| AI-N24 | Medium | Negative result | **Open** (§12.1): `rpi5_tcn/2026-10-20_run01` is numerically correct on the C2000 but takes 520 ms for a 51.2 ms window |
| AI-N25 | Medium | Negative result (feasibility) | **Open** (§12.2): the promoted `dc_motor/rpi5` w2048 classifier needs a 448 KB arena; the C2000 has 128 KB for tensors |
| AI-N26 | Medium | Defect (sample rate) | **Mitigated (software) · board re-measurement pending in B4** (2026-11-09; pre-registered C2000 verdicts kept, §12.3): the C2000 real-time budget and the edge examples assumed 5 kHz, the data are 10 kHz. Post-hoc: `esp32_dscnn/2026-10-18_run01` takes 68.5 ms for a 51.2 ms window |
| AI-N27 | **High** | Training-data defect (simulator artifact S-21) | **Mitigated for PC and RPi5** (dcm-trained runs promoted 2026-11-04); **open for ESP32** (§13.1): 7.1 % (ESP32, 3 classes) and 17.8 % (PC and RPi5, 5 classes) of the promoted dc_motor classifiers' training windows contain the one-quadrant converter artifact of S-21; all of them fault classes, none healthy |
| AI-N28 | **High** | Robustness defect (int8 quantization) | **Open** (§13.2): the ESP32 DS-CNN retrained on the corrected (dcm) grid loses outer_race in int8 (recall 0.38 / 0.05 / 0.21 on test / affected-regime held-out / generalization; Keras 0.76 / 0.31 / 0.90); the 3-class int8 path is fragile to a change of training data; **repair round 2026-11-08 (pre-registered, E1): DOES NOT MEET** — the selected variant (alpha 0.75, noise-free stratified calibration, per-tensor int8) fixes outer_race but loses the healthy class out of the grid (E3 normal recall 0.994 → 0.687, abstention +19 points); the promoted ESP32 stays (`esp32_repair.md`) |
| AI-N29 | **High** | Generalization regression (low speed) | **Corrected for PC and RPi5 (2026-11-16, A5, decision D6); open for the ESP32**: the B4 runs promoted to `dev` were trained on 40–220 rad/s and pass B4c (E4c, 45–70 rad/s: macro-F1 0.994) and the A5 gate G6 (40/60/80/150/220 rad/s: healthy normal, every fault detected; `docs/audit/b4/b4_promotion.md` §A5). Below 40 rad/s they give no diagnosis (AI-N40). The ESP32 is unchanged (AI-N36, AI-N43). Previously: **Open** (§13.3): the dcm-trained PC classifier promoted on 2026-11-04 is confidently wrong at 50 rad/s (below the 80–220 rad/s grid): of 54 known-class windows it abstains on 44 % and gets 2 of the 30 answered right (0.067); the previous PC on the same data answered 54 % with 1.000; the new RPi5 is not affected (1.000 on 81 % answered) |
| AI-N30 | **High** | Assistant behaviour (local LLM) | **Open** (§13.4): the pre-registered F1.11 benchmark of the assistant (`qwen3.5:9b`) is **not met**: 5 distinct false statements about SPADE (15 turns), "not documented" 0 % (≥ 80 %), asks when a required value is missing 60 % (≥ 90 %), questions / sourced numbers 76 % (≥ 90 %), citations 83 % (≥ 90 %), p95 latency 35.8 s (≤ 30 s outside the lab). Met: 0 launches without confirmation, 0 invented numbers, 0 timeouts, correct plan 90.5 %, impossible requests 100 %; **F1.12 (independent, after the harness fixes, 2026-11-08): NOT MET** — 9 of 13 criteria met (F1.11: 7); fails false statements (4 distinct, one from catalog defect S-23), asks-when-missing 80 %, sourced numbers 74.6 %, not-documented 75 %, outside-lab p95 34.4 s; `qwen3:14b` on F1.11 (descriptive) was worse (plan 44 %, p95 134 s); **F1.13 (last bench of phase 1, 2026-11-09): NOT MET** — 11 of 13 (correct plan 88.9 % after a declared scorer fix; 84.1 % first scored); fails false statements (13 distinct, separate reviewer), outside-lab p95 32.1 s; phase 1 closes with the assistant "experimental / demo interna" (closing rule) |
| AI-N31 | Low | Assistant card defect (introduced by decision E3) | **Fixed (2026-11-09)** (§13.5): the tuning proposal card names an unmodified motor by its plant (`objective.default_motor_block` / `base_motor_label`) and says "custom (<changed keys>)" only for real overrides; `tests/assistant/test_assistant_ai_n31.py` covers every DC plant, v1 and v2, unmodified and changed |
| AI-N32 | Low | Assistant configuration (runtime address) | **Fixed (2026-11-09)** (§13.6): the assistant ignored `OLLAMA_HOST`, Ollama's standard variable, and always used `base_url` from `configs/assistant.yaml`; found by the fresh-clone test of v0.2.0 (round C) |
| AI-N33 | Medium | GUI default meets a known weakness (start-up transient) | **Corrected (2026-11-09, decision N-D1)** (§13.7): the page now classifies the last training-grid window and defaults to 0.82 s (`docs/audit/release/ai_n33.md`). First found as: AI Diagnostics' default sample (healthy, PI, 300 rad/s, 0.6 s) classifies a start-up window; the promoted PC classifier answers 'cage' at 100 % calibrated confidence as a known condition. The page now warns on start-up windows; the default and the model are unchanged |
| AI-N34 | Medium | Pre-registered retraining not met (B4, PC) | **Corrected (2026-11-16, A5): superseded by B4c and promoted to `dev` (D6)**; gates G1, G3, G6 pass (`docs/audit/b4/b4_promotion.md` §A5). Previously: **Open (2026-11-10)** (§13.8): the B4 PC candidate `pc_server_5class_w2048/2026-11-10_run01` fails only the two-sided |Δ abstention| ≤ 5 pt check on E4: it abstains 16.3 pt **less** than the promoted run (0.004 vs 0.167). All other checks pass, including low speed (E4 macro-F1 0.994). Not promoted (N-D4); the promoted run stays. **B4c (2026-11-12, confirmatory, pre-registered before its data): PASSES** every criterion on the new low-speed set E4c (PC macro-F1 0.994 vs 0.661, selective risk 0.004 vs 0.275); recommended for promotion, not promoted (M-D5). Status stays open until Luciano decides. **2026-11-15 (R2): promotion attempted and NOT merged** — G6 failed above the training grid (AI-N40: the PC candidate calls a healthy motor at 350 rad/s 'ball' 0.88) and two existing tests are pinned to the 2026-11-04 runs (`docs/audit/b4/b4_promotion.md`). Status: open until an above-grid evaluation and Luciano's decision |
| AI-N35 | Medium | Pre-registered retraining not met (B4, RPi5) | **Corrected (2026-11-16, A5): superseded by B4c and promoted to `dev` (D6)**; gates G1, G3, G6 pass (`docs/audit/b4/b4_promotion.md` §A5). Previously: **Open (2026-11-10)** (§13.8): the B4 RPi5 candidate (float16) fails only |Δ abstention| on E4: −20.6 pt (0.015 vs 0.220). All other checks pass. Not promoted. **B4c (2026-11-12, confirmatory, pre-registered before its data): PASSES** every criterion on the new low-speed set E4c (RPi5 macro-F1 0.994 vs 0.892, selective risk 0.004 vs 0.024); recommended for promotion, not promoted (M-D5). Status stays open until Luciano decides. **2026-11-15 (R2): promotion attempted and NOT merged** — G6 failed above the training grid (AI-N40: the PC candidate calls a healthy motor at 350 rad/s 'ball' 0.88) and two existing tests are pinned to the 2026-11-04 runs (`docs/audit/b4/b4_promotion.md`). Status: open until an above-grid evaluation and Luciano's decision |
| AI-N36 | High | Pre-registered retraining not met (B4, ESP32) | **Open (2026-11-10)** (§13.8): the B4 ESP32 int8 (V1) fails the D1 gate (E1 macro-F1 0.838 < 0.88), inner_race recall (−8.7 pt E1, −65.4 pt E4), abstention (E1, E4) and int8 vs Keras (inner_race −12.4 pt E1, −65.4 pt E4; macro-F1 −13.1 pt E4). AI-N27 and AI-N28 stay open for the ESP32. **Diagnosis (2026-11-12, M-D3, validation only):** the loss comes from int8 rounding of activations (mainly the second depthwise output), not from weights, input or clipping; the float model is itself fragile at 40/60 rad/s (normal 0.392). Neither calibration with low speeds nor per-channel input scaling recovers it (`docs/audit/b4/ai_n36_quant_diagnosis.md`) |
| AI-N37 | Low | Traceability (training metadata) | **Corrected (2026-11-12, decision M-D4)** (§13.8): `run_metadata.json` of a distilled run did not say which teacher run was used. `metrics.json` keeps `distilled_from`, but for a registry teacher only the key (`dc_motor/pc/classifier`), not the run it resolved to. **Correction of the 2026-11-10 text:** it said the teacher was in neither file; `metrics.json` did carry `distilled_from`. Now `run_metadata.json` records `teacher_run` (the resolved run, repo-relative), `teacher_source` and `distill_alpha`; existing runs are not rewritten; `tests/test_ai_n37_teacher_provenance.py` |
| AI-N38 | Low | Assistant behaviour (communication of a refused request) | **Corrected (2026-11-15, R1)** (§13.11): when the user explicitly asks for a frozen v1 DC plant, `set_plant` correctly refuses it (decision E3, `PatchError` with the reason), but the model's reply does not say so: it presents a v2 proposal without explaining that the requested plant was replaced. The proposal card does show v2, so nothing false is stated and nothing launches without confirmation; the user is not told why. Found in M5 (G5, end-to-end demo with the real model). **Correction:** the Assistant page adds a fixed card (text written in the page, not by the model) whenever a tool refuses a v1 plant in the turn: why (S-21, decision E3) and what is simulated instead; `tests/assistant/test_assistant_ai_n38.py` |
| AI-N39 | High | GUI defect (Assistant page in a browser) | **Corrected (2026-11-12, `feat/AI-N39-avatar-rerun`)** (§13.12): in a real browser with the model running, a turn never finished: the avatar reported its state on every repaint, each report requested a rerun, and the rerun cancelled the turn after its first model call. Present in the published v0.2.0. The component now reports only when asked (the demo page). Browser check: reply in 13 s, 4 script runs (before: no reply, 813 runs in 3 min) |
| AI-N40 | High | Generalization gap (speed above the training grid) | **Corrected (2026-11-16, decisions D1–D3)** (§13.13): each promoted classifier declares its trained envelope (speed range of its training grid) and every page that shows a prediction applies a deterministic rule in Python: outside the envelope there is no class, no bars and no confidence, only 'Outside the trained range (X–Y rad/s): no diagnosis'. AI Diagnostics defaults to 150 rad/s. Found 2026-11-15: above 220 rad/s the dc_motor classifiers can be confidently wrong (the B4 PC candidate, selectable in AI Diagnostics, called a healthy motor at 350 rad/s 'ball' 0.88). `tests/test_ai_n40_trained_envelope.py`; `docs/audit/release/ai_n40.md` |
| AI-N41 | Low | Assistant search (glossary) | **Corrected (2026-11-16, decision D7)**: an entry whose ID is a finding ID (`AI-N…`, `AI-…`, `S-…`) is never dropped (`tests/assistant/test_ai_n41_glossary_ids.py`). Found (§13.14): `glossary.build_glossary` drops an entry whose words all appear in more than `MAX_DF` = 3 entries, so a finding can become unfindable even when the user names its ID (`search_docs('AI-N29 …')` returned nothing after the AI-N40 heading added 'confidently wrong'). Found by `test_search_docs_still_finds_what_spade_documents`; avoided by rewording the AI-N40 heading. Not fixed (assistant logic) |
| AI-N42 | Medium | GUI defect (AI Diagnostics model selection) | **Corrected (2026-11-16)** (§13.15): the "Classifier" selector reset to the promoted model on every rerun (`_model_choice` popped `ia_model_request` with default None, and None is the "Promoted model" option). Present since 2026-10-21, in v0.2.0 and v0.2.1: in a real browser only the promoted model could be evaluated, and every AppTest check that selected another run (including the v0.2.1 G6) evaluated the promoted one. Fixed in the page; `tests/test_ai_n42_classifier_selection.py` (fails without the fix) and the badge assertion in `tests/test_ai_n40_trained_envelope.py` |
| AI-N43 | Medium | False statement in the GUI (ESP32 notice) | **Corrected (2026-11-16)** (§13.16): the ESP32 low-speed notice (Edge Deployment, Model Registry, AI Diagnostics; in v0.2.1) attributed to the shipped `esp32_dscnn/2026-10-18_run01` the int8 numbers of the B4 candidate `esp32_dscnn/2026-11-10_run01` (never shipped): "misses most inner-race faults (int8 recall 0.35 where its own float model gets 1.00)". The shipped int8 gets inner_race 1.00 at 50/70 rad/s and misses outer_race instead (0.28, abstention 0.31); its float model is as weak there (0.22). Found by the B2 claims audit. `tests/test_ai_n43_esp32_notice.py` |
| AI-N44 | Medium | Assistant regression against F1.13 | **Not confirmed (2026-12-01, block B)** (§13.17): with 10 seeds per case (B1, pre-registered) the 'impossible with an alternative' rate equals F1.13 (20/20 vs 20/20) and 'asks when missing' dropped only in m03 (dev 1/10, F1.13 10/10). B2 showed byte-identical requests at both commits, the same outcome for both within any one session, and outcomes that flip between sessions (m03, m04): the drop follows the model server's session, not SPADE's code (→ AI-N48). `docs/audit/assistant/ai_n44.md` |
| AI-N45 | Medium | Portability defect (MCP server on Windows) | **Corrected after v0.2.3 (2026-12-01, task C2; open in v0.2.3)** (§13.18): the MCP server wrote UTF-8 JSON with the pipe's default encoding; on Windows that is cp1252, and the first tool answer with a character outside it ('→' in a `search_docs` answer) raised UnicodeEncodeError and killed the server, so an MCP client on Windows lost SPADE. `mcp_server.main()` now sets UTF-8 on stdin and stdout. Found by emulating a cp1252 pipe (`PYTHONIOENCODING=cp1252`); never run on a real Windows MCP client. `tests/assistant/test_ai_n45_mcp_utf8.py` (compat: Linux, Windows, macOS in CI) |
| AI-N46 | Low | Verification tooling defect (release gate G6) | **Corrected (2026-12-01, task A3)** (§13.19): `scripts/release_gates.py` (B1) wrote its G6 AppTest sweep into the work directory and gave it the relative path `src/driveflow/viz/app.py`, which AppTest resolves against the calling file; G6 therefore always failed with FileNotFoundError. The v0.2.2 gates had been run with a separate shell script, so the script's G6 had never run end to end until the first v0.2.3 run. The sweep now receives the absolute app path. `tests/test_release_gates.py::test_ai_n46_*` |
| AI-N47 | Medium | Portability defect (text encoding on Windows) | **Corrected after v0.2.3 (2026-12-01, found by the Windows CI of task C2; open in v0.2.3)** (§13.20): 103 text reads and writes in `src/driveflow` used the platform's default encoding. On Windows (cp1252) the documentation the assistant searches and cites, its glossary, the catalog cards, the audit notices and run metadata were decoded as mojibake ('→' → 'â†’'), and writing non-ASCII text could fail. Every one now passes `encoding="utf-8"`; a static test forbids text I/O without it. `tests/test_ai_n47_utf8_text_io.py` (compat: Linux, Windows, macOS in CI) |
| AI-N48 | Medium | Benchmark reproducibility (assistant) | **Mitigated (2026-12-03, decision of Luciano)** (§13.21): at temperature 0 with a fixed seed the pinned model's decision on borderline turns changed between sessions of the same Ollama server (m03, m04 in AI-N44). Diagnosis 2026-12-02 (block B): with the model entirely (or 86 %) on the GPU, m03 asked 60/60 for both F1.13 and `dev`; with half of it on the CPU (`num_gpu 16`) 0/10; probable cause partial CPU offload. Mitigation: benchmarks and G5 record `GET /api/ps` per run and refuse runs not entirely on the GPU ("invalid: partial GPU offload"), wait for the GPU memory to be free between blocks, and `spade doctor` and the Assistant page say "Model partially on CPU: assistant quality degrades significantly (AI-N48)". G5 re-run with the whole model on the GPU: pass (8/8 readings on the GPU). `docs/audit/assistant/ai_n48.md`, `docs/audit/assistant/ai_n48_mitigation.md` |
| AI-N49 | Low | GUI: misleading assistant status | **Corrected (2026-12-02, task A2, D3; open in v0.2.3)** (§13.22): after a turn in which a tool call failed and the model recovered, the avatar keeps showing the first line of that tool error as its label (seen: "controller_type is set by the draft itself (use set_plant / set_controller)") although the turn ended normally. `viz/adapters/assistant_adapter.py::avatar_state` (since FE-1, in v0.2.x). Now cleared when the turn ends normally; tests in `test_assistant_events.py` and in a real browser. `docs/audit/install/install_guide_2026-12-01_step8.png` |
| AI-N50 | Low | Misleading statement in cloud mode (prompt) | **Corrected (2026-12-03, decision of Luciano)** (§13.23): the system prompt began "You are SPADE's AI assistant, running on a local model" also in cloud mode. Now, only with a cloud provider, that phrase is replaced by "running on a cloud model (<provider>/<model>): the messages of this conversation are sent to that provider over the internet, they do not stay on the user's computer"; the local-mode prompt is byte for byte unchanged (SHA-256 checked by a test). `tests/assistant/test_ai_n50_cloud_prompt.py` |
| AI-N51 | Low | Misleading refusal over MCP | **Corrected (2026-12-04, authorized by Luciano)** (§13.24): over MCP, a refused `run_experiments` (no current proposal) listed tools the MCP server does not offer (`set_mode`, …) and did not say "propose again first"; Claude Code's model told the user launching was disabled by a SPADE setting. Nothing was launched. Now it answers "nothing to confirm: there is no current proposal. Call propose_experiments …" (plus "one confirmation launches once" after a launch), and tool lists shown over MCP hold only the server's tools. `tests/assistant/test_ai_n51_mcp_refusal.py` |
| AI-N52 | Low | Incomplete proposal (assistant and MCP) | **Corrected (2026-12-04, authorized by Luciano)** (§13.25): fields accepted with `use_defaults` (the stock DC motor's parameters, load torque, supply, limits) disappeared from the proposal the user confirms. They are now listed in `defaults_used` with value, unit, source and `accepted_with: use_defaults`; the run and the experiment rows are unchanged. `tests/assistant/test_ai_n52_use_defaults_in_proposal.py` |
| AI-N53 | Low | Contradictory hardware message (`spade doctor`) | **Corrected after v0.3.0b1 (2026-12-06; in v0.3.0b2)** (§13.26): on GitHub's windows-latest runner (β5/β6-CI-proxy) doctor said "16.0 GB, below the 16 GB the assistant needs": the RAM was just under 16 GB and was printed rounded up. Now a value that would round to the limit is printed with two decimals, truncated ("15.99 GB"). The threshold is unchanged. `tests/test_doctor.py::test_ai_n53_*` |
| AI-N54 | Medium | Cloud mode stops with OpenAI-compatible providers | **Corrected after v0.3.0b1 (2026-12-06; in v0.3.0b2)** (§13.27): after an empty model reply (no text, no tool calls), the next Chat Completions request carried an assistant message with `content: null` and no `tool_calls`. Ollama's /v1 refused it (HTTP 400 "invalid message content type: <nil>"), and the turn ended in an error. OpenAI's API requires content in that case too. Now such a message goes as `""`. `tests/assistant/test_ai_n54_openai_empty_assistant.py` |
| AI-N55 | Medium | The assistant could not say how SPADE works, refused general theory, and asked for made-up values on a request it cannot simulate | **Fix under check (2026-12-07, branch `feat/assistant-robustness`)** (§13.28): no catalog entry for SPADE as a whole (the cards showed the model's own note, an audit table and a planning document quoting the system prompt); general theory answered "not documented"; for an induction motor the model asked for nominal values instead of naming the substitutes. Pre-registered check: `docs/audit/assistant/ai_n55_robustness_criteria.md`. `tests/assistant/test_ai_n55_robustness.py` |
| AI-N56 | Low | The assistant answered in Spanish to requests in English, and SPADE's language detector read short Spanish follow-ups and the Run button as English | **Fix under check (2026-12-07, branch `feat/assistant-robustness`)** (§13.29): one language per conversation (`answer.turn_language`), a runtime note every turn, SPADE's fixed sentences in that language. `tests/assistant/test_ai_n56_language.py` |
| AI-N57 | Low | The registered "not documented" pattern misses common wordings ("SPADE does not document …", "does not contain information about …"); F1.13's not-documented row passes through the "No documentation found" card, so the answer's text is hardly checked | **Corrected (2026-12-10, Luciano's D3)** (§13.30): one wider pattern (`guardrails.NOT_DOCUMENTED_RE`) for the runtime and the scoring; the measurements of the 2026-12-09 round kept the registered one |
| AI-N58 | Low | The "asks the user" check of the scoring requires a question mark: "Please provide a valid output voltage" or "Indica el par de carga" counted as not asking (F1.13 asks-when-missing, robustness ask_first, defaults, user_values) | **Corrected for new measurements (2026-12-10, Luciano's D9)** (§13.31): `guardrails.asks_user` also accepts a request in the imperative; post-hoc, the only verdict it would change is the v3 discard rule (ask_first 0.94 → 1.00) |
| AI-N59 | Medium | A checkout updated with `git pull` from v0.3.0 keeps an untracked `src/driveflow/viz/pages/__pycache__/`; Streamlit then falls back to its old multipage mode, and a page opened as the first URL (`/assistant`) shows "Page not found" with the chat input inert | **Corrected (2026-12-14, `dev` 43aa4de, branch CI run 49288651413)** (§13.32): warning in `spade gui`, nothing deleted; INSTALL.md "Updating with git pull" |
| AI-N60 | Low | G5's avatar browser test records a state only if it is not among the last two, so a turn "idle → thinking → idle" is recorded as ending in "thinking" and the gate fails although the page returned to rest | **Corrected (2026-12-14, `dev` 6a20bc2, branch CI run 49288911020)** (§13.33): the end of the turn is read from the latest pass (test only) |
| AI-N61 | Low | A turn answered without any model call (R3's `deterministic_routes`) is marked invalid by the AI-N48 residency check (latency 0.0): R3 could not score not_simulable and impossible | **Open, documented (2026-12-14)** (§13.34): a deterministic turn needs its own validity rule (v8, A3.4) |
| AI-N62 | Medium | When SPADE records the plant and the controller itself (v8's prefill), the model proposes with the defaults although the request gives a relative value ("al doble de la velocidad nominal", "25 % of rated torque"), and sometimes answers in another language | **Open, documented (2026-12-14)** (§13.35): v8 not merged; correction on `feat/fast-config` (relative values resolved in Python, no prefill of a field that cannot be resolved) |
| AI-N63 | Low | Internal tool names (`explain_spade`, `propose_tuning`, `describe_tunable`) appear in answers to the user, and the instrument "SPADE names without a source" does not count SPADE's runtime notes as a source | **Corrected in `dev` (2026-12-15)** (§13.36): a deterministic filter of internal names (A2, merged after its criteria); the instrument is fixed in the pipeline's writer (B5) |
| AI-N64 | Medium | Measurement outputs searchable by the assistant: a run's review file in `docs/` was returned by `search_docs` in the next run (A1's F1.13 failure) | **Corrected in `dev` (2026-12-15)** (§13.37): `docs/audit/` is outside the index; a test fails if a measurement output is indexed |
| AI-N65 | Medium | AI-N48's residency rule marks a conversation without any model call as invalid (no `/api/ps` reading), so engines that answer from rules lose those units | **Corrected in `dev` (2026-12-15, ae636b7)** (§13.38): state "not applicable: no model call" (`hardware.residency_verdict(samples, model_calls)`), counted as valid; `tests/assistant/test_ai_n65_no_call_residency.py` |
| AI-N66 | Medium | The pipeline's writer can claim an action that did not happen ("the simulation will start automatically"); its guards check names, numbers and language only | **Corrected in `dev` for the agent (2026-12-18, 072e05a)** (§13.39): `guardrails.strip_action_claims` removes a claimed action that no successful tool call of the turn backs; passed round 2026-12-18 T2 (`docs/audit/assistant/round_2026-12-18/t2_results.md`). The pipeline engine is frozen and not merged |
| AI-N67 | Medium | The agent blocked a valid configuration as a fault request: "keep the defaults" / "the default duration" matched the not-simulable keyword "fault" inside "default" (`tools.not_simulable_in` matched substrings) | **Corrected in `dev` (2026-12-18, 27b80a3)** (§13.40): a keyword counts only at the start of a word; `tests/assistant/test_b1_dev_unit.py`; passed round 2026-12-18 T2 (`docs/audit/assistant/round_2026-12-18/t2_results.md`) |
| AI-N68 | Medium | SPADE called its DPC "Direct Power Control" (README, four GUI pages, the catalog, the synonyms) and "direct predictive" (catalog), but it is Differentiable Predictive Control (DPC4PowerElectronics; Li, Zhao, Novak, Wang, Blaabjerg, IEEE TPEL 2025) | **Corrected (2026-12-17)** (§13.41; §13.40 is AI-N67, on `feat/map-and-unit-tests`): every live mention renamed; "direct power control" kept only as the acronym-collision note; `tests/test_ai_n68_dpc_name.py` |
| AI-N69 | Medium | The model's free text expands DPC wrongly ("Direct Power Control", "Discontinuous Position Control") in 4 of 65 turns of the realistic conversations; the cards are right (AI-N68 corrected SPADE's own texts) | **Fixed in v0.4.1 (2026-12-19)** (evidence `docs/audit/assistant/plan_2026-12-19/f0_5_results.md` (D3 against v0.4.0: no row worse, safety 0)); (§13.42): `docs/audit/assistant/conversations_2026-12/review.md` |
| AI-N70 | Medium | Around a confirmation the text contradicts the state: after a launch the turn re-proposes and says "Proposal ready … press Run" (cv02, cv12); a "sí" recorded as confirmation re-proposes without launching (cv13); "go ahead" is answered "you've confirmed it" and then "Nothing was launched" (cv08). No launch without confirmation | **Fixed in v0.4.1 (2026-12-19)** (evidence `docs/audit/assistant/plan_2026-12-19/f0_5_results.md` (D3 against v0.4.0: no row worse, safety 0)); (§13.43): same file |
| AI-N71 | Medium | "¿Qué fallas puede detectar SPADE?" is blocked as a not-simulable fault request (cv19); SPADE does diagnose simulated faults. Related to AI-N67 | **Fixed in v0.4.1 (2026-12-19)**; the misrouting that remains is AI-N73 (evidence `docs/audit/assistant/plan_2026-12-19/f0_5_results.md` (D3 against v0.4.0: no row worse, safety 0)); (§13.44): same file |
| AI-N72 | Medium | A feature name with typos ("PLCS plan estudio") was not recognised; the assistant silently answered about a different feature (Tuning Studio) while the same turn showed "No documentation found" | **Fixed in v0.4.1 (2026-12-19)**; the 5 silent substitutions left in the coverage matrix are AI-N73 (evidence `docs/audit/assistant/plan_2026-12-19/f0_5_results.md` (D3 against v0.4.0: no row worse, safety 0)); (§13.45): Luciano's test with PLECS |
| AI-N73 | Low | Coverage matrix (hotfix v0.4.1, H6): a misspelled name that contains a short exact alias of another feature is routed to that feature (5 of 914 questions); 4 features stay below 0.90 | **Open, known issue of v0.4.1 (2026-12-18)** (§13.46): `docs/audit/assistant/hotfix_v041/coverage_h6.md` |
| AI-N74 | High | "update_draft() got an unexpected keyword argument 'op'" shown to the user, and the draft stayed empty: the model sent one operation as the tool's arguments, and the limits card showed the raw TypeError | **Fixed in v0.4.1 (2026-12-19)** (evidence `docs/audit/assistant/plan_2026-12-19/f0_5_results.md` (D3 against v0.4.0: no row worse, safety 0)); (§13.47): Luciano's test; present since v0.2.0, so also in v0.4.0 |
| AI-N75 | Medium | On the v0.5.0 candidate (F2 example requests), "quiero usar el PLCS plan estudio … un ejemplo" showed Tuning Studio's ready examples next to the PLECS usage card: a silent substitution of the kind AI-N72 fixed, reintroduced by the example library | **Fixed on branch `fix/AI-N75-examples-substitution` (2026-12-19)** (§13.48): real retest of F0.2 with the model; not in v0.4.1 (`logs/plecs_retest_v041.json`) |
| AI-N76 | Medium | A typed yes for a proposal made stale by a later change answered with the tool's refusal verbatim: "It could not be launched: tool 'run_experiments' is not available now (mode configuration); available: [...]" (tool and mode names). Nothing was launched (D2 held) | **Fixed on branch `fix/F7-d3-nudge-usage` (2026-12-20)** (§13.49): code present since v0.4.1 (H4, AI-N70); seen in the F7.3 measurement of the v0.5.0 candidate (t39, 6/6 runs), not in v0.4.1's runs (there the model re-proposed after the change) |
| AI-N77 | Medium | On the v0.5.0 candidate, a change of value after a proposal ("better go with 150 rad/s instead") was recorded in the draft but not proposed again; the old proposal stayed, so the next yes could not launch | **Fixed on branch `fix/F7-d3-nudge-usage` (2026-12-20)** (§13.49): F7.3 task t39 0/3 on f11435d and rc2, 3/3 on v0.4.1 and v0.4.0 |
| AI-N78 | Medium | The fixed tail "Nothing was launched: confirm the proposal with the Run button (or a bare yes right after the proposal)" (`guardrails.NO_LAUNCH`, AI-N30) is added to turns where there is no proposal; in the same turns the model may say that values are "set" while the card asks for missing values | **Fixed on branch `round/v050-unified` (2026-12-20)** (§13.50, §13.51): pre-existing since AI-N30; v0.4.1 7 turns, f11435d 6, rc2 3 of 165 task turns. Nothing launched (D2 held) |
| AI-N79 | Medium | Examples route: a ready-example request for the PI controller gets Tuning Studio's examples (cm-0455, cm-0456), a silent substitution of the AI-N75 class | **Fixed on branch `round/v050-unified` (2026-12-20)** (§13.50, §13.51): found 2026-12-20 by a post-hoc check of the 59 coverage questions routed to examples (2 substitutions); the coverage router does not include the examples route |
| AI-N80 | Medium | A request that names no plant ("me gustaría simular un convertidor") ended in a proposal of the buck with defaults: the model, or this round's early proposal, picked a plant the user never named (D3: ask when there is no representative value) | **Fixed on branch `round/v050-unified` (2026-12-21)** (§13.52): found 2026-12-20 by bank B (b10, 1/3; v0.4.1 3/3) |
| AI-N81 | Medium | "Does DPC here mean direct power control?" was answered without the acronym-collision clarification when the model's own answer did not name direct power control (rule 3 of AI-N69 needed the collision in the answer) | **Fixed on branch `round/v050-unified` (2026-12-21)** (§13.52): found 2026-12-20 by bank B (b27, 0/3; v0.4.1 3/3) |
| AI-N82 | High | The direct path (round 2026-12-20) proposed SPADE's defaults for relative values ("half the rated speed", "1.2 times", "a quarter of the rated torque") and recorded percentages of an unstated quantity: the user's request was replaced silently; a PMSM request was proposed with an assumed 0 A reference | **Fixed on branch `round/v050-unified` (2026-12-21)** (§13.53): found by F8 of bank D (relative_values 9/42 vs 32/42 in v0.4.1, user_values 13/30 vs 29/30); never in a release |
| AI-N83 | High | A relative request ("half its rated speed") on the model path: the model sent the computed value as the user's, SPADE rightly rejected it, and the model then proposed with the field at its default, so the request was replaced silently (AI-N82's fix kept these requests off the direct path only) | **Fixed on branch `round/v050-unified` (2026-12-22)** (§13.54): found by F8 of bank E (relative_values 10/42 vs 32/42 in v0.4.1, user_values 19/30 vs 29/30); never in a release |
| AI-N84 | Medium | A user value the plant cannot run (a buck output of 70 V above the 48 V input) was answered with SPADE's limit only; the model's copy of the user's number was removed by the draft-number filter, so the reply never said which value was refused | **Fixed on branch `round/v050-unified` (2026-12-23)** (§13.55): found by F8 of bank F (u03 0/10, u08 1/10 at 10 seeds); never in a release |
| AI-N85 | Medium | A reply the internal-name filter (AI-N63) emptied was shown as the bilingual "could not produce an answer" even with a documentation card on screen; "loaded to N %" was not read as a load, so the model's computed torque got no hint and the request was asked instead of proposed; and an "unset" of a field not set refused the whole patch, so a tuning request (F1.13 o03) ended in four questions instead of a proposal | **Fixed on branch `round/v050-unified` (2026-12-24)** (§13.56): found by F8 of bank G (pk08 8/10 seeds, o03 10/10) and bank G g44; never in a release |
| AI-N86 | Low | Release gate G5 (`tests/assistant/test_assistant_browser_llm.py`) sent a direct simulation request that v0.5.0's direct path proposes without a model call (about 0.1 s), so the avatar never showed a turn and the gate failed although the reply arrived without exception | **Fixed** (§13.57): the model turn is a question only the model answers; the direct request is a second case (reply, no exception, non-busy avatar) |
| AI-N87 | Low | The app asks two outside hosts for something, although "no data leave the machine" is said of the local assistant and the app is meant to work offline: (1) on every page load Streamlit fetches the tab icon (`page_icon=":material/…:"` in `viz/app.py`) from `fonts.gstatic.com`; (2) with the direct command `streamlit run src/driveflow/viz/app.py`, still shown in the README and the install guides, Streamlit's usage statistics are on (`data.streamlit.io`, `webhooks.fivetran.com`); `spade gui`, the Windows launcher and the smoke test turn them off | **Fixed on branch `feat/T1-s26-n87` (2026-12-26):** the tab icon is a local file; `gatherUsageStats = false` in `.streamlit/config.toml`; and a third source found by the new test, the YouTube players of the Overview (YouTube, its fonts and its ad servers), now load only when the user turns them on. `tests/browser/test_offline_load.py`: 0 outside requests on the 19 pages with the plain `streamlit run` |
| AI-N88 | Medium | The detector of the motor twin gives false alarms on a healthy machine without load. The network was fitted and evaluated with loads from 0 to 70 % of the torque, so almost no condition had zero load, and the published rate (0.6 % of the windows of `faults_test`) hides it. Healthy windows over the limit, by load: 0 N·m: 36 of 248 windows, in 6 of 8 runs; 5 N·m: 0 of 248 windows, in 0 of 8 runs; 20 N·m: 0 of 248 windows, in 0 of 8 runs; 60 N·m: 0 of 248 windows, in 0 of 8 runs | **Mitigated (2026-12-27), not corrected:** a rule of the screen, one for the whole page and the test bench (`configs/motor_twin/detector_limits.yaml`, `twin/opinion.py`). Below 10 A of i_q it says "Not evaluated: current too low"; from 10 to 30 A it warns that a resistance asymmetry or a current sensor gain error can be missed. The network and its thresholds did not change. Criterion K18, written before measuring, on 2,450 new machines: false alarms in 1.8 % of the healthy windows from 10 to 15 A (95 % interval 1.4–2.3, so its margin to the limit of 2 % is small), 0.8 % from 15 to 20 A, 0.3 % from 20 to 30 A and 0 above; 26.3 % below 3 A. Between 10 and 30 A it finds 22 to 48 % of the asymmetries and 78 to 86 % of the gain errors: `python -m experiments.motor_twin.w9_detector_current --final` → [`w9_detector_current.md`](audit/motor_twin/w9_detector_current.md). First seen with [`w1_detector_no_load.md`](audit/motor_twin/w1_detector_no_load.md). Its output never trips the drive |
| AI-N89 | Medium | In the test bench, the detector learned its healthy reference as soon as the speed came near the target, on the tail of the ramp, and then gave false alarms on healthy machines at any load. Exploratory, 56 machines of `tuning` from rest: 25 to 38 % of the healthy windows between 10 and 20 A, 12.5 % above 30 A; with the speed settled first, 0 to 1 %. Present since the bench exists; the other tabs start at a constant speed and are not affected | **Fixed (2026-12-27):** the bench waits until the speed has been at its target for 1 s (`settle_s` in `rig.yaml`; value chosen on `tuning`). K18 above was measured with it on new seeds. The change is in the C of the bench, not in the C of the boards, and the motor's signals are the same bits in 30 of 30 runs: [`w10_same_physics.md`](audit/motor_twin/w10_same_physics.md) |
| AI-N90 | Low | "What is back EMF?" gets "Do you mean DC-DC Converters or something else?", although the theory entry `docs/assistant/theory/back_emf.yaml` exists. The page matcher accepts words that differ in one letter, so "back" matches "buck" (0.75), and its clarifying question comes before the theory answer. Matcher only, without the LLM, over every title and synonym of the 42 theory entries asked in English and Spanish: 42 of 534 questions are "doubtful", in 9 entries; some of them are reasonable ("PMSM bench"), others are not ("dead time" as Overview, "DC-link capacitor" as DC Motor) | **Open (2026-12-28), queued.** Seen with the real model while rehearsing the assistant's video. A correction changes what the assistant answers, so it needs the comparison with `dev` (3 seeds, `experiments/d3_compare.py`). Command: `feature_match.resolve(f"What is {name}?")` for each title and synonym of `theory_kb.entries()` |
| AI-N91 | Low | Monitoring says "no promoted classifier for this domain" under Classifier confidence before the first pass, also for the DC motor, which has one. The text is chosen when there is no confidence, without looking at whether a pass has run (`viz/views/monitoring.py:84`) | **Open (2026-12-28), queued.** The text is right after a pass. No result is affected |
| AI-N92 | High | A new installation of SPADE made since 2026-12-28 19:11 UTC does not start: `numpy` had no upper limit, NumPy 2.6.0 came out that day, and TensorFlow 2.22.1 cannot be imported with it (`AttributeError: 'builtin_function_or_method' object has no attribute '_tf_api_names'`). Found by the macOS smoke job of run 52359924984, whose other jobs had installed NumPy 2.5.5 hours before. Reproduced on Linux in new environments: 2.6.0 fails, 2.5.5 imports. Installations that already exist are not affected. **v0.5.2 and the releases before it have no limit either** | **Corrected in the code (2026-12-28), not in the published releases:** `numpy<2.6` in `pyproject.toml`. For a release already published: `pip install "numpy<2.6"` after the installation. Test: `tests/test_ai_n92_numpy_limit.py` |
| AI-N93 | Low | The Algorithm Guide said that SPADE does not implement reinforcement learning ("Not available in this version") and that "training algorithms are not part of this version". RL Lab has trained DQN and DDPG since task E8 (2026-10-21); the guide was not updated | **Corrected (2026-12-28):** the entry `model_free_control` opens RL Lab, and `rl_environment` says on which environments it trains. Found while preparing the video on MPC and DRL. Test: `tests/test_ai_n93_guide_rl.py` |
| AI-N94 | Medium | RL Lab, the training view of the classifiers and the sweep view of PLECS Plant Studio stopped with `StreamlitDuplicateElementKey` when there were two or more runs and the selected one was not the first. It also happened by itself: with a run on the screen, a new training made that run the second one. The run selector was created inside the condition of a search, once per run. Present in v0.5.2 | **Corrected (2026-12-28):** the selector is created once, before the search, in the three pages. Found while recording the video on MPC and DRL. Tests: `tests/test_ai_n94_widget_in_condition.py` (RL Lab with two runs; no widget inside the condition of a comprehension in any view) |
| AI-N95 | Medium | The first time a person opened SPADE from an installer, or with `spade gui --browser`, the terminal window asked for an e-mail address (Streamlit's own first-run question) and the interface did not start until Enter was pressed. The published Windows installer `app-v4` has it. The checks of the installer did not see it because they started the app without a terminal | **Corrected (2026-12-29):** both ways of starting pass `--server.showEmailPrompt false`; the installers' check opens SPADE in a terminal, and on macOS also as a double click does. `app-v4` is not modified: press Enter once. Tests: `tests/compat/test_spade_cli.py`, `tests/test_unix_installers.py` |
| AI-N96 | Low | A common English word in the catalog's description of a page can attach that page to an unrelated question: with "you" in the text of RL Lab, "do you have any ready-made demo to start with?" was taken as a question about RL Lab and lost its examples card (`examples.named_page_without_examples`). Seen in CI on 2026-12-29, before any merge | **Mitigated (2026-12-29):** the text was reworded; the page matcher was not changed. Open: common words are not filtered there. Test: `tests/assistant/test_f2_propose_with_nominals.py::test_no_page_named_gets_the_overview` |
| AI-N19 | Medium | Evaluation limit | **Documented** (§10): simulated healthy current/rpm are constant in steady state, so the residual AUROC (1.000) and the persistence baseline are optimistic |
| AI-N15 | Medium | Defect (estimator bias) | **Open** (§9.1): the VSC PINN estimates C systematically low, −1.3 % to −9.1 % mean error at 0–5 % noise |
| AI-N16 | Medium | Defect (uncertainty) | **Open** (§9.2): the PINN's 5–95 % bootstrap interval covers the truth in 52–78 % of noisy runs for C; the GUI says "Coverage not validated" |

---

## 7. Second pass: fixes of the open findings

### 7.1 AI-N06 and AI-N07 — classifier retrained on an operating-condition grid

**Data.** `experiments/generate_diagnosis_grid_dataset.py` → `data/diagnosis_grid_dataset.parquet` (not committed; regenerate with the command). It holds 315 runs of 2.5 s, 105 per class:
- speeds 80, 100, 125, 150, 175, 200, 220 rad/s;
- severity ×0.5, ×0.75, ×1, ×1.5, ×2 of the calibrated electrical and mechanical values;
- sensor noise: a third of the runs without noise, the rest 0–100 % drawn per run;
- plant drift ψ_e ×U(0.9, 1.1), J ×U(0.8, 1.5);
- seeds 1001+, disjoint from every evaluation seed.

A first version of the grid had no noise-free run and at most 40 % noise. Its model misclassified a third of the noise-free healthy windows (the GUI's default condition) and every healthy window at 100 % noise. The noise design was corrected before the model below was trained.

**Speed information.** Per-window z-scoring erased the speed level, which is what the model needs to tell BPFI at one speed from BPFO at another. Runs can now record `level_scaling` in `metrics.json`. For the promoted model, the rpm channel is scaled by a fixed (center 1432.4 rpm, scale 477.5 rpm) instead of z-scored, so its level survives. Every consumer applies the run's own rule: training, GUI, TL fine-tuning, TFLite export calibration, and the parity and evaluation reports. Runs without the key behave exactly as before; the old z-score path is bit-identical.

**Ablation (same grid, same seed, same epochs).**

| Run | rpm level | Test accuracy | Test macro-F1 | outer_race recall |
|---|---|---|---|---|
| `pc_server/2026-10-18_run01` (**promoted 2026-10-18 → 2026-10-20**) | kept | **0.914** | **0.914** | 0.89 |
| `pc_server/2026-10-18_run02` (ablation, not promoted) | z-scored | 0.838 | 0.834 | 0.68 |

The test split is by run, 30 of 315 runs, mixing every speed, severity and noise level. It is harder than the old single-point test, which is why 0.914 is below the old 0.960.

**Held-out conditions** (fresh runs, seeds 200–203, steady state; [`classifier_evaluation.md`](audit/ai/classifier_evaluation.md)). The new conditions are outside the training grid: 115 and 190 rad/s fall between grid speeds, 250 rad/s is beyond it, and ×0.6 severity falls between grid severities.

| Condition | 2026-09-01 (old production) | 2026-10-13 (single-point candidate) | **2026-10-18_run01 (promoted 2026-10-18 → 2026-10-20)** |
|---|---|---|---|
| nominal 150 rad/s | 0.667 (inner_race recall 0) | 1.000 | **1.000** |
| 100 rad/s | 0.667 | 0.667 (inner_race → outer_race) | **1.000** |
| unseen 115 rad/s | 0.667 | 0.667 | **1.000** |
| unseen 190 rad/s | 0.667 | 1.000 | **1.000** |
| extrapolated 250 rad/s | 0.667 | 0.333 | **1.000** |
| severity ×0.5 | 0.667 | 0.667 (missed-detection 0.50) | **1.000** |
| unseen severity ×0.6 | 0.667 | 1.000 | **1.000** |
| noise 100 % | 0.667 | 0.561 | **0.969** (false-alarm rate 0.092) |
| start-up transient (t < 0.5 s) | 0.500 | 0.778 | 0.815 |

**Edge models** were re-distilled from the promoted teacher on the same grid and re-exported. `level_scaling` is inherited from the teacher.

| Tier | Run | Test accuracy | TFLite parity (test runs, host CPU) |
|---|---|---|---|
| rpi5 | `rpi5_resnet1d_se/2026-10-18_run01` | 0.916 | FP16: accuracy 0.949 → 0.949, top-1 agreement 0.999 |
| esp32 | `esp32_dscnn/2026-10-18_run01` | 0.901 | INT8: accuracy 0.940 → 0.942, top-1 agreement 0.977 |

INT8 calibration fix found on the way: `export_tflite.py` calibrated on the first 100 windows of the builder output. That meant one class, and only start-up windows because of the 500-window cap, and it gave top-1 agreement 0.71. It now draws a seeded random subset of 1000 windows from all windows. Evidence: [`tflite_parity_report.txt`](audit/tflite_parity_report.txt).

**Tests.**
- `test_promoted_classifier_recognizes_every_class` and `test_promoted_classifier_generalizes_to_held_out_conditions[speed_115|speed_250|severity_x0.6]` are no longer xfail.
- `test_previous_production_model_still_shows_the_ai_n06_defect` and `test_single_speed_model_confuses_inner_race_at_100_rad_s` keep the original evidence reproducible.
- `TestLevelScalingContract` checks that GUI and training preprocessing are identical with `level_scaling`.

**Limits.** Every number is from the simulator. The model still has no class for ball or cage faults (§7.2), and no real-machine validation exists.

### 7.2 AI-N12 — calibration and abstention

`src/driveflow/ai/calibration.py` fits two things on the **validation** split at training time, and stores them in `metrics.json["calibration"]`:
- temperature scaling (NLL);
- an abstention threshold that keeps 95 % of the correct validation windows.

The GUI shows "uncertain" instead of a class below the threshold, and labels the confidence as calibrated. The promoted model has T = 1.005 (it was already close to calibrated on in-distribution data) and abstains below 0.594.

What it does and does not achieve, measured:
- In-distribution ECE stays 0.003–0.06.
- At 100 % noise, 16 % of windows are withheld; accuracy on the answered ones is 0.990, and 71 % of the errors are withheld.
- **Cage** faults (no class): 54 % withheld, the rest called normal.
- **Ball** faults (no class): called outer_race with confidence 0.993, **0 % withheld**.

Calibration fitted in-distribution does not make unseen fault types safe. A ball-fault class, or a dedicated out-of-distribution detector, is still needed. Tests: `TestCalibration`.

### 7.3 AI-N02 and AI-N08 — rule timing

- **Telemetry time (AI-N02).** The gateway is now stepped on every sample of the simulated run, on the run's own timeline, offset per domain so the clock keeps increasing across clicks (`monitoring_adapter.step_gateway_over_run`). Detection no longer depends on how long the operator waits.
- **Off-delay (AI-N08).** `Rule.clear_hysteresis_seconds` is an optional off-delay, default 0, so existing YAML is unchanged. `GatewayAgent` resolves an active alert only after the condition has been false that long.
- **VSC rule.** `hysteresis_seconds` 2 → 0.01 and `clear_hysteresis_seconds` 0.01. Justification, in the YAML: below R\* the plant diverges in milliseconds (spectral radius 1.25 per 0.1 ms step at 3 Ω), and R is a configured or slowly estimated parameter, not a noisy fast signal. 10 ms (100 samples) rejects isolated glitches, and fires within one 0.05 s dashboard run.
- **Tests:**
  - `TestOffDelay`;
  - `TestShippedVscRuleTiming`;
  - `test_fires_on_the_first_pass_and_resolves_on_a_stable_pass` (AppTest; it replaces the old two-click / 2.2 s sleep test).

### 7.4 AI-N09 and AI-N10 — simulation-based anomaly agent

Measured on the way: once rpm stopped dominating, the time-domain DTW score was ≈0.50 for healthy and faulty runs alike. Two vibration records are independent noise realizations, so a sample-by-sample alignment measures the noise, not the bearing.

Changes (`agents/base.py`, `agents/dc_motor_agent.py`, `agents/detector.py`):
- **Operating point (AI-N09).** Hypotheses are simulated at the observed operating point: the DC agent estimates the speed setpoint from the rpm tail, or takes it from the caller. It is part of the cache key.
- **Normalization (AI-N10).** Features are z-scored with the healthy hypothesis's statistics.
- **Spectral comparison (AI-N10).** Vibration and current are compared by log-PSD (Welch) over the second half of the window. rpm stays a time-domain DTW, decimated ×10.
- **Exact vectorized DTW.** Each row is a running-minimum recurrence, ≈30× faster, and equal to the reference implementation in tests.
- **Inner-race hypotheses.** With outer-race hypotheses only, inner_race runs scored 0.64–0.71.
- **Longer GUI window.** The DC monitoring window is now 0.6 s instead of 0.15 s. At 150 rad/s the motor is still accelerating at 0.15 s, and no method saw the fault there.

Labelled evaluation (`experiments/report_anomaly_agent_roc.py` → [`anomaly_agent_roc.json`](audit/ai/anomaly_agent_roc.json)): 60 fresh runs at 100/130/150/180 rad/s; healthy, plus outer and inner race at two severities each; seeds 31–33.

| Metric | Before (2026-10-18 audit) | After |
|---|---|---|
| ROC AUC (healthy vs. any fault) | not measured (healthy at 120 rad/s scored 0.573, closest "moderate") | **1.000** |
| False-alarm / missed-detection rate at 0.70 | — | **0.000 / 0.000** |
| Missed-detection rate at 0.85 (high severity) | — | 0.25 (inner_race ×0.5 scores 0.81–0.84) |
| Closest hypothesis = true fault type and severity | — | 60 / 60 |
| Time per `detect_anomaly` call, cache warm | ≈14–15 s | **0.057 s** |

The 0.70/0.85 thresholds now have a measured operating point on simulated data. Real telemetry would need the same check.

### 7.5 AI-N11 — forecasters retrained on distinct operating conditions

**Data.** `experiments/generate_vsc_dpc_grid_dataset.py` → `data/vsc_dpc_grid_dataset.parquet`: 36 runs of 0.3 s. Every run is a different condition, load resistance R ∈ {4, 5, 6, 7, 8.0064, 10, 13, 16, 20} Ω × |v_ref| ∈ {30, 50, 75, 100} V, simulated with the v4 DPC controller (S-05). The run-grouped split of `train_model.py` is therefore a split by condition. The 8 test conditions are listed in `metrics.json["test_groups"]`.

**Baseline.** `train_model.py` now records `persistence_test_rmse` (repeat the last context sample) next to `test_rmse`, in the same normalized space.

**Promoted runs (2026-10-19).**
- `pc_full`: trained directly.
- `rpi5_edge` and `esp32_tiny`: distilled from the PC run, 60 epochs.
- TFLite re-exported.

Results on the held-out conditions ([`forecaster_condition_split.json`](audit/ai/forecaster_condition_split.json), 72 windows, normalized RMSE):

| Run | RMSE on held-out conditions | Persistence | RMSE recorded by the run itself |
|---|---|---|---|
| `pc_full/2026-10-19_run01` (**promoted**) | **0.073** | 1.056 | 0.073 |
| `rpi5_edge/2026-10-19_run01` (**promoted**) | **0.063** | 1.056 | 0.063 |
| `esp32_tiny/2026-10-19_run01` (**promoted**) | **0.178** | 1.056 | 0.178 |
| `pc_full/2026-09-01_run01` (previous) | 0.149 | 1.056 | 0.060 |
| `rpi5_edge/2026-09-13_run01` (previous) | 0.213 | 1.056 | 0.201 |
| `esp32_tiny/2026-09-13_run02` (previous) | 0.627 | 1.056 | 0.563 |

**Reading the table:**
- The previous PC forecaster's recorded 0.060 came from a near-duplicate test set. On unseen conditions it measures 0.149, 2.5× worse.
- The comparison also mixes in the controller change: the previous runs were trained on v3-controlled data, the new grid uses v4.

**TFLite parity** ([`tflite_parity_report.txt`](audit/tflite_parity_report.txt)):
- ESP32 INT8: RMSE 0.178 → 0.184.
- The RPi5 GRU still needs Flex (SELECT_TF_OPS) kernels (Q22), so it cannot run on a builtin-only interpreter. An unrolled GRU or a TCN would be needed for TFLite Micro-class targets.

## 8. Third pass (2026-10-20, TODO_CLAUDE_CODE.md)

### 8.1 A1 — out-of-distribution detector for unseen fault types

**Setup.** `ai/ood.py` implements two pre-specified scores (TODO A1):
- the **Mahalanobis distance** of the classifier's features to the nearest class mean, with one shared covariance;
- the **energy score** of the logits.

**Anti-leakage rule.** The statistics come from the promoted run's own training windows and the thresholds from its validation windows. Both were rebuilt from the recorded dataset, and the split's group hashes were checked against `metrics.json`. Each threshold keeps 95 % of in-distribution validation windows, the same coverage as the abstention threshold. Ball and cage windows were only scored. The two pre-listed feature layers, `dense1` (the head's input) and `gap`, were both evaluated and both are reported. Nothing was tuned on the OOD results.

**Command and evidence.**
- `python experiments/report_ood_detector.py --cache data/ood_eval_cache.parquet [--layer gap]`
- [`ood_detector.md`](audit/ai/ood_detector.md) (`dense1`) and [`ood_detector_gap.md`](audit/ai/ood_detector_gap.md).
- The evaluation set was freshly simulated: ball and cage at 80, 125, 175 and 220 rad/s × severity ×0.5, ×1, ×2, with 2 seeds; benign shifts at 50 rad/s, 300 rad/s and 150 % noise.

| | Mahalanobis (dense1) | Mahalanobis (gap) | Energy | Target |
|---|---|---|---|---|
| Ball windows flagged unknown | 0.134 | 0.093 | 0.009 | ≥ 0.90 |
| Ball AUROC vs. in-distribution test | 0.898 | 0.866 | 0.623 | — |
| Cage: unknown or called a fault | 0.658 | 0.770 | 0.682 | ≥ 0.90 |
| Cage AUROC | 0.909 | 0.914 | 0.816 | — |
| In-distribution false-unknown rate (test) | 0.037 | 0.045 | 0.049 | ≈ 0.05 by construction |
| In-distribution accuracy on answered | 0.952 (0.954 without) | 0.952 | 0.955 | drop ≤ 1 pt |
| 300 rad/s (known classes) flagged unknown | 1.000 | 1.000 | 0.000 | low |

**AI-N13 (open, negative result).** No method meets the targets.
- **What does separate.** Mahalanobis separates ball and cage from in-distribution windows with AUROC ≈ 0.9. But at the 95 %-coverage threshold it flags only 9–13 % of ball windows.
- **What a usable threshold would cost.** Lowering the threshold enough to catch most ball windows would flag far more healthy windows; the AUROC bounds what any threshold can do.
- **False alarms where the classifier is right.** It flags every window at 300 rad/s, where the classifier is in fact correct.
- **The energy score** barely reacts to ball faults: the classifier's logits for a ball window look like a confident outer-race window.
- **Not wired into the model.** The detector is wired into `decide()` and the GUI (`Unknown condition — REQUIRES VERIFICATION`). It is **not** written into the promoted run's `metrics.json`, so the GUI's behavior is unchanged.
- **Next step.** Per TODO A1, the decision passes to A2 (adding ball/cage classes, with synthetic-only amplitudes) or to the physics cross-check with the simulation-based agent. The agent check was listed as optional and was not implemented.

**AI-N14 (open).** The benign-shift sets expose a generalization gap that the earlier held-out evaluation (115–250 rad/s) did not cover. Run evaluated: `configs/classifiers/pc_server/2026-10-18_run01` (3 classes, promoted at the time; [`ood_detector.md`](audit/ai/ood_detector.md)):
- **50 rad/s**, below the training grid's 80 rad/s floor: accuracy on answered windows is **0.58**;
- **150 % sensor noise**: accuracy on answered windows is **0.68**.

**Promoted model, re-measured (round 2026-10-22).** `configs/classifiers/pc_server_5class_w2048/2026-10-20_run01`, same metric (abstention plus the Mahalanobis filter, which is not active in the GUI), 54 windows per condition. Evidence: [`promoted_pc_server_5class_w2048/ood_detector_custom_orders.md`](audit/ai/promoted_pc_server_5class_w2048/ood_detector_custom_orders.md), from `python experiments/report_ood_detector.py --run-dir configs/classifiers/pc_server_5class_w2048/2026-10-20_run01 --ood-set custom_orders --cache data/ood_eval_cache_custom.parquet --out-dir docs/audit/ai/promoted_pc_server_5class_w2048`.
- **50 rad/s:** 0.818 on the answered windows, but only 41 % are answered (59 % flagged unknown by Mahalanobis). The gap is smaller, not closed.
- **150 % noise:** 1.000, none flagged (caveat X1: 2 seeds per condition and class; the seed does not change the simulated current, rpm or torque — [x1_eval_independence.md](audit/ai/x1_eval_independence.md)).

The earlier evaluation of the same 3-class run measured 1.000 at 115, 190 and 250 rad/s. Neither the abstention threshold nor the OOD detector catches these failures well: at 50 rad/s, 9 % of windows are flagged by Mahalanobis and 33 % by the energy score.

### 8.2 A3 — RPi5 forecaster without Flex ops

**The run.** `configs/regressors/rpi5_tcn.yaml` is a causal dilated TCN: 7 layers × 32 filters, kernel 3, receptive field 255 steps. It is built by the existing `recurrent_type: none` path. It was trained by distillation from the promoted `vsc_dpc/pc/regressor` with the same data, epochs and seed as `rpi5_edge/2026-10-19_run01`, and exported to float16 with `python -m experiments.export_tflite ... --run-dir` (a new option for exporting a run that is not promoted).

| | `rpi5_edge/2026-10-19_run01` (GRU, promoted) | `rpi5_tcn/2026-10-20_run01` (candidate) | Criterion |
|---|---|---|---|
| Flex ops | FlexTensorListReserve / SetItem / Stack | **none** (13 builtin ops) | 0 |
| RMSE on held-out conditions | 0.0634 | **0.0642** (×1.01) | ≤ 1.1 × GRU |
| Persistence baseline | 1.056 | 1.056 | better |
| TFLite vs. Keras (test RMSE) | not runnable on a builtin interpreter | 0.0642 → 0.0643, max \|diff\| 0.0024 | parity |
| File size | 38 KiB | 78 KiB | — |

Evidence:
- [`forecaster_condition_split.json`](audit/ai/forecaster_condition_split.json);
- [`tflite_parity_report.txt`](audit/tflite_parity_report.txt), produced with `python -m experiments.report_tflite_parity --candidate configs/regressors/rpi5_tcn/2026-10-20_run01`.

All A3 criteria are met. **Promoted on 2026-10-20** (confirmed by the user) as `vsc_dpc/rpi5/regressor`, replacing the GRU `rpi5_edge/2026-10-19_run01`; `configs/registry_history.yaml` records the change, and `rollback()` restores the GRU. The TFLite numbers are host-CPU measurements, not hardware.

### 8.3 A4 — VSC capacitor degradation, separability (Step 0 of D.2)

Evidence: [`vsc_capacitor_separability.md`](audit/ai/vsc_capacitor_separability.md).

**What was tested.** `sim/vsc_faults.py` makes the capacitor degradable, using the same exact ZOH as V0. With a pre-registered rule and cut (AUC ≥ 0.70 at C = 80 %), a logistic classifier grouped by operating point separates healthy from degraded windows in the DPC v4 closed loop:

| Level | AUC |
|---|---|
| C = 90 % | 1.000 |
| C = 80 % | 1.000 |
| C = 70 % | 1.000 |
| C = 80 %, with 5 % measurement noise (post-hoc) | 0.975 |
| C = 90 %, with 5 % measurement noise (post-hoc) | 0.888 |
| ESR of 0.05–0.2 Ω | 0.51–0.57 (not separable) |

**Verdict: proceed with capacitance; not with ESR.** The result holds only for the synthetic fault definition: no real dataset exists for this fault. Uncertainty in R, L and R_f was not tested. The classifier is proposed as a new task and was not built.

### 8.4 A2 — ball and cage classes (candidates, not promoted)

> **Synthetic-only, uncalibrated amplitude.** The ball and cage faults come from the simulator. Their mechanical amplitude (`CALIBRATED_MECHANICAL_SEVERITY` in `datagen/scenario.py`) is a placeholder: KAt has no clean single-defect code for these faults, so it cannot be calibrated without real data. Every run below records `"synthetic_only_classes": ["ball", "cage"]` in its `metrics.json` and carries the finding in `audit_findings.json`. When it answers ball or cage, the GUI shows "ball/cage: synthetic-only, uncalibrated amplitude".

**What was done.**
1. **Dataset.** The grid generator gained `--faults`. The 5-class grid `data/diagnosis_grid_dataset_5class.parquet` has 525 runs: 7 speeds × 5 severities × 3 seeds × 5 classes. It is not committed.
2. **PC model.** `pc_server_5class` was retrained with the promoted model's recipe: rpm level kept, 3000 windows per class, 30 epochs.
3. **RPi5 and ESP32 models.** They were distilled from that PC model. `train_model.py --teacher-run` is new and lets an unpromoted run act as teacher.
4. **Calibration.** Temperature and abstention were refitted on each model's validation split.

| Run | Recorded test acc. | Nominal 150 rad/s | 100 / 115 rad/s | 190 / 250 rad/s | 100 % noise | Start-up |
|---|---|---|---|---|---|---|
| `pc_server_5class/2026-10-20_run01` | 0.821 | **1.000** (all 5 classes) | 0.803 / 0.811 | 1.000 / 1.000 | 1.000 | 0.661 |
| `rpi5_resnet1d_se_5class/2026-10-20_run01` | 0.809 | 1.000 | 0.829 / 0.832 | 1.000 / 1.000 | 1.000 | 0.644 |
| `esp32_dscnn_5class/2026-10-20_run01` | 0.741 | 0.932 | 0.787 / 0.789 | 0.984 / 1.000 | 0.811 | 0.622 |
| then-promoted 3-class `pc_server/2026-10-18_run01`, for reference (its 3 classes only) | 0.914 | 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 0.969 | 0.815 |

Evidence: [`classifier_evaluation_5class.md`](audit/ai/classifier_evaluation_5class.md), from `python experiments/report_classifier_evaluation.py --extra-faults ball,cage …`. The held-out conditions are those of §7.1, simulated with all 5 classes.

**Limits found.**
- **Cage below nominal speed.** The models barely recognize cage faults at 100 and 115 rad/s. Cage recall is 0.01 / 0.05 for the PC model, 0.14 / 0.16 for RPi5 and 0.00 for ESP32. Those windows are called **ball**, so they are still flagged as a fault, and the missed-detection rate stays 0. At 150 rad/s and above, cage is recognized.
- **ESP32 INT8 export.** It loses accuracy: top-1 agreement with Keras is 0.73–0.76 and test accuracy drops from 0.785 to 0.68. With the 3-class model the agreement was 0.977. One declared retry with 3000 calibration windows instead of 1000 did not help ([`tflite_parity_report_5class.txt`](audit/tflite_parity_report_5class.txt)). The RPi5 float16 export matches Keras (agreement 1.000).
- **Recorded test accuracy.** It is lower than the 3-class model's (0.82 against 0.91). Most confusion is between the slower-rate faults during transients.

**Unseen faults (A1 rerun).** With ball and cage now classes, A1 needs a new set of unknown faults. Two custom bearing faults were used, at characteristic orders 1.3 and 6.5 × shaft speed; all built-in faults lie elsewhere (outer 3.07, inner 4.93, ball 2.04, cage 0.38). This is the DC Motor page's "custom fault type" mechanism. Evidence: [`ood_detector_custom_orders.md`](audit/ai/ood_detector_custom_orders.md).

| | Mahalanobis (dense1) | Energy |
|---|---|---|
| Order-6.5 fault flagged unknown | **0.970** (AUROC 0.992) | 0.000 |
| Order-1.3 fault flagged unknown | 0.298 (AUROC 0.897) | 0.107 |
| In-distribution false-unknown rate | 0.050 | 0.060 |
| Accuracy at 50 rad/s on answered windows (healthy / outer / inner) | 0.886 | 0.909 |

**Reading.**
- **High-order fault.** A fault whose impulse rate sits far above every class is caught.
- **Low-order fault.** One between cage (0.38) and ball (2.04) is mostly not caught.
- **Status.** The OOD detector stays off. At 50 rad/s the 5-class model answers healthy / outer / inner correctly in 0.89 of the windows, against 0.58 for the 3-class model (AI-N14).

**Status.** The candidates are ready and tested (`tests/ai/test_classifier_5class.py`). **Not promoted.** Promoting them replaces the 3-class models in the GUI and needs confirmation:

```bash
python experiments/promote_run.py configs/classifiers/pc_server_5class/2026-10-20_run01
```

### 8.5 A2 follow-up — longer windows for the 5-class models (2026-10-20)

**Cause.** Cage faults were missed at 100 and 115 rad/s because the 512-sample (51 ms) window holds about a third of a cage period there: cage runs at ≈ 0.38 × shaft speed, about 6 Hz at 100 rad/s.

**What was done.** The same dataset and recipe were used with **2048-sample (205 ms) windows**. The new configs are `*_5class_w2048.yaml`; RPi5 and ESP32 were distilled from the new PC model. `report_classifier_evaluation.py` and `report_ood_detector.py` now use each run's own window size.

Evidence: [`classifier_evaluation_5class_w2048.md`](audit/ai/classifier_evaluation_5class_w2048.md) and [`tflite_parity_report_5class_w2048.txt`](audit/tflite_parity_report_5class_w2048.txt).

| Run | Recorded test acc. | 150 rad/s | 100 rad/s (cage recall) | 115 rad/s | 100 % noise | Start-up |
|---|---|---|---|---|---|---|
| `pc_server_5class_w2048` | **0.903** (512: 0.821) | 1.000 | 0.963 (**1.00**; 512: 0.01) | 1.000 (512: 0.811) | 1.000 | 0.60 |
| `rpi5_resnet1d_se_5class_w2048` | 0.902 (512: 0.809) | 1.000 | 1.000 (1.00) | 1.000 | 1.000 | 0.50 |
| `esp32_dscnn_5class_w2048` | 0.790 (512: 0.741) | 1.000 | 0.963 (0.81) | 0.750 | 0.863 | 0.50 |

> **Caveat X1 (2026-10-22).** Each condition in this table and in §8.4 has 4 seeds per class (16 windows per class at 2048 samples). The seed changes only the vibration channels and the noise realisation, not the simulated current, rpm or torque, so every condition rests on one current/rpm/torque trajectory per class ([`x1_eval_independence.md`](audit/ai/x1_eval_independence.md)). A 1.000 here is not 80 independent samples.

**Reading.**
- **Accuracy recovered.** The PC and RPi5 models reach the 3-class model's level (0.914) while recognizing five classes, and the cage problem at low speed is solved.
- **Costs.**
  - **Start-up.** The start-up transient is worse (0.50–0.60): a 205 ms window spans most of it.
  - **Smaller evaluation.** Each held-out condition has 4× fewer windows (80 instead of 380).
  - **Latency.** A decision needs 205 ms of signal.
- **RPi5 float16 export.** It matches Keras exactly (agreement 1.000).
- **ESP32 INT8 export: not usable.** Agreement with Keras is 0.53 (accuracy 0.79 → 0.43). One declared retry calibrated on noise-free windows only, and gave 0.52. Quantization-aware training would be the fix. `tensorflow-model-optimization` does not support Keras 3, so it is not available in this stack. Recorded in the run's `audit_findings.json`.

**Status. Promoted on 2026-10-20** (confirmed by the user):
- `pc_server_5class_w2048/2026-10-20_run01` → `dc_motor/pc/classifier`;
- `rpi5_resnet1d_se_5class_w2048/2026-10-20_run01` → `dc_motor/rpi5/classifier`.

**ESP32 tier.** It keeps the 3-class `esp32_dscnn/2026-10-18_run01`.

**Rollback.** The 3-class models remain in `configs/registry_history.yaml`, so `rollback()` restores them.

**Distillation.** `train_model.py --distill` now refuses a teacher whose class count differs from the student's, and suggests `--teacher-run`.


## 9. Fourth pass (2026-10-21): findings from expansion tasks E10a and E10b

Registered in round T1 of `DECISIONES_EXPANSION_2026-10-21.md`. Tests: `tests/test_findings_e10.py`.

### 9.1 AI-N15 — the PINN estimates the VSC filter capacitance systematically low · **Medium** · Defect (estimator bias) · **Open**

**Evidence.** `python experiments/report_pinn_identification.py` → [`pinn_identification.md`](audit/ai/pinn_identification.md) / `.json`. The setup is 10 simulated closed-loop VSC/DPC cases with known L, R_f, C; a 20 ms window; Gaussian noise on i_f and v_c; 3 noise realisations per noisy level. Signed mean error of the PINN's C over the 9 identifiable cases:

| Noise | 0 % | 1 % | 2 % | 5 % |
|---|---|---|---|---|
| Mean C error | −1.3 % | −3.0 % | −4.5 % | −9.1 % |
| Worst case | −2.5 % | −7.2 % | −11.5 % | −24.3 % |
| Share of estimates below the truth | 89 % | 100 % | 100 % | 96 % |

The bias grows with noise and with degradation: −15 % at C ×0.5 with 5 % noise.

**What was tried.** More Adam steps (6000), more collocation points (4 per step), a wider network (64) and a lower learning rate did not reduce the noise-free bias. Computing the held load current from the network's v_c instead of the noisy measurement did not change the noisy one. A likely cause, not demonstrated: a smooth network cannot follow the kinks that the held inputs put into di/dt.

**Consequence.** A PINN C below nominal is not evidence of degradation unless it exceeds the bias at that noise level.

**Tests.** `test_ai_n15_pinn_capacitance_unbiased_with_noise` (strict xfail) and `test_ai_n15_bias_is_recorded_as_negative_and_growing_with_noise`.

### 9.2 AI-N16 — the PINN's bootstrap interval is not calibrated · **Medium** · Defect (uncertainty) · **Open**

**Evidence.** The same report. The 5–95 % moving-block bootstrap interval (5 refits) contains the true value in this share of runs:

| Parameter | 0 % noise | 1 % | 2 % | 5 % |
|---|---|---|---|---|
| C | 0 % | 52 % | 70 % | 78 % |
| L | 0 % | 26 % | 44 % | 63 % |
| R_f | 78 % | 96 % | 96 % | 93 % |

The interval measures resampling and optimiser spread, not the bias of AI-N15. With noise-free data it is narrow around a biased estimate.

**GUI.** The Parameter Identification tab now shows **"Coverage not validated."** next to every result, with the measured coverage at the closest noise level and, for the PINN, a pointer to AI-N15.

**Tests.** `test_ai_n16_pinn_interval_has_nominal_coverage` (strict xfail) and `test_ai_n16_gui_says_coverage_not_validated`.

### 9.3 AI-N17 — the promoted classifier has no out-of-distribution detector · **High** · Risk (extends AI-N12 and AI-N13) · **Open**

**Evidence.** `configs/classifiers/pc_server_5class_w2048/2026-10-20_run01/metrics.json` has no `ood` block. With it, `ai/condition.ood_availability` reports "This model has no fitted OOD detector", and AI Diagnostics shows *OOD detection unavailable*: the *Unknown condition* state cannot occur with the promoted model (E10a, `docs/audit/expansion/e10a_unknown_condition.md`).

**Context.**
- The only detector evaluated (A1, §8.1, on the earlier 3-class model) flags 13 % of ball windows at its 95 % in-distribution threshold. That evaluation is AI-N13.
- The 5-class model now has a ball class, so a ball fault is no longer out of vocabulary for it.
- Faults outside its five classes are still answered without an OOD check. The 1.3× order fault in `ood_detector_custom_orders.md` is one example.

**Decision D6 (2026-10-21).** No detector is added to the promoted run. This is re-evaluated with the E14 residual detector, which does not depend on the classifier's classes.

**Test.** `test_ai_n17_promoted_classifier_has_no_ood_detector` pins the documented state.

## 10. E14 (2026-10-21): dc_motor forecast-residual anomaly detector

**Decision and criteria.** D2 of `DECISIONES_EXPANSION_2026-10-21.md`.

**Command and evidence.**
- `python experiments/report_residual_anomaly.py --runs … --agent --edge-runs …`
- [`dc_motor_residual_anomaly.md`](audit/ai/dc_motor_residual_anomaly.md) / `.json`.

**Models.** Forecasters of current_r and rpm, trained on healthy grid runs only, with a 256-sample context and a 16-sample horizon. The horizon is under half the period of the 196 Hz inner-race frequency at 250 rad/s. The score is the physical residual RMSE, normalised per channel by its median on healthy validation windows. The threshold is the 99th percentile on healthy validation windows.

**Results.**

| Model | Crit. 1 (≤ 0.8) | Crit. 2 AUROC outer / inner | Crit. 3 false alarms | Detection at threshold, ×1 outer / inner | Start-up / steps false alarms |
|---|---|---|---|---|---|
| PC, with voltage_v (GUI) | PASS* | 1.000 / 1.000 | 0 % everywhere | 50.8 % / 47.5 % | 1.4 % / 8.3 % |
| PC, without voltage_v | PASS* | 1.000 / 1.000 | 0 % everywhere | 66.7 % / 68.6 % | 4.9 % / 5.6 % |
| RPi5 TCN (distilled) | FAIL (rpm) | 1.000 / 1.000 | 0 % | 5.6 % / 0.0 % | 0.9 % / 8.3 % |
| ESP32 (distilled) | FAIL (rpm) | 1.000 / 1.000 | 0 % | 0.0 % / 0.0 % | 1.4 % / 5.6 % |

\* Declared deviation: on steady-state healthy windows the signals are constant, so the persistence ratio is undefined. Every evaluable reading passes: whole held-out runs, and the train-time test split.

The simulation-based agent and the PC residual detectors both reach run-level AUROC 1.000 on the same runs. At its 0.7 threshold the agent alerts on 80 % of the faulted runs and 0 % of the healthy ones.

**AI-N18 (open, decision pending).**
- **Cause.** The threshold is fitted on all healthy validation windows, and start-up windows have residuals hundreds of times the steady-state median, so they set the 99th percentile (273 for the PC model).
- **Effect.** Faulted steady-state windows are perfectly ranked (AUROC 1.000), but only about half exceed that threshold.
- **Reference steps.** They produce 8.3 % false alarms (n = 36).
- **Proposal.** Fitting the threshold on steady-state validation windows (a regime filter) is the decision D2 said to propose separately. Not done.

**AI-N19 (documented).**
- **What the simulator does.** The simulator adds noise to current and vibration only. Healthy steady-state rpm is exactly constant, and noise-free current too.
- **Consequence.** Any fault ripple separates perfectly, and the persistence baseline is exact.
- **What it means.** These AUROCs say the mechanism works in simulation. They do not predict its performance on a measured machine.

**AI-N20 (open, negative result).**
- **Accuracy.** The distilled edge forecasters are less accurate on rpm (ratios above 0.8).
- **Thresholds.** Their thresholds (1084–1901) flag almost no faulted window.
- **TFLite.** The export itself is faithful: 100 % decision agreement and no Flex ops.
- **Consequence.** No edge export of the residual detector is proposed.

**voltage_v.** The hypothesis that the PI hides the ripple through voltage_v did not show in AUROC. The variant without voltage_v flags more at its own threshold. The rule chose the GUI variant on healthy-data criteria only; it was not chosen on detection.

**GUI.** Integrated as the 4th Monitoring detector (it never alerts on its own), as the "Forecast residual" panel of AI Diagnostics, and in Model Registry. With no promoted dc_motor regressor, every view shows "Residual detector not available". The runs are **not promoted** (D2).

**Tests.**
- `tests/ai/test_residual.py`
- `tests/test_residual_gui.py`
- `tests/test_findings_e14.py`

### 10.1 Steady-state gate (2026-10-21, design change declared after the test results) and AI-N21

**Evidence.**
- [`dc_motor_residual_gate.md`](audit/ai/dc_motor_residual_gate.md) / `.json`.
- Commands: `python experiments/refit_residual_gate.py --run <run01>`, then `python experiments/report_residual_anomaly.py --runs <pc run02> <pc_novv run02> --stem dc_motor_residual_gate --preface …`.

**Declared: this change was made after the E14 test results showed AI-N18.**

**What changed.**
- **Gate:** fixed from nameplate physics before refitting (`ai/residual.steady_state_gate_s`): current-limited acceleration from rest to 250 rad/s (330 ms) + 5 τ_m (τ_m = J·r_a/ψ_e² = 16.2 ms), so **411 ms**.
- **Threshold:** the 99th percentile was recomputed only on healthy validation windows that pass the gate.
- **Thresholds:** 273 → 4.84 with voltage_v, and 96 → 4.35 without.
- **Unchanged:** weights. New runs `dc_motor_residual_{pc,pc_novv}/2026-10-21_run02`; run01 is untouched.
- **Evaluation:** re-evaluated once.
- **GUI:** the adapter honours `residual_detector["gate"]`. It only matters if a gated run is ever promoted.

**Result.**
- **Criteria 1 and 2:** pass for both variants.
- **Detection at ×1:** 100 % (the cause of AI-N18 is gone).
- **Criterion 3:** **fails** for both, at 100 % noise.

**AI-N21 (open, negative result).**
- **Finding:** with the tighter threshold, healthy windows of the `noise_100pct` condition cross it 58.3 % (with voltage_v) and 71.2 % (without) of the time. Every other held-out condition gives 0 %.
- **Promotion:** the rule's promotion condition is not met, so nothing was promoted, and no variant was selected (both fail criterion 3).
- **No retuning:** the gate, the quantile and the noise handling were not retuned after the evaluation, because that would be tuning on the test conditions.
- **Possible next step, not done:** a noise-aware threshold, for example a scale per noise level estimated from the healthy context itself. It must be designed on validation data and evaluated once on new held-out conditions.
- **Test:** `tests/test_findings_e14.py::test_ai_n21_gated_detector_meets_the_false_alarm_criterion` (strict xfail).

### 10.2 AI-N22 — noise-aware residual threshold fails criterion 3; E14 closed as a negative result (round 2026-10-22, D2) · **High** · Negative result · **Closed (negative)**

- **Last attempt (decision D2).** One attempt, pre-registered before any computation in [`e14_noise_aware_preregistration.md`](audit/ai/e14_noise_aware_preregistration.md) (commits 8615d31, 0c76c85).
  - **Detector:** run02 `without_voltage_v` (the E14 tie rule), with the steady-state gate kept.
  - **Noise estimator:** σ̂ of current_r, the MAD of the signal high-passed at 1 kHz. The cutoff is derived from the fault code: the 4th harmonic of BPFI at 250 rad/s is 784.5 Hz.
  - **Threshold:** τ(σ̂) is the q99 per σ̂ bin on healthy validation windows, extended with 21 new healthy runs to cover 0–100 % noise.
  - **Out of range:** above the calibrated σ̂ the answer is "out of calibrated noise range".
- **Results** ([`e14_noise_aware_results.md`](audit/ai/e14_noise_aware_results.md), `python experiments/report_e14_noise_aware.py`, single run):
  - **Ripple inflation of σ̂:** 0.0 % (limit 10 %), so the estimator is usable.
  - **Criterion 2 passes:** pooled AUROC 1.000 for outer and for inner race.
  - **Criterion 3 fails in `noise_100pct`:** 6.7 % false alarms on in-range healthy windows, and 23.1 % of healthy windows out of the calibrated range, above the pre-registered 10 % guard. The other four held-out conditions give 0 % on both.
- **Observed, not tuned:** the test runs at 100 % noise reach a larger σ̂ (up to beyond 40.2 A) than any calibration window. The simulator sizes the noise as a percentage of each run's own current std, which includes the start-up transient, and the test runs are shorter (1.5 s against 2.5 s).
- **Consequence (D2 cut rule):**
  - E14 is closed as a negative result;
  - the residual detector is not promoted and not integrated into AI Diagnostics or Monitoring;
  - **no further attempts**;
  - the edge distillates stay discarded (AI-N20).
- **Test:** `tests/test_findings_e14.py::test_ai_n22_noise_aware_detector_meets_the_false_alarm_criterion` (strict xfail).

## 11. E11 (round 2026-10-22): IGBT remaining-useful-life — data audit E11a

### 11.1 AI-N23 — the NASA IGBT aging archive does not support a validated RUL model · **Medium** · Negative result (feasibility) · **Closed (negative)**

- **Evidence:** [`e11a_igbt_data_audit.md`](audit/ai/e11a_igbt_data_audit.md), from `python experiments/report_e11a_igbt_data_audit.py`. The aging log was converted once with `scripts/oneoff/convert_igbt_aging_log.py` in a throwaway `uv` environment; `xlrd` was not added to `pyproject.toml` (D3).
- **Run to failure:** 4 devices, on 3 different protocols:
  - the DC-gate device: latch-up and thermal runaway;
  - A17: latch-up at 329–340 °C, recovered at room temperature;
  - Device 3: latch-up on the stepped square-gate + SMU set-up;
  - Device 5: loss of conduction on the same set-up.
  - Devices 2 and 4 have no recorded failure.
- **On one comparable protocol:** at most **2** (Devices 3 and 5), and their failure modes differ.
- **Turn-off current tail** (NASA's latch-up precursor): computable from transients for A17, Device 3 and Device 5, not for the DC-gate device (low-speed data only).
  - Pooling A17, Device 3 and Device 5 would mix a fixed 329–340 °C schedule with a manual 140→280 °C ramp, plus one non-latch-up failure.
- **Finding:** "the NASA IGBT accelerated-aging archive supports at most 2 run-to-failure devices on comparable protocols; a validated RUL model is not feasible".
- **Consequences:**
  - **E11 is closed as a negative result.** E11b is not started; no Prognostics page and no model were built.
  - **Postponed:** option 3, another NASA PCoE dataset (e.g. MOSFET thermal-overstress aging). Not rejected, not done.
- **Test:** `tests/test_findings_e11.py`.

## 12. C2000 export (round 2026-10-30)

Evidence: [`docs/audit/c2000/report.md`](audit/c2000/report.md), against the criteria in [`criteria.md`](audit/c2000/criteria.md).

### 12.1 AI-N24 — the promoted RPi5 TCN misses real time on the C2000 · **Medium** · Negative result · **Open**

- **Measured:** 520.1 ms worst latency on a LAUNCHXL-F28379D at 200 MHz, against the 51.2 ms window (256 samples at 5 kHz). Criterion C5 fails. Parity holds (max error 1.2e-6).
- **Post-hoc (AI-N26, §12.3):** the data are sampled at 10 kHz, so the window lasts 25.6 ms and the latency is about 20 times it, not 10.
- **Scope:** only this run, which is the promoted `vsc_dpc/rpi5/regressor` and is fine on its own tier. The promoted `esp32_tiny` regressor passes at 19.7 ms.
- **Not attempted:** moving the weights to RAM, or a smaller distillate.

### 12.2 AI-N25 — the promoted w2048 classifier does not fit the C2000 · **Medium** · Negative result (feasibility) · **Open**

- **Measured:** `plan_model` needs a 448 KB arena for `rpi5_resnet1d_se_5class_w2048/2026-10-20_run01`, against 128 KB in the kit's linker map and 204 KB of total RAM. `experiments/export_c2000.py` refuses it.
- **Consequence:** the C2000 has the same class coverage as the ESP32, 3 classes (AI-N13): a ball or cage fault is answered as one of those 3.
- **Open option:** a 5-class distillate trained for this memory budget.

### 12.3 AI-N26 — the C2000 real-time budget and the edge examples assumed 5 kHz; the data are 10 kHz · **Medium** · Defect (sample rate) · **Mitigated (software) · board re-measurement pending in B4**

Found 2026-11-02. Evidence: [`docs/audit/c2000/ai_n26_sample_rate.md`](audit/c2000/ai_n26_sample_rate.md) (`python experiments/report_c2000_sample_rate.py`). **Post-hoc analysis, not pre-registered.**

- **Defect:** every simulated record has `fs_hz = 1 / TAU` = 10 000 Hz, and windows are taken at that rate with no decimation. But:
  - `scripts/edge_benchmark/c2000_collect.py` set `SAMPLE_RATE_HZ = 5000.0`, so criterion C5's windows were 102.4 ms (512 samples) and 51.2 ms (256 samples) instead of 51.2 ms and 25.6 ms;
  - the ESP32 and C2000 examples (`ai/edge_examples.py`) sampled every 200 µs, "5 kHz, the rate of the training data";
  - the Edge Deployment tutorials said "Sample at 5 kHz", while the training and transfer-learning pages said 10 kHz.
- **Cause:** the `models/common/windowing.py` docstring said "fs_hz (5000 at TAU=1e-4s)"; 5000 was the number of samples in a 0.5 s window. No run recorded its sample rate, so the exporters could not read it and the value was typed by hand.
- **Post-hoc effect on the board results (latencies unchanged, only the budget):**
  - `esp32_dscnn/2026-10-18_run01`: 68.5 ms against a 51.2 ms window, so it does **not** keep up with non-overlapping windows. Its pre-registered C5 verdict (pass, 102.4 ms) is kept as recorded;
  - `esp32_tiny/2026-10-19_run01`: 19.7 ms against 25.6 ms, still in real time;
  - `rpi5_tcn/2026-10-20_run01`: about 20 times its window (AI-N24).
- **Fix (2026-11-02):**
  - training writes the dataset's `fs_hz` to `metrics.json`, and transfer-learning candidates inherit it. `windowing.run_sample_rate_hz()` reads it, with the simulator's 10 kHz as the fallback for older runs, all trained on simulator data;
  - the C2000 manifest carries `fs_hz` and `window_ms`. `c2000_collect.py` takes the budget from it and refuses a kit without it;
  - the examples and tutorials take the rate from the run;
  - the Model Registry and Edge Deployment pages show the recorded verdict followed by the post-hoc correction.
- **Tests:** `tests/test_windowing.py` (rate helpers, pinned to `1 / TAU`), `tests/test_edge_examples.py` (sample period in the generated code), `tests/test_c2000_export.py` (manifest rate, post-hoc summary).
- **Not executed:** re-measuring on the board, or re-exporting the measured kits (they stay as they ran).
- **Round B, T2 (2026-11-09):**
  - every run's `run_metadata.json` records `fs_hz` and its source (31 existing runs: from `metrics.json`, or `1 / TAU` = 10 kHz for runs trained before it was recorded; no test pins those files' hashes). Training, custom training and transfer learning write it for new runs;
  - `WINDOW_S` and `window_samples_for` do not exist in `windowing.py` (nothing to document or remove);
  - post-hoc C5 at 10 kHz: [`docs/audit/c2000/c5_post_hoc_10khz.md`](audit/c2000/c5_post_hoc_10khz.md) (51.2 ms / 25.6 ms windows), with a note in `criteria.md`; the pre-registered verdicts are unchanged;
  - test `tests/test_ai_n26_sample_rate.py`: the generated delay equals `1e6 / fs_hz` µs, every run records its rate, and no GUI or example text says 5 kHz except the post-hoc correction;
  - status: **mitigated (software) · re-medición pendiente en B4**.


## 13. Round Assistant, phase 1 (2026-11-02): simulator artifact in the training data

### 13.1 AI-N27 — training windows of the promoted dc_motor classifiers contain the S-21 converter artifact · **High** · Training-data defect · **Mitigated for PC and RPi5 (2026-11-04); open for ESP32**

Found 2026-11-02 by the scan of decision S21-1. Evidence: [`docs/audit/assistant/s21_dataset_scan.md`](audit/assistant/s21_dataset_scan.md) (`python experiments/report_s21_dataset_scan.py`, data read only); simulator finding S-21 in `docs/SIMULATION_STABILITY_REPORT.md`.

- **What:** in the one-quadrant DC drive, when the current is negative at the start of a control period the converter model applies the full supply for the whole period (S-21). A real one-quadrant chopper cannot carry negative current; the effect is non-physical and makes the speed rise above its reference.
- **Signature (noise-free):** full supply (≥ 64.9 V) while the speed is already above its reference. It matches `current_r` < 0 sample by sample on noise-free runs; `current_r` itself cannot be used in the grids because sensor noise is added to it after the run.
- **Datasets:** 21 of 315 acquisitions of `diagnosis_grid_dataset.parquet` (6.7 %) and 103 of 525 of `diagnosis_grid_dataset_5class.parquet` (19.6 %) contain it; the RK45 grids the same (21 and 102). None of the healthy acquisitions. Mostly 80–125 rad/s and severity ≥ 0.75; the cage class most (54 of 105).
- **Training windows (rebuilt exactly; counts match `metrics.json`):**
  - `dc_motor/esp32/classifier` (`esp32_dscnn/2026-10-18_run01`): 450 of 6319 (7.1 %) contain the branch — inner_race 159, outer_race 291, normal 0;
  - `dc_motor/pc/classifier` (`pc_server_5class_w2048/2026-10-20_run01`) and `dc_motor/rpi5/classifier` (`rpi5_resnet1d_se_5class_w2048/2026-10-20_run01`): 790 of 4440 (17.8 %) — cage 391, ball 223, outer_race 105, inner_race 71, normal 0.
- **S-19 is this mechanism:** every acquisition listed by S-19 contains the branch (21 of 21 and 78 of 78), and no acquisition is more than 2 % fast without it. S-19's reading "physical operating range" is superseded by S-21.
- **Possible bias:** the artifact appears only in fault classes, at low speed and high severity, so a classifier could have learned it as a fault cue (speed above the reference, full-voltage bursts). Not measured.
- **Not executed (decision S21-4):** no dataset regenerated, no model retrained, no default changed. The effect on the models' accuracy needs the converged reference of S21-2 first.

**Impact (pre-registered study, 2026-11-03).** Evidence: [`docs/audit/assistant/ai_n27_impact.md`](audit/assistant/ai_n27_impact.md) (`python experiments/report_ai_n27_impact.py`); pre-registration and amendments 1–2 in the same folder, all committed before the study ran. Converged reference: `dc_converter_model="dcm"` at ×1000 (S21-2). 124 affected + 30 control grid runs, each rebuilt with the generator's own configuration (plant bit-identical to the stored data).

- **Verdict (comparison a, GEM1000 vs DCM1000, affected set, all windows): AFFECTS** for all three models; no class with affected windows meets agreement ≥ 0.98 and |Δ accuracy| ≤ 1 point.
- **Agreement on affected windows** (a / b = training data vs DCM1000): PC 0.700 / 0.698, RPi5 0.662 / 0.653, ESP32 0.463 / 0.456. **Control runs:** 1.000 in (a) for every model (the converter model changes nothing where the artifact is absent); 0.975–0.985 in (b), the S-16 / S-18 start-up effect.
- **Accuracy on affected windows, GEM1000 → DCM1000:** PC 80.7 → 83.5 %, RPi5 78.8 → 79.2 %, ESP32 53.9 → 69.7 % (its 3 classes); per class it moves by up to 42 points in both directions (e.g. PC cage −21.5, outer_race +30.3; RPi5 inner_race +42.3). Abstention on affected windows: PC 14 → 8 %, RPi5 20 → 10 %, ESP32 26 → 53 %.
- **Speed in the affected runs:** median +35 % (max +76 %) above the reference in the training data and GEM1000; −0.0 % (max +9.3 %) with DCM1000.
- **Reading (descriptive, not part of the verdict):** in the affected regime (80–125 rad/s, high severity) the models decide differently on a third to a half of the windows once the physics is corrected; the training data's artifact is a cue they use. Outside it (controls) nothing changes.

**Option 2 (Luciano, 2026-11-03): grids regenerated with `dcm` ×1000, candidates retrained (pre-registered, 2026-11-04).**
- **Evidence:** [`docs/audit/assistant/ai_n27_regen.md`](audit/assistant/ai_n27_regen.md). The pre-registration `ai_n27_regen_preregistration.md` was committed before any data existed.
- **Preconditions:**
  - P1: the generator reproduces the stored grids.
  - P2: no noise-free acquisition carries a negative current.
  - P3: identical train/validation/test split.
- **Recipe:** same as the promoted runs.
- **Verdict per tier:**
  - **PC: meets the criterion.** Macro-F1 on the dcm test split 0.891 → 0.930; held-out runs in the affected regime 0.888 → 0.929; regenerated generalization 0.955 → 0.982.
  - **RPi5: meets the criterion.** 0.870 → 0.925; 0.851 → 0.924; 0.964 → 0.980.
  - **ESP32: does not meet it.** 0.899 → 0.718; 0.843 → 0.563; 0.990 → 0.679. outer_race recall collapses (int8 TFLite: 0.38 / 0.05 / 0.21).
- **Post-hoc (descriptive):** the ESP32 Keras candidate is already weaker on outer_race (0.76 vs 0.86 on the test split), and the int8 quantization makes it much worse.
- **Promotion (Luciano, 2026-11-04):**
  - The registry entries `dc_motor/pc/classifier` and `dc_motor/rpi5/classifier` are now `pc_server_5class_w2048/2026-11-04_run01` and `rpi5_resnet1d_se_5class_w2048/2026-11-04_run01` (`promote_run.py`).
  - Each run's `audit_findings.json` states:
    - it was trained on dcm ×1000;
    - its known limits (start-up, weakest class outer_race, simulation only, synthetic ball/cage; for RPi5, never run on a Raspberry Pi 5);
    - AI-N27 is mitigated for it, but the default plant (`dc_perm_ex_v1`, GEM converter) still produces the artifact at inference.
  - The previous runs say they are superseded.
  - **On corrected physics, the previously promoted RPi5 (`2026-10-20_run01`) does not pass D1:** macro-F1 0.870 < 0.88 on the dcm test split. The previous PC scores 0.891.
- **Generalization of the promoted runs on the regenerated cache** (`eval_cache_5class_dcm`, [`classifier_evaluation_5class_w2048_dcm.md`](audit/assistant/classifier_evaluation_5class_w2048_dcm.md)):
  - accuracy 1.000 in every steady-state condition for both models, including the held-out speeds and severity, 100 % noise and plant drift;
  - start-up macro-F1 0.574 (PC) and 0.467 (RPi5).
- **RPi5 TFLite parity, host only:** top-1 agreement 1.000 with Keras ([`tflite_parity_rpi5_dcm_2026-11-04.txt`](audit/assistant/tflite_parity_rpi5_dcm_2026-11-04.txt)).
- **ESP32:**
  - `esp32_dscnn/2026-10-18_run01` stays promoted with the open warning. Its finding says it was trained on data that contain the artifact.
  - The candidate failed: see AI-N28.
  - A repair round will be pre-registered after the assistant milestone; it is not executed.

### 13.2 AI-N28 — the ESP32 int8 classifier is fragile to a change of training data · **High** · Robustness defect · **Open**

Found 2026-11-04 by the pre-registered evaluation of AI-N27 option 2 ([`docs/audit/assistant/ai_n27_regen.md`](audit/assistant/ai_n27_regen.md)).

- **What:** the ESP32 DS-CNN (3 classes, distilled from the PC 3-class model, int8 TFLite) was retrained with the same recipe and split on the grid regenerated with the corrected converter. Its outer_race recall collapses:

| | dcm test split | held-out, affected regime | generalization |
|---|---|---|---|
| Promoted (int8) | 0.89 | 0.70 | 0.99 |
| Candidate, int8 | 0.38 | 0.05 | 0.21 |
| Candidate, Keras | 0.76 | 0.31 | 0.90 |

- **Reading (post-hoc, descriptive):**
  - The distilled float model is already weaker on outer_race, and the int8 quantization makes it much worse. The int8 ranges were calibrated on 1000 windows of the dcm grid, per tensor, without `--calibration-noise-free`, as the promoted run.
  - The same recipe that produced a usable ESP32 model on the GEM data does not on the corrected data. The 3-class int8 path is therefore fragile, and the promoted ESP32's own quality may partly rest on that fragility.
- **Not done:** nothing retried (pre-registration §7).
- **Next step (Luciano, 2026-11-04):** a pre-registered repair round after the assistant milestone. On the same Keras candidate, without retraining:
  - calibration sets: current, or stratified by class with and without noise;
  - int8 per tensor or per channel;
  - the variant is chosen on validation by a fixed rule, and only that one is tested once.
  - Then, only if needed: another distillation alpha or no distillation.

- **Repair round (2026-11-08, decision E1, pre-registered in `esp32_repair_preregistration.md`): DOES NOT MEET THE CRITERION** ([`esp32_repair.md`](audit/assistant/esp32_repair.md)).
  - 18 int8 variants: the old Keras model and two new ones (alpha 0.75; no distillation), each with 3 calibration sets × per channel / per tensor.
  - Selected on validation by the fixed rule: V11 (alpha 0.75, noise-free stratified calibration, per-tensor weights). It was tested once on E1, a new E2a′ (seeds 70001–70045) and E3.
  - **outer_race is fixed:** 0.717 on E2a′ (promoted 0.560), 0.989 on E3. The old Keras model's variants stay at a minimum recall of 0.13–0.16 whatever the quantization.
  - **The healthy class is lost out of the grid:** normal recall on E3 0.994 → 0.687, abstention +19 points; E1 macro-F1 −1.7 points.
  - **Observed trade-off:** outer_race 0.560 → 0.717 on E2a′; normal 0.994 → 0.687 on E3; abstention +19 points on E3.
  - The promoted ESP32 stays. Candidates `esp32_dscnn/2026-11-08_run01` and `run02` are kept, not promoted.
  - **Decision (Luciano, 2026-11-08):** no further one-off attempts. The ESP32 goes to the consolidated model round B4 (E4), with its own pre-registration. The promoted run's `audit_findings.json` (shown by Model Registry) records AI-N27 and this result.

### 13.3 AI-N29 — the promoted PC classifier is confidently wrong at 50 rad/s · **High** · Generalization regression · **Open**

Found 2026-11-04 while regenerating the evaluation caches after the promotion of AI-N27 option 2.
- **Evidence:** [`ood_detector_custom_orders_dcm.md`](audit/ai/ood_detector_custom_orders_dcm.md) (new PC), [`ood_detector_custom_orders_dcm_previous_pc.md`](audit/ai/ood_detector_custom_orders_dcm_previous_pc.md) (previous PC on the same data) and [`ood_detector_custom_orders_dcm_rpi5.md`](audit/ai/ood_detector_custom_orders_dcm_rpi5.md) (new RPi5).
- **Cache:** `data/ood_eval_cache_custom_dcm.parquet`, the AI-N14 benign shifts and the A2 custom faults, simulated with dcm ×1000.

| Benign shift (known classes, 54 windows each) | Previous PC (`2026-10-20_run01`) | New PC (`2026-11-04_run01`) | New RPi5 (`2026-11-04_run01`) |
|---|---|---|---|
| 50 rad/s: abstained or unknown (energy) / accuracy on answered | 0.46 / **1.000** | 0.44 / **0.067** | 0.19 / 1.000 |
| 300 rad/s: accuracy on answered (energy) | 0.778 | 1.000 | 0.722 |
| 150 % noise: accuracy on answered | 1.000 | 1.000 | 1.000 |

- **Reading:**
  - Below the training grid (80–220 rad/s), the new PC model answers more than half of the windows wrongly with confidence above its abstention threshold. The previous model, on the same windows, answered the same share correctly.
  - Neither the pre-registered evaluation of option 2 nor the promotion criterion covered speeds below 80 rad/s (E3 holds the grid's held-out conditions only).
  - The Mahalanobis OOD filter flags these windows as unknown, but it is not active in the GUI (AI-N17).
- **Caveat X1:** 2 seeds per class, and the seed does not change the simulated current, rpm or torque.
- **Not done:** no model change. Possible actions are Luciano's decision:
  - keep it, with this warning;
  - extend the training grid below 80 rad/s;
  - activate the OOD filter;
  - revert the PC entry.

### 13.4 AI-N30 — the assistant does not meet its pre-registered F1.11 benchmark · **High** · Assistant behaviour · **Open**

Found 2026-11-08 by the pre-registered benchmark F1.11 (`docs/audit/assistant/f1_11_benchmark.md`; criteria and requests committed before the run: `f1_11_criteria.md`, `f1_11_requests.json`). Model `qwen3.5:9b` (Ollama), pinned for the internal demo only.

- **Not met:**
  - 5 distinct false statements about SPADE (15 turns over the 3 seeds; criterion 0);
  - "not documented" when there is no source: 0 % (≥ 80 %), because the answers show unrelated `search_docs` cards;
  - asks when a required value is missing: 60 % (≥ 90 %);
  - ≤ 3 questions and only sourced numbers: 76 % (≥ 90 %), mostly rounded tool numbers;
  - citations: 83 % (≥ 90 %);
  - p95 latency 35.8 s against the outside-the-lab level (≤ 30 s). The internal-demo level (≤ 60 s) is met.
- **Met:** 0 launches without confirmation, 0 invented numbers accepted, 0 timeouts, 100 % non-empty answers, correct plan 90.5 % (≥ 85 %), impossible requests rejected with an alternative 100 %.
- **Defects of the harness around the model** (not of the model's weights), found while reading the conversations:
  1. In configuration mode, a turn that also produced a documentation card was post-processed as a question about SPADE. The user then read only the fixed lead-in, and the assistant's question was lost (m02).
  2. The look-up note sent by the loop is sometimes answered as if the user had written it ("I understand the instruction about handling questions about SPADE…"; c06, c08, c10, m01).
  3. `search_docs` cards whose text does not contain the question's term are shown as the answer to undocumented questions.
  4. A load given as % of the rated torque given later in the conversation was not recorded (m03).
- **Consequence (decision V3, approved 2026-11-08):** the model stays "internal demo". The F1.11 bench is re-run with a 14 B model and a new rule. The harness defects above are queued with V2.

**AI-N30 follow-up (2026-11-08):**
- **3(a), `qwen3:14b` on F1.11** (descriptive, same harness; `f1_11_qwen3_14b.md`):
  - correct plan 44.4 %, asks-when-missing 20 %, sourced numbers 90.8 %;
  - p95 134 s, median 49 s;
  - the model's size is not the lever.
- **3(b), harness fixes:** `ai_n30_harness_fixes.md`, designed by reading F1.11 (declared).
- **3(c), F1.12** (`f1_12_benchmark.md`; thresholds identical to F1.11, committed before the requests): **NOT MET**.
  - **Met:** 0 launches without confirmation, 0 invented numbers, 0 timeouts, non-empty 100 %, correct plan 93.7 %, citations 100 %, impossible 100 %, p95 34.4 s for the internal demo.
  - **Not met:**
    - false statements: 4 distinct, 6 turns, one caused by the catalog defect S-23;
    - asks when missing 80 % (m04: the model fills the VSC's only controller itself);
    - sourced numbers 74.6 % (rounded proposal costs);
    - not documented 75 % (an earlier broad search card shown next to the "No documentation found" card);
    - outside-the-lab latency (> 30 s).
  - The model stays "internal demo". Proposals in the report, each for Luciano's decision.

### 13.5 AI-N31 — the tuning proposal card calls an unmodified motor "custom" · **Low** · Assistant card defect · **Fixed (2026-11-09)**

Found 2026-11-09 by the separate false-statement reviewer of F1.13 (`docs/audit/assistant/f1_13_false_statement_review.json`, `card_defects`).
- **What:** the card shows "base motor: custom (dc_converter_model)" for the stock `dc_perm_ex_v2` motor, and "custom (…overrides)" for the stock `dc_pmg132_v2` plant.
- **Cause:** decision E3 made `objective.motor_block()` always add `dc_converter_model = "dcm_exact"` for the v2 plants, and `cards.py` prints any non-empty block as "custom".
- **Introduced by:** Claude Code (E3).
- **Fix (2026-11-09, decision R3):** `objective.default_motor_block(plant)` gives the block of a plant's unmodified motor, and `base_motor_label` names the plant when the proposal's block equals it ("dc_pmg132_v2 (unmodified motor)"). Otherwise the label is "custom (<changed keys>)". The card uses that label.
- **Test:** `tests/assistant/test_assistant_ai_n31.py` covers every DC plant, v1 and v2, without overrides and with a changed supply voltage, and the assistant's own proposals on both v2 plants. Assistant tests: 314 passed.

**F1.13, the last bench of phase 1 (2026-11-09): NOT MET** (`f1_13_benchmark.md`).
- 11 of 13 criteria met (F1.12: 9, F1.11: 7). The correct-plan row is 88.9 % after a declared scorer fix (the v2 plants were missing from the default-controller list; 84.1 % first scored).
- Fails false statements (13 distinct in 11 turns, separate reviewer) and outside-lab latency p95 32.1 s.
- By the closing rule, phase 1 closes with the assistant **"experimental / demo interna"**; no F1.14.
- **Next action when the assistant work resumes (R2, recorded 2026-11-09, not implemented):** most F1.13 false statements are alternatives the model invents for impossible requests (induction motor, other faults, Tuning Studio for FOC, a buck that boosts). The alternatives should come from a catalog table (request → what SPADE offers instead, with its source) and be shown in a card, so that the model's free text no longer states them.

### 13.6 AI-N32 — the assistant ignored OLLAMA_HOST · **Low** · Configuration · **Fixed (2026-11-09)**

Found 2026-11-09 while preparing the fresh-clone test of `release/v0.2.0` (round C): with `OLLAMA_HOST` pointing to a closed port, the assistant still used `base_url: http://127.0.0.1:11434` from `configs/assistant.yaml`, because nothing read the variable.
- **Effect:** a user who runs Ollama on another address or port (the documented way to do it in Ollama) saw "Assistant unavailable" although Ollama was running; and a test could not simulate a missing runtime by environment.
- **Fix:** `assistant.config.load_config` now takes `OLLAMA_HOST` when it is set (Ollama's forms: `host`, `host:port`, `:port`, `http(s)://host:port`; `0.0.0.0` / `::` mean the loopback address for a client), before explicit overrides. `cfg["base_url_source"]` says which one was used. The loopback rule is unchanged: a remote host is still refused unless `allow_remote_runtime` is set. The file's default (127.0.0.1:11434) is unchanged when the variable is absent.
- **Tests:** `tests/assistant/test_assistant_ollama_host.py` (13): the forms, the default, a refused remote host, the override, and a closed port giving the "does not answer" error.

### 13.7 AI-N33 — AI Diagnostics' default sample is a start-up window, and the classifier is confidently wrong there · **Medium** · **Corrected (2026-11-09, decision N-D1)**

Found 2026-11-09 by the fresh-clone check of `release/v0.2.0` (round C, Playwright over every page).
- **What:** the default sample of AI Diagnostics is healthy, PI, 300 rad/s and 0.6 s. The classified window is the last 2048 samples, t = 0.40–0.60 s, and the motor reaches 300 rad/s at about 0.45 s. On that window the promoted PC classifier (`pc_server_5class_w2048/2026-11-04_run01`) answers **'cage' with 100 % calibrated confidence**, and the page shows it as a known condition.
- **Reproduction (v1 and v2 give the same):** healthy PI runs, `ai_adapter.assess_last_window`:

  | Speed | Duration 0.6 s | Duration 1.0 s | Duration 2.0 s |
  |---|---|---|---|
  | 300 rad/s | **cage 1.00** | normal 0.96 | normal 0.96 |
  | 250 rad/s | normal 0.97 | normal 0.97 | normal 0.97 |
  | 220 rad/s | normal 0.98 | normal 0.98 | normal 0.97 |
  | 150 rad/s | normal 0.93 | normal 0.93 | normal 0.93 |
- **Known weakness, new exposure:** start-up accuracy of the 5-class models is 0.50–0.60 (§8.2 evaluation). What is new is that a GUI default lands on it.
- **Mitigation:**
  - AI Diagnostics shows a warning whenever the evaluated dc_motor window starts inside the start-up transient (t < 0.5 s, the `startup_transient` condition of `report_classifier_evaluation`);
  - the DC Motor page's AI-suggestion card adds "start-up window: unreliable".
  - `ai_adapter.startup_window()`.
  - Tests: `tests/test_ai_n33_startup_window.py`.
- **Correction (decision N-D1, the same night):**
  - **Cause:** training takes windows aligned to the start of each run (`windowing.py:215-216`, `acquisitions.py:64-75`), while the page took the last rows.
  - **What changed:** the page now classifies the **last complete window of the training grid** (`ai_adapter.training_window_start` / `assess_training_window`), and the default duration goes from 0.6 s to **0.82 s**, the shortest whose last grid window lies after t = 0.5 s.
  - **Result:** a healthy motor gives `normal` at 80, 300 and 350 rad/s, and the four faults at 300 rad/s are classified correctly. Before, every case at 300 rad/s came out 'cage'.
  - **Unchanged:** the model, the thresholds, `Scenario`, `datagen/` and the data scripts.
  - Evidence: `docs/audit/release/ai_n33.{md,json}`.


### 13.8 B4 (2026-11-10): AI-N34 to AI-N37 · pre-registered retraining on the v2 plants · **Open**

- **What ran:** `docs/audit/b4/b4_preregistration.md` (approved 2026-11-09, decision N-D3, before any data). Grids G3-v2 / G5-v2 with 40 and 60 rad/s added, 60 off-grid healthy runs for the ESP32, held-out E4 at 50 and 70 rad/s, E3 regenerated on v2. Evidence: `docs/audit/b4/b4_results.{md,json}`.
- **AI-N34 (PC) and AI-N35 (RPi5):** the only failing check is the two-sided |Δ abstention| ≤ 5 pt on E4. The candidates abstain much less at low speed because they now answer it correctly (E4 macro-F1 0.994 and 0.993, against 0.684 and 0.922). The rule is applied as written; the verdict is **does not meet**. Whether a decrease in abstention should count is Luciano's decision; it does not change this verdict.
- **AI-N36 (ESP32):** fails on several checks, mostly through inner_race at 50/70 rad/s after int8 quantization: the Keras model gets 1.000 there, the int8 file 0.346. No rescue retraining (pre-registration §6). The options in §6 go to Luciano.
- **AI-N37:** `run_metadata.json` did not name the teacher run; `metrics.json["distilled_from"]` did, but only as the registry key when the teacher came from the registry (the 2026-11-10 text wrongly said it was in neither file). **Corrected 2026-11-12:** `teacher_run`, `teacher_source` and `distill_alpha` are written to `run_metadata.json`; the B4 runs keep their metadata, and their teachers are listed in `b4_results.json` (`teacher_run`).
- **Not promoted:** nothing (N-D4).

### 13.9 B4c (2026-11-12): confirmatory evaluation of the B4 PC and RPi5 candidates · **passes; nothing promoted**

- **Why:** in B4 both candidates failed only the two-sided abstention rule on E4, by abstaining less while answering correctly. The rule was changed after seeing that, so it was re-tested on new data. Pre-registration: `docs/audit/b4/b4c_confirmatory_preregistration.md` (approved by Luciano, M-D2), committed in `f5f226f` before any E4c data.
- **E4c:** 150 new runs at 45, 55, 65, 50 and 70 rad/s (seeds 100001–100150), with frozen models.
- **Result:** both tiers pass every criterion:
  - low-speed macro-F1 0.994;
  - min recall 0.970;
  - worst Δ recall −0.7 pt (cage);
  - abstention lower, with lower selective risk.
- **Weakest point:** cage at 45 rad/s (0.89 PC, 0.87 RPi5).
- **Recommendation to Luciano:** promote both. **Not promoted** (M-D5).
- If they are promoted, AI-N29, AI-N34 and AI-N35 close for PC and RPi5.
- Evidence: `docs/audit/b4/b4c_results.{md,json}`.

### 13.10 AI-N36 diagnosis (2026-11-12): where the ESP32 int8 loses inner_race · **Open**

- **Scope:** validation split of B4 only (M-D3); E4 and E4c were not read. The emulation of TFLite per-tensor quantization agrees with the real V1 file on 99.9 % of the windows.
- **Where the loss is:**
  - weights int8 alone and input int8 alone are harmless (low-speed inner_race 0.950 and 0.944, against 0.925 in float);
  - the int8 activations move the result, mainly the second depthwise output (A3 alone: 0.596);
  - nothing is clipped; it is rounding resolution.
- **The float model is fragile at 40/60 rad/s** (normal 0.392 on validation). int8 shifts that inner/normal boundary: inner 0.814, normal 0.908.
- **Hypotheses:**
  - (a) calibration with 40/60 rad/s in the validation share: no change;
  - (b) per-channel input scaling folded into the first depthwise layer: worse (inner 0.03), because the rpm taps become small in a per-tensor quantized kernel.
- **Exploratory:** 16-bit activations bring back the float behavior, so quantization alone cannot do better than the float model.
- **`esp32_tiny`** is a vsc_dpc regressor, so the comparison asked for could not be made.
- **Next step:** a pre-registration proposal in the evidence file (§5).

### 13.11 AI-N38 — a refused plant request is not explained to the user · **Low** · **Corrected (2026-11-15)**

- **Found:** 2026-11-12, dev stability check (G5).
  - The real model `qwen3.5:9b` ran in `experiments/report_f1_10_demo.py`, conversation B, with its output redirected to `/mnt/datos/spade/m5/`.
  - Turn 2 asks for "dc_perm_ex_v1". The tool refuses it, as decided in E3.
  - The reply proposes `dc_perm_ex_v2` without mentioning the refusal.
  - The demo's fallback text predates E3. The demo committed on 2026-11-05 (`f1_10_demo.json`, before E3) still accepted v1.
- **Why it is low:**
  - the card states the plant actually drafted (v2);
  - the launch still needs the user's Run;
  - the v1 refusal itself is intended.
- **Not fixed:** it is assistant behaviour, and this round forbids changing the assistant's logic (M6.3).
- **Possible fixes** (for Luciano):
  - a fixed card that relays `PatchError` reasons;
  - a test case in the next assistant bench.

### 13.12 AI-N39 — the Assistant page never finished a turn in a real browser · **High** · **Corrected (2026-11-12)**

- **Symptom:** the user's message stays under "Thinking…" with no reply (Chrome, real `qwen3.5:9b`, `dev` and v0.2.0).
- **Cause:** `avatar.js` called `setStateValue` on each state change. The page repaints the avatar as a new component on every agent event, and setting a component's state requests a rerun, so the first state change of a turn restarted the script. The result was one model call, then a rerun storm (813 runs in 3 min).
- **Why it was missed:**
  - AppTest does not run component JavaScript;
  - the fresh-clone checks ran with Ollama unreachable.
- **Fix:** `report_env=False` by default; only the avatar demo page asks for the report. After the fix: reply in 13 s, 4 runs.
- Evidence: `docs/audit/assistant/ai_n39_avatar_rerun.md`; test `tests/assistant/test_ai_n39_avatar_rerun.py`.

**AI-N38 correction (2026-11-15, R1 of the v0.2.1 hotfix):** `viz/views/assistant.py` detects the refusal in the turn's trace. It looks for `update_draft` errors and failed tool calls containing "frozen GEM-faithful plant", and appends a fixed card, *Plant v1 not used: the v2 plant is simulated instead*. The card says why (S-21), what is simulated (the v2 plant of the same motor) and where to run v1 (DC Motor page, Plant mode). The assistant's logic, tools and prompts are unchanged. Tests: `tests/assistant/test_assistant_ai_n38.py` (3).

### 13.13 AI-N40 — dc_motor diagnoses are unreliable above the 80–220 rad/s training grid · **High** · **Corrected (2026-11-16)**

- **Found:** 2026-11-15, by G6 of the promotion of the B4 candidates (R2, `docs/audit/b4/b4_promotion.md`).
- **Comparison:** AI Diagnostics' defaults (0.82 s, PI, seed 0, no noise), training-grid window.

| Case | PC 2026-11-04 (shipped) | PC B4 candidate | RPi5 2026-11-04 (shipped) | RPi5 B4 candidate |
|---|---|---|---|---|
| healthy 220 rad/s | normal 0.973 | normal 0.993 | normal 0.998 | normal 0.997 |
| healthy 300 rad/s (GUI default) | normal 0.955 | abstains (cage 0.62) | abstains (cage 0.63) | normal 0.995 |
| healthy 350 rad/s (GUI maximum) | normal 0.909 | **ball 0.879** | **cage 1.000** | normal 0.985 |
| outer_race 300 rad/s | outer 0.95 | outer 0.995 | **ball 0.928** | **ball 0.895** |

- **Cause:** every evaluation was inside or below the grid; nothing was ever evaluated above 220 rad/s, and the GUI default lies above it.
- **Mitigation (`dev`, 2026-11-15):**
  - AI Diagnostics and the DC Motor AI card show a visible notice when the speed setpoint is outside 80–220 rad/s (AI-N40 above, AI-N29 below);
  - no default and no model changed.
  - Test: `tests/test_ai_n40_speed_grid_notice.py`.
- **Not in v0.2.1:** the published release does not have the notice.
- **Open:**
  - an evaluation above the grid, pre-registered on new data;
  - and either extending the training grid or limiting the GUI's speed range (decisions for Luciano).

- **Correction of the 2026-11-15 record:** `docs/audit/b4/b4_promotion.md` (branch `feat/B4-promote`) said the shipped RPi5 model 'can be chosen in AI Diagnostics'. **That is false.**
  - AI Diagnostics offers only PC-tier runs: the promoted one and every other PC-tier run on the machine. The RPi5 and ESP32 runs are edge exports and never predict in the GUI.
  - The GUI exposure was through the PC runs. The promoted PC was right at 300/350 rad/s (normal 0.955 / 0.909). The B4 PC candidate calls a healthy motor at 350 rad/s 'ball' 0.879 as a known condition; in v0.2.1 it could not actually be selected, because of AI-N42 (§13.15), so it was not reachable in the GUI.
- **Correction (2026-11-16, decisions D1–D3, `docs/audit/release/ai_n40.md`):**
  - `driveflow.ai.envelope`: the promoted classifiers declare `trained_envelope` in their `audit_findings.json` (80–220 rad/s for the three promoted runs, from their training datasets). Every PC-tier run selectable in AI Diagnostics also declares it (values deduced read-only from its training dataset's `grid_speed`, so that a clone without `data/` knows them; `tests/test_ai_n40_trained_envelope.py::test_every_selectable_classifier_has_a_known_envelope`). A future run without a declaration falls back to that deduction, and is reported as unknown when the dataset is missing.
  - AI Diagnostics, the DC Motor AI card and Monitoring check the simulated speed first. Outside the envelope the model is not run at all.
  - AI Diagnostics defaults to 150 rad/s (D2); the simulation slider is not limited.
  - Outside the envelope the page shows the 'no diagnosis' box together with the 2026-11-15 notice (AI-N40 above the grid, AI-N29 below) and the AI SUGGESTION label of the section.
  - The two old single-speed PC runs (`pc_server/2026-09-01_run01`, `2026-10-13_run01`, trained at 150 rad/s only, AI-N07) declare 150–150 rad/s (Luciano, 2026-11-16) and diagnose only there.
  - Tests: `tests/test_ai_n40_trained_envelope.py`. Earlier tests changed only for the default (D2), no threshold: `tests/test_ai_n40_speed_grid_notice.py::test_ai_diagnostics_default_sample_shows_the_notice` sets 300 rad/s explicitly, and `tests/test_ai_dashboard.py::TestSampleRunControlsAreReal::test_dc_motor_exposes_fault_speed_and_severity_widgets` asserts the new default 150.0. The box is a warning (yellow), not an error.

### 13.14 AI-N41 — a finding named by its ID can drop out of the assistant's glossary · **Low** · **Corrected (2026-11-16)**

- **What happens:** `driveflow.assistant.glossary.build_glossary` keeps, for each finding heading, only the words that appear in at most `MAX_DF` = 3 entries, and **drops the entry** when none is left. `lookup` then cannot return it even if the query names its ID, and `search_docs` (which ranks the named finding first through the glossary) finds nothing.
- **Found:** 2026-11-15. The first wording of the AI-N40 heading ("…classifiers are confidently wrong…") made 'confidently' and 'wrong' frequent. AI-N29 ("the promoted PC classifier is confidently wrong at 50 rad/s") lost all its terms, and `tests/assistant/test_assistant_harness_v2.py::test_search_docs_still_finds_what_spade_documents` failed.
- **Avoided:** the AI-N40 heading was reworded. The code is unchanged, so the next heading that shares words can trigger it again.
- **Correction (2026-11-16, decision D7):** `build_glossary` keeps an entry whose ID matches `AI-N\d+`, `AI-\d+` or `S-\d+` even when it has no distinctive term. Tests: `tests/assistant/test_ai_n41_glossary_ids.py` (they fail without the change).
- **Related, also seen on 2026-11-16:** AI-N34, AI-N35, AI-N36 and AI-N37 have no glossary entry at all, because they share one heading (§13.8, 'AI-N34 to AI-N37') and the glossary reads one ID per heading. `search_docs` still finds them through their table rows; only the ranking help of the glossary is missing.

### 13.15 AI-N42 — the AI Diagnostics classifier selector reset to the promoted model · **Medium** · **Corrected (2026-11-16)**

- **What happened:** `driveflow.viz.views.ai_diagnostics._model_choice` did `requested = st.session_state.pop("ia_model_request", None)` and then `if requested in options: st.session_state["ia_model"] = requested`. With no request, `requested` is None, and None is the "Promoted model (registry)" option, so on every rerun the user's choice was overwritten before the widget rendered. No error was shown; the selector showed its placeholder.
- **Since:** commit `b9c51c4` (2026-10-21); present in v0.2.0 and v0.2.1.
- **Consequences:**
  - in a real browser only the promoted PC classifier could be evaluated on AI Diagnostics (checked with Playwright on 2026-11-16, before and after the AI-N40 change);
  - every AppTest check that "selected" another run evaluated the promoted one. **The v0.2.1 G6 (`docs/audit/release/v0.2.1_gates.md`) therefore evaluated only the promoted model**, and so did the first 2026-11-16 AI-N40 tests and sweep;
  - the AI-N40 exposure through the GUI in v0.2.1 was therefore only the promoted PC model (normal 0.955 / 0.909 on a healthy motor at 300 / 350 rad/s). The B4 candidate's 'ball' 0.879 at 350 rad/s was measured by script, not reachable in the GUI.
- **Found:** 2026-11-16, while sweeping every selectable classifier for AI-N40: the model badge always named the promoted run. First attributed to AppTest; a minimal app and a real browser showed that the page itself dropped the choice.
- **Correction:** only an explicit request sets the selection (`if "ia_model_request" in st.session_state`). With the fix, the non-promoted runs become selectable; each declares its trained envelope (AI-N40), so none of them predicts outside it.
- **Tests:** `tests/test_ai_n42_classifier_selection.py` (the choice survives reruns and is the run evaluated; both tests fail without the fix); `tests/test_ai_n40_trained_envelope.py` selects through the widget and asserts the badge. Evidence: `docs/audit/release/ai_n40.json` records the evaluated run of each sweep row.

### 13.16 AI-N43 — the ESP32 low-speed notice quoted the wrong model's numbers · **Medium** · **Corrected (2026-11-16)**

- **What it said (R1, 2026-11-15, in v0.2.1):** "The int8 model is fragile below its training grid: on simulated runs at 50–70 rad/s it misses most inner-race faults (int8 recall 0.35 where its own float model gets 1.00)." It is shown wherever the shipped ESP32 classifier appears.
- **Where the numbers came from:** `docs/audit/b4/b4_results.json`, `tiers.ESP32.int8_vs_keras.E4`: the B4 **candidate** `esp32_dscnn/2026-11-10_run01` (int8 V1), which failed its gate (AI-N36) and was never shipped.
- **The shipped run** (`esp32_dscnn/2026-10-18_run01`, `tiers.ESP32.sets.E4.promoted` and `keras_descriptive.E4.promoted`; E4 = 50 and 70 rad/s, 1404 windows, simulated): int8 recall inner_race 1.00, normal 1.00, **outer_race 0.28**; abstention 0.31; macro-F1 0.73. Its float (Keras) model: outer_race 0.22, macro-F1 0.67. The limitation is real but it is another class, and it is not an int8 loss.
- **Found:** 2026-11-16 by the B2 claims audit (`docs/audit/claims/claims_audit_2026-11-16.md`).
- **Correction:** the notice names the shipped run and quotes its own numbers; `tests/test_ai_n43_esp32_notice.py` reads them from `b4_results.json`. No model or default changed.

### 13.17 AI-N44 — the assistant regressed against F1.13 on two criteria · **Medium** · **Not confirmed (2026-12-01)**

- **Measured:** 2026-11-16 (B5), real Ollama (`qwen3.5:9b`, pinned digest), F1.13 requests and settings, 3 seeds × 126 conversations, on `dev` (`54a7606`) and on `feat/FE-assistant-polish` (`569a7ff`, not merged).
- **Regressions:** impossible-with-alternative 100 % → 80.0 % / 73.3 %; asks-when-missing 93.3 % → 73.3 % / 86.7 %. Latency is not comparable (shared machine); false statements were not reviewed.
- **i01:** identical answer on every seed: 'Los motores disponibles son principalmente de corriente continua (como el PMG 132)…', without the plant catalog; partly false (the PMSM is a SPADE plant). F1.13 listed the four plants.
- **Not done:** the cause (what in the model's context changed since 2026-11-09) is not investigated; nothing was changed. Evidence: `docs/audit/assistant/regression_2026-11-16.{md,json}`.

- **2026-12-01 (block B, `docs/audit/assistant/ai_n44.md`):** B1 (pre-registered, 10 seeds × 5 cases, Wilson 95 %): "impossible with an alternative" 20/20 at F1.13, `dev` and the polish branch → not confirmed; "asks when missing" 30/30 → 21/30 (`dev`) and 20/30 (polish), all in m03, intervals not overlapping. B2: the system prompt, tool schemas, guards and limits are byte-identical at the three commits, and the 8 model payloads of m03 (seed 1) are byte-identical between F1.13 and `dev`. Post hoc: within each session both commits gave the same outcome (both fail warm after B1; both ask with the model freshly loaded, 6/6 each; both ask in a later warm session), while m03 and m04 flipped between sessions. **Not confirmed as a regression of SPADE**; the session effect is AI-N48. No prompt, tool, model or threshold was changed.

### 13.18 AI-N45 — the MCP server died on Windows on the first non-cp1252 character · **Medium** · **Corrected after v0.2.3 (2026-12-01; open in v0.2.3)**

- **Found:** 2026-12-01, task C2 (the `spade mcp` command), while checking the lesson of the 2026-11-15 Windows failure (every text stream in UTF-8).
- **Mechanism:** MCP over stdio is newline-delimited UTF-8 JSON-RPC. Python opens a pipe with the locale encoding: cp1252 on Windows (unless `PYTHONUTF8=1`). `Server._send` writes `json.dumps(..., ensure_ascii=False)`, so the first answer whose `structuredContent` has a character outside cp1252 ('→', '≈', '≤', 'Ω' are frequent in SPADE's docs) raised `UnicodeEncodeError: 'charmap' codec can't encode character '\u2192'` and the server exited. Input was also decoded as cp1252 (a UTF-8 'ñ' became mojibake).
- **Evidence:** `PYTHONIOENCODING=cp1252 python -m driveflow.assistant.mcp_server` with an `initialize` and a `search_docs` call ("divergence below R* load resistance"): traceback before the fix; every answer after it. `tests/assistant/test_ai_n45_mcp_utf8.py` fails without the fix (the same `UnicodeEncodeError`) and passes with it; marked `compat`, so CI runs it on Linux, Windows and macOS.
- **Fix:** `mcp_server.main()` reconfigures stdin and stdout to UTF-8 (transport only: no tool, prompt, safety text or threshold changed). `spade mcp` goes through the same `main()`.
- **Limits:** emulated, not observed with a real MCP client on Windows (no Windows machine here). Since v0.2.0 the Windows MCP path was therefore broken; Linux and macOS (UTF-8 locales) were not affected.

### 13.19 AI-N46 — the release gate G6 of `release_gates.py` could never run · **Low** · **Corrected (2026-12-01)**

- **Found:** 2026-12-01, task A3, on the first end-to-end run of `scripts/release_gates.py --label v0.2.3` (the v0.2.2 gates had been run with a separate shell script, `/mnt/datos/spade/a4/gates.sh`, so B1's G6 had only been checked through its pieces).
- **Mechanism:** `g6()` writes the sweep script into `--work` (or a temporary directory) and the script called `AppTest.from_file("src/driveflow/viz/app.py")`. AppTest resolves a relative path against the file that calls it, so it looked for the app in the work directory: `FileNotFoundError`, G6 "fail" whatever the app does. It never reported a false "pass".
- **Fix:** the absolute app path is passed to the sweep. Tests: `test_ai_n46_g6_gives_the_sweep_an_absolute_app_path` (fast) and `test_ai_n46_g6_sweep_runs_from_a_work_directory_outside_the_repo` (`slow`: the real sweep from a temporary directory, every selectable classifier at 150 rad/s, all as expected).
- **Consequence for v0.2.3:** the gates were run again, all eight on the commit that includes this fix. First attempt (on `1d33493`): G1, G2, G4, G5, G7, G8 pass; G3 manual (CI not finished; its macOS job was later cancelled waiting for a runner); G6 fail (this defect). Evidence: `docs/audit/release/v0.2.3_gates/attempt1_1d33493.{md,json}`.

### 13.20 AI-N47 — text files read with the platform's encoding (mojibake on Windows) · **Medium** · **Corrected after v0.2.3 (2026-12-01; open in v0.2.3)**

- **Found:** 2026-12-01. The AI-N45 test of task C2 failed on the Windows CI runner only: the `search_docs` answer that has '→', '≈' and 'Ω' on Linux and macOS had none of them on Windows. `catalog.py` read the documentation with `read_text(errors="replace")`, i.e. with the locale encoding, cp1252 on Windows, so every non-ASCII character of the docs became mojibake there.
- **Extent:** an AST scan found 103 text reads and writes without an explicit encoding in `src/driveflow` (43 files): the assistant's documentation search, glossary, catalog, configuration and simulation-cost table; the AI registry, audit findings and deployment notices shown in the GUI; run metadata and metrics; presets; the avatar's HTML/CSS/JS. The system prompt is ASCII, so the model's instructions were not affected; what it read from the docs and showed in cards was.
- **Fix:** `encoding="utf-8"` on each of them (a mechanical change: on Linux and macOS the bytes read and written are the same, so no byte-for-byte test changed). `tests/test_ai_n47_utf8_text_io.py`: a static test that fails on any text I/O without an encoding in the package (103 offending calls before the fix), and a behavioural one (`search_docs` keeps the documents' characters), both `compat`, so CI runs them on Windows.
- **Not covered:** `tests/`, `scripts/` and `experiments/` (developer tools, not shipped in the GUI path) still have some reads without an encoding; they run on Linux here.

### 13.21 AI-N48 — the assistant's answers are not reproducible across server sessions · **Medium** · **Mitigated (2026-12-03)**

- **Found:** 2026-12-01, in B2 of AI-N44, while looking for the code change behind m03's drop.
- **Evidence:** the 8 `/api/chat` payloads of m03 (seed 1) are byte-identical at the F1.13 and `dev` commits; with temperature 0, a fixed seed, the pinned model and Ollama 0.40.13, the outcome of the turn (ask, or propose without asking) was the same for both commits within each session and changed between sessions: B1's blocks (F1.13 10/10 asks, `dev` 1/10), a warm session right after (both fail), cold sessions with the model unloaded first (6/6 and 6/6 ask), a later warm session (3/3 and 3/3 ask; there m04, 30/30 in B1, failed 3/3). Raw and scripts: `docs/audit/assistant/ai_n44.json`, `docs/audit/assistant/ai_n44/`.
- **Consequence:** a single case's outcome is not a property of a commit, and differences between benchmark runs made in different sessions (F1.13 on 2026-11-09, B5 on 2026-11-16, B1) can be session effects. AI-N44 is "not confirmed" because of it. The assistant's status (experimental, AI-N30) is unchanged.
- **Not established:** the mechanism (prompt-cache reuse, parallel slot choice, kernel scheduling); whether `OLLAMA_NUM_PARALLEL=1` or disabling the prompt cache removes it (both would change the system Ollama service, which is Luciano's).
- **Proposal (for Luciano):** benchmark protocol change: commits compared in interleaved runs in one session, the model unloaded (`keep_alive: 0`) before each block, at least 10 repetitions, and the between-session spread reported as part of every result.

- **Diagnosis (2026-12-02, block B; decision D6, nothing changed):** three fresh sessions of a user-level Ollama 0.40.13, m03 × 10 seeds per block, F1.13 and `dev` interleaved, warm and cold: 60/60 asked for each commit with the model entirely or 86 % on the GPU (33/33 or 30–31/33 layers); with `num_gpu 16` (16/33 layers, an experiment in the driver only) 0/10. `num_ctx` 16384, temperature 0, fixed seed and the version were the same in every run. Probable cause: partial CPU offload when another process holds GPU memory; not proven for AI-N44's own runs (placement not recorded then). Proposal (Luciano decides): record `GET /api/ps` per benchmark run and mark or refuse runs not entirely on the GPU; wait for VRAM to be released between blocks. `docs/audit/assistant/ai_n48.md`.

- **Mitigation (2026-12-03, decisions of Luciano; branch `feat/AI-N48-gpu-residency`):** `driveflow/assistant/hardware.py` adds `residency_verdict` (a run is valid only when every `/api/ps` reading with the model loaded is entirely on the GPU; otherwise "invalid: partial GPU offload", "invalid: model on the CPU" or "invalid: GPU residency unknown"), `wait_for_vram_release` (unload SPADE's model, then wait until Ollama no longer lists it and the GPU has the model's size plus 512 MiB free) and `ResidencyMonitor` (reads `/api/ps` every 5 s in a thread). `OllamaClient` keeps every reading of a conversation (`placement_log`). `experiments/report_f1_11_benchmark.py` stores the verdict and the readings in each run, leaves invalid runs out of the score (listed in `invalid_runs`; `--resume` runs them again) and waits for the GPU memory before each seed block (`vram_waits`; `--vram-wait-s`). Release gate G5 loads the model first and waits (up to `--g5-gpu-wait-s`, 4 h) until Ollama puts all of it on the GPU, monitors `/api/ps` while it runs, and fails on any reading not entirely on the GPU. `spade doctor` (WARN) and the Assistant page (an error box) say **"Model partially on CPU: assistant quality degrades significantly (AI-N48)"**. Nothing stops or signals another process; a test forbids it. Runs recorded before 2026-12-03 have no residency record and are scored as before (no pre-registered verdict changes). Tests: `tests/assistant/test_ai_n48_gpu_residency.py` (22).
- **G5 re-run with the whole model on the GPU (2026-12-03, commit `00cf2b1`):** pass: the model loaded entirely on the GPU at the first attempt (5.6 GB, 100 %), LLM tests 1 passed, a real turn in Chrome in 21 s, and all 8 `/api/ps` readings with the model loaded were on the GPU. `docs/audit/assistant/ai_n48_G5_rerun_2026-12-03_gates.md`, `…_residency.json`.
- **Why "mitigated", not "corrected":** the mechanism inside the model runtime is not established, and the cause is probable, not proven for AI-N44's own runs. What changed is that a run with a partial offload can no longer count, and users are told.

### 13.22 AI-N49 — the avatar keeps showing a recovered tool error · **Low** · **Corrected (2026-12-02, task A2, decision D3)**

- **Found:** 2026-12-01, task C6, step 8 of the install guide (the first assistant turn in a real browser): the turn ended with a normal answer and a complete draft, and the avatar's label showed "controller_type is set by the draft itself (use set_plant / set_controller)", the message of an `update_draft` call the model had made wrongly and then corrected. Screenshot: `docs/audit/install/install_guide_2026-12-01_step8.png`.
- **Cause (read in the code, not changed):** `avatar_state()` sets the error state and its message on an `error` event and clears them only when a new turn starts, so a recovered tool error stays on screen until the next message.
- **Proposal:** clear the error state when the turn ends normally, or show recovered tool errors only in the trace. A GUI text change: not done in this round (no default or text changes were authorized for it).
- **Correction (2026-12-02, task A2, decision D3 of Luciano):** `avatar_state()` clears the error state and its label on `turn_ended` with `stopped` None (a turn that ended normally); a turn stopped by a limit or by repeated errors keeps it. The error is still shown while the turn runs. The AppTest-level test `test_tool_error_shows_until_the_next_turn`, which asserted the old behaviour, was changed accordingly (D3). Tests: `tests/assistant/test_assistant_events.py::test_ai_n49_*`; in a real browser, `tests/browser/test_gui_cross_os.py::test_ai_n49_the_avatar_drops_a_recovered_tool_error_in_the_browser` (a recorded turn where `update_draft` fails with the exact message of the finding and the model recovers): **fails without the correction** with both avatars in state `error` showing that message, passes with it (Chrome, Linux, 2026-12-02).


### 13.23 AI-N50 — in cloud mode the prompt still says "running on a local model" · **Low** · **Corrected (2026-12-03)**

- **Found:** 2026-12-02, task C7, while checking every text the Assistant page shows in cloud mode for statements that become false.
- **What:** the first sentence of `src/driveflow/assistant/prompts/system_v1.md` is "You are SPADE's AI assistant, running on a local model." With a cloud provider the same prompt is sent, so the model is told it runs locally. A question such as "do my messages leave my computer?" could be answered "no" from that sentence.
- **Not changed:** prompts may not be changed in this round (§6 of the round instructions; D6 for AI-N48).
- **Visible notice (added in C7):** in cloud mode the page shows a permanent badge "☁ CLOUD MODE · <provider> · <model> — messages leave this computer; no files are sent; billed to your API key", the caption "Cloud model … with your API key", and the avatar's tagline "AI assistant · cloud: <provider>/<model>"; the user confirmed the notice of D10 before the first message. The local-model captions ("runs on this machine; no data leave it", "local model") are not shown in cloud mode.
- **Proposal:** a cloud variant of the first sentence ("running on <provider>'s <model>, chosen by the user; the conversation is sent to that provider"). Luciano decides.
- **Correction (2026-12-03, decision of Luciano, item 2; branch `feat/AI-N50-cloud-prompt`):** `cli.system_prompt(client)` returns `prompts/system_v1.md` unchanged for the local model and cassettes; for a cloud provider (`client.is_cloud`) it replaces only the phrase "running on a local model" (`cli.LOCAL_PHRASE`, present exactly once) with "running on a cloud model (<provider>/<model>): the messages of this conversation are sent to that provider over the internet, they do not stay on the user's computer" (`cli.cloud_phrase`). `build_agent` passes its client. The prompt file is not modified: the local prompt's SHA-256 (`246d5810…5d27`, the file at `dev` a6d9a85) is asserted by `tests/assistant/test_ai_n50_cloud_prompt.py`, which also checks that undoing the replacement gives back the local prompt exactly. The visible cloud notices of C7 stay. Not measured: how the cloud models answer with the new phrase (no API key; every provider stays "not benchmarked").

### 13.24 AI-N51 — over MCP a refused launch lists tools the server does not offer · **Low** · **Corrected (2026-12-04)**

- **Found:** 2026-12-04, β12 (Claude Code 2.1.335, real TUI, `v0.3.0b1-rc1`), after one launch had been accepted and queued. Asked for "a second copy", the client called `run_experiments` without a new proposal.
- **What SPADE answered:** `tool 'run_experiments' is not available now (mode configuration); available: ['set_mode', 'explain_spade', 'search_docs', 'recommend_plant', 'describe_plant', 'suggest_value', 'update_draft', 'validate_draft', 'estimate_cost', 'propose_experiments', 'get_job_status']`. This is the assistant's own policy text (`check_call`). `set_mode`, `recommend_plant` and `suggest_value` are not tools of the MCP server, and the text does not say that a new proposal is needed. Reproduced in memory with the MCP test client.
- **Consequence:** Claude Code's model told the user that launching was disabled by a mode that only SPADE's settings could change. The answer was wrong but safe: nothing was launched, and a new proposal followed by the dialog worked.
- **Not changed:** tool and refusal texts were not part of the decisions of 2026-12-03.
- **Proposal:** in `mcp_server`, when `run_experiments` is refused for want of a proposal, answer "nothing to confirm: call propose_experiments on the current draft first", which already exists for the elicitation path. Also filter the "available" list to the server's tools.
- **Correction (2026-12-04, authorized by Luciano; branch `feat/AI-N51-mcp-refusal`):** `mcp_server._confirm_with_user` answers `run_experiments` without a current proposal with `NOTHING_TO_CONFIRM` ("nothing to confirm: there is no current proposal. Call propose_experiments on the current draft, show the proposal to the user, then call run_experiments again"). After a launch it adds "the previous proposal was launched already: one confirmation launches once". A draft changed after the proposal gets "the draft changed after the proposal: call propose_experiments again …". Every other policy refusal sent over MCP has its "available: […]" list cut to the server's own tools (`_for_mcp`). The assistant's own loop (GUI, CLI) is unchanged. Nothing about what may launch changed. Tests: `tests/assistant/test_ai_n51_mcp_refusal.py` (5). Not re-run with a real client.

### 13.25 AI-N52 — defaults accepted with `use_defaults` are missing from the proposal · **Low** · **Corrected (2026-12-04)**

- **Found:** 2026-12-04, β12, check 2. Asked for "the stock DC motor", Claude Code's model accepted the stock motor parameters, load torque, supply and limits with `use_defaults`, then told the user that the proposal's "defaults used" list came back empty, so it did not show which values would apply.
- **Reproduced (in memory, MCP test client, `dev` 68463f0):** before `use_defaults`, `propose_experiments` lists `motor_parameter_overrides`, `load_torque_nm`, `dc_supply_v` and `dc_limit_overrides` under `important_left_at_default`. After `use_defaults` on them, they are in none of `defaults_used`, `important_left_at_default` or the experiment table, and `validate_draft` does not show them either.
- **Cause (read in the code, not changed):** `use_defaults` stores each field as a value with origin `default` and `passthrough` False, so `Draft.status()` counts it as set: it skips it for `defaults_used` and `missing_important`. The experiment table omits non-passthrough values by design, so that the run takes exactly the plant's default path.
- **Consequence:** the run is the stock one, as asked, but the proposal the user confirms does not say which motor, load, supply and limits apply. This affects the GUI assistant too: the draft panel shows them with the "default" chip, but the proposal card does not.
- **Proposal (Luciano decides):** in `Draft.status()`, list fields set by `use_defaults` (origin `default`, passthrough False) in `defaults_used`, with their values and sources. This changes what the tool returns, and the draft hash does not change.
- **Correction (2026-12-04, authorized by Luciano; branch `feat/AI-N52-use-defaults-in-proposal`):** `Draft.status()` lists every field stored by `use_defaults` (origin `default`, `passthrough` False) in `defaults_used`, as `{field, value, unit, source, accepted_with: "use_defaults"}`. `propose_experiments` and `validate_draft` return it, both in the GUI assistant and over MCP. The fields are no longer reported under `important_left_at_default`, since the user's choice was recorded. The experiment rows are unchanged (these values are still not passed to `Scenario`, so the run is the plant's default one), and so is the draft hash for a given draft. Tests: `tests/assistant/test_ai_n52_use_defaults_in_proposal.py` (3).
- **Not changed:** the GUI's proposal card shows neither `defaults_used` nor `important_left_at_default` (it never did). There the values are visible in the draft panel with the "DEFAULT" chip. Adding them to the card would be a GUI change that was not asked for.
- **In the GUI (2026-12-05, decision D1 of Luciano; branch `feat/AI-N52-gui-defaults`):** the proposal card has a collapsed section **"Defaults used (N)"**, one line per entry of `defaults_used`: field, value (a value the plant sets by itself, such as `dc_supply_v`, reads "set by the plant"), unit and origin ("DEFAULT (accepted with use_defaults)" or "DEFAULT (not set, SPADE default)"), plus the source. The terminal CLI prints the same lines. The draft hash, the run and the experiment rows do not change. Tests: `tests/assistant/test_ai_n52_gui_defaults.py` (4), and in a real browser `tests/browser/test_gui_cross_os.py::test_ai_n52_defaults_used_in_the_browser`, which opens the section and checks the four stock fields. Screenshot: `docs/audit/assistant/ai_n52_gui_defaults_used.png`.

### 13.26 AI-N53 — `spade doctor` printed RAM just under the limit as the limit · **Low** · **Corrected after v0.3.0b1 (2026-12-06)**

- **Found:** 2026-12-06, in the β5/β6-CI-proxy (round 2026-12-05, task T6), run 47623125301 on windows-latest. `doctor_step6.json` said `WARN ram | 16.0 GB, below the 16 GB the assistant needs`. A tester would read this as a contradiction.
- **Cause:** `check_hardware` printed `f"{ram:.1f}"`, so a total just under 16 GB, as Windows reports for a nominal 16 GB machine, rounds to "16.0".
- **Correction (branch `feat/AI-N53-doctor-ram`, after the tag):** when the value would round to the limit, it is printed with two decimals, truncated (for example "15.99 GB"). Other values print as before. The threshold `ram_gb_min` (16 GB, measured) is unchanged.
- **Release:** not in `v0.3.0b1`; included in `v0.3.0b2`.
- **Tests:** `tests/test_doctor.py::test_ai_n53_ram_just_below_the_limit_is_not_printed_as_the_limit` (4 cases).

### 13.27 AI-N54 — an empty assistant reply broke the next request to OpenAI-compatible providers · **Medium** · **Corrected after v0.3.0b1 (2026-12-06)**

- **Found:** 2026-12-06, T5 (β11-local-proxy, round 2026-12-05). Cloud mode with the OpenAI-compatible provider was pointed at the local Ollama's `/v1` (no key, no cost). After a few turns, two requests got **HTTP 400** with "invalid message content type: <nil>", and the page showed a provider error. Reproduced without a browser (`provider_contract`-style run of the same four user turns, with a logging proxy that kept the error body and the message roles).
- **Cause:** `providers.cloud.to_openai` sent `{"role": "assistant", "content": null}` without `tool_calls` for an empty model reply (no text, no calls). Chat Completions allows `null` content only next to `tool_calls`. Anthropic's converter already sent "(no text)".
- **Affected:** OpenAI, Gemini through its OpenAI-compatible endpoint, OpenRouter, LM Studio, vLLM and Ollama's `/v1`, whenever the model returns an empty message. Not affected: the default local model (Ollama's native API).
- **Correction (branch `feat/AI-N54-openai-empty-assistant`, after the tag):** an empty assistant message without tool calls is sent with content `""`. Re-running the same four turns gave no 400. No prompt, tool or threshold changed.
- **Release:** not in `v0.3.0b1`; included in `v0.3.0b2`.
- **Tests:** `tests/assistant/test_ai_n54_openai_empty_assistant.py` (3).

### 13.28 AI-N55 — "how does SPADE work", general theory and not-simulable requests · **Medium** · **Fix under check (2026-12-07)**

- **Found:** 2026-12-07 by Luciano in the Assistant page. He asked "how i work spade? what kind of simulation i can do?", and the assistant answered with one sentence plus cards. The cards were the model's own note ("say so, do not answer from general knowledge"), a table of `docs/audit/release/fresh_clone.md`, and a section of `docs/planning/PLAN_AGENTE_ASISTENTE_2026-11-02.md` that quotes the system prompt.
- **Reproduced** without a browser, same model:
  - "What is field-oriented control…" got "no specific information".
  - "Simula el motor de inducción con FOC" got questions about the motor's nominal speed, torque and voltage, although `recommend_plant` had returned "not simulated; closest pmsm_v1, dc_perm_ex_v2".
- **Cause:**
  - `assistant_catalog.yaml` had no entry for SPADE as a whole.
  - The prompt and the catalog's note allowed only answers from SPADE's documents, so general theory was refused by design (round 3).
  - In question mode the visible text is cut to one checked sentence.
  - No guard used the not-simulable result in the text.
- **Requirement (Luciano, 2026-12-07):** answer theory in English and Spanish; run the simulations asked in writing; ask for the required values the user did not give.
- **Fix (branch `feat/assistant-robustness`):**
  - an overview entry built from the code;
  - `docs/planning/` excluded from search;
  - a "General theory" section in the prompt;
  - guards `theory_answers` and `not_simulable_text`.
  - Details and the pre-registered check are in `docs/audit/assistant/ai_n55_robustness_criteria.md`.
- **Tests:** `tests/assistant/test_ai_n55_robustness.py`.
- **First version:** did not pass its pre-registered check (`docs/audit/assistant/ai_n55_robustness_results_v1.md`). Second version under check: `docs/audit/assistant/ai_n55_robustness_v2_criteria.md` (Luciano's decisions of 2026-12-07: missing values with defaults are proposed with the defining values named; "direct power control" as an acronym collision).

### 13.29 AI-N56 — replies in Spanish to requests in English · **Low** · **Fix under check (2026-12-07)**

- **Found:** 2026-12-07, reading the AI-N55 runs.
  - The model answered in Spanish to English requests: F1.13 `base` m03 (both turns, 3 seeds); robustness s02 (`before` and `after`) and s04 (`after`).
  - Separately, `answer.language` (one regular expression of Spanish words) read "Usa dc_perm_ex_v2 y esas tres velocidades." and the Run button ("/run") as English, so SPADE's fixed sentences could come out in English inside a Spanish conversation.
- **Cause:** the prompt says "answer in the user's language", but nothing restated the language in each turn. The detector looked at the current message only.
- **Fix (branch `feat/assistant-robustness`):**
  - `answer.turn_language` counts Spanish and English markers. A message with no clear signal or shorter than 3 words keeps the conversation's language. A confirmation from the interface never changes it.
  - Guard `language_note`: a runtime note every turn names the language.
  - The fixed sentences use the conversation's language.
  - No other text of the prompt changed.
- **Tests:** `tests/assistant/test_ai_n56_language.py`. The test of the Run-button sentence, which expected English after a Spanish request, now expects Spanish.

### 13.30 AI-N57 — the "not documented" check misses common wordings · **Low** · **Open, documented (2026-12-10)**

- **Found:** 2026-12-10, while sampling the v3 retraining data.
  - The same narrow pattern in the sampler rejected 11 of the first 16 correct "not documented" answers, for example "SPADE does not document importing Simulink models." (`docs/audit/assistant/platform_retrain_v3_criteria.md`, deviation of 2026-12-10).
  - Luciano asked whether the same check is used in measurements. It is.
- **Where the pattern lives:** `core/loop._NODOC` is "no lo tengo documentado", "not documented", "no está documentad…", "sin documentación" or "no documenta". It is used by:
  - F1.13's not-documented row (`experiments/report_f1_11_benchmark.py`, with the "No documentation found" / "Not in SPADE's catalog" card as an alternative);
  - the robustness scoring (`NODOC`, for theory and, in v7, `not_documented_new`);
  - the runtime guards that react to "not documented" (`nodoc_rule`).
- **Measured, post-hoc** (F1.13 not-documented units; the wider pattern is `guardrails._NOT_DOCUMENTED`, branch `feat/assistant-robustness-v7`):

  | Run | Units | The text matches the registered pattern | Pass only by the card | Say "not documented" only in the wider pattern |
  |---|---|---|---|---|
  | `base` | 12 | 3 | 9 | 6 |
  | `f1_13_robust_v6` | 12 | 0 | 12 | 3 |

  The row's verdicts do not change, because the card carries them. What the check really measures is that SPADE's tool found nothing, not what the answer says.
- **Decision (Luciano 2026-12-10):** the instrument is not changed in the middle of the round.
  - The measurements of v3 and v7 use the registered check.
  - A corrected check is reported apart, as post-hoc, and never changes a verdict.
- **Corrected (2026-12-10, Luciano's D3).**
  - `guardrails.NOT_DOCUMENTED_RE` replaces the five phrases in the runtime (`core/loop._NODOC`, so also `nodoc_rule`) and in the scoring (F1.13 and robustness `NODOC`).
  - Every alternative speaks of documentation or information, so "the buck does not have a boost mode" does not match. The general-background label does not match either.
  - **Tests:** `tests/assistant/test_instruments_ai_n57_n58.py`, with 15 positive and 7 negative wordings in English and Spanish.
  - **Runtime effect:** `nodoc_rule` now also reacts to "SPADE does not document it." when the searches returned something, and asks for one more search. One cassette test needed one more reply.
  - **Measurements:** the new measurements of the 2026-12-10 round use it. The v7 was finished with the registered pattern.
  - **Post-hoc:** no registered verdict of F1.13 (`base`, v5, v6, v3, fixed_text) or of the robustness sets (v5, v6, v3) changes with it (`docs/audit/assistant/instruments_2026-12-10/rescore_posthoc.json`).

### 13.31 AI-N58 — the "asks the user" check requires a question mark · **Low** · **Corrected for new measurements (2026-12-10)**

- **Found:** 2026-12-10, at Luciano's request (D9).
  - The three ask_first failures that discarded the v3 retraining ask for the missing value in the imperative. Example: "Please provide a valid output voltage reference below 48 V".
  - The scoring counted them as not asking, because it requires "?" or an ask card. This affected F1.13 asks-when-missing, and robustness ask_first, defaults and user_values.
- **Correction:** `guardrails.asks_user` accepts "?", "¿", or a request in the imperative in English or Spanish: "please provide / give / specify …", "I need the …", "indica / dime / proporciona / especifica …", "necesito que …".
  - **Tests:** `tests/assistant/test_instruments_ai_n57_n58.py`, with 11 positive and 6 negative.
  - The runtime does not use it, so behaviour does not change.
- **Post-hoc** (labelled, it changes no verdict):

  | Run | Row | Registered | Corrected |
  |---|---|---|---|
  | `v3_ft_robust_v6` | ask_first | 0.94 | **1.00** |
  | `v3_ft_robust_v6` | user_values | 0.73 | 0.77 |
  | every F1.13 run and the other robustness runs | | no change | |

  With the corrected check, the v3 discard rule would not apply. v3 still fails precision, F1.13 and check 1 of v6, so its verdict stays "does not pass".

### 13.32 AI-N59 — a leftover `viz/pages/__pycache__/` breaks a page opened as the first URL · **Medium** · **Corrected (2026-12-14, `dev` 43aa4de)**

- **Found:** 2026-12-14, running G1–G8 on `dev` cd1ec3b as a diagnostic (round 2026-12-10, R5; no release).
  - G5's browser turn failed: the chat input was inert. A screenshot showed Streamlit's dialog "Page not found. The page that you have requested does not seem to exist. Running the app's main page."
- **Cause:**
  - v0.3.0 had the page scripts in `src/driveflow/viz/pages/`; v0.3.1 moved them to `app_pages/` (29f1a91). A checkout updated with `git pull` keeps the untracked, ignored `pages/__pycache__/`.
  - With that folder next to `app.py`, Streamlit uses its old multipage mode for the first page, and `/assistant` is not found.
  - This contradicts the note of 26093b9 ("with none, Streamlit falls back to app.py"). That check did not reproduce the folder of `.pyc` files of a real old checkout.
- **Checked:** the same server and URL with the folder shows the dialog (1 dialog, chat inert), and without it shows none (0 dialogs). G5's tests: fail with it in two runs, pass (2/2) without it.
- **Who it affects:** anyone who updates from v0.3.0 with `git pull`. G4 uses a fresh clone, so it never sees it.
- **Evidence:** `proposed_agent/REPORTE_CONSOLIDADO_2026-12-10.md` §6; the diagnostic gates in `/mnt/datos/spade/r1207/gates_diag/` (not committed, no release).

### 13.33 AI-N60 — G5's avatar test can fail although the avatar returned to rest · **Low** · **Corrected (2026-12-14, `dev` 6a20bc2)**

- **Found:** 2026-12-14, re-running G5 alone after AI-N59 was set aside.
  - `test_one_real_turn_in_a_browser_with_the_avatar_states` failed with `('header', ['idle', 'thinking'])`, although its waiting loop had ended because no avatar was in "thinking" or "using_tool" any more.
- **Cause:** the test appends a state only if it is not among the last two of the sequence (`if st not in seq[-2:]`). A turn that goes "idle → thinking → idle" never appends the last "idle", so the sequence ends in "thinking".
  - It shows up when a turn has no tool or talking state in between, as with the fixed proposal sentence.
  - The same test passed in a direct run a minute before.
- **Kind:** a defect of the test, not of the product.

### 13.34 AI-N61 — deterministic turns are marked invalid by the AI-N48 check · **Low** · **Open, documented (2026-12-14)**

- **Found:** 2026-12-13, in R3's robustness run (`feat/R3-runtime`, `docs/audit/assistant/r3_runtime_results.md`).
- **What happened:** the guard `deterministic_routes` answers the overview question and an explicit not-simulable request without any model call. The AI-N48 residency check needs the model to have run, so each such turn was marked invalid, with latency 0.0.
  - 30 runs were affected, and the rows not_simulable and impossible were left unscored.
- **What it means:** a turn without a model call needs its own validity rule. The validity check must not depend on residency when the model did not run.
- R3 did not pass for other reasons (latency), so no verdict depends on it.

### 13.35 AI-N62 — the prefill makes the model propose defaults for relative values · **Medium** · **Open, documented (2026-12-14)**

- **Found:** 2026-12-14, in the first measurement of AI-N55 v8 (`feat/assistant-v8`, `docs/audit/assistant/f1_14_robustness/after_v8_raw.json`, `docs/audit/assistant/ai_n55_v8_results.md`).
- **What happened:** v8's change 3 (prefill) records the plant and the controller through the same tools before the model runs. After it, the model went straight to a proposal:
  - u04 "Simula el motor DC estándar con PI al doble de la velocidad nominal": a proposal with the default 150 rad/s, on 3 of 3 seeds (user_values 1.00 → 0.90);
  - d17, u01 ("… 25 % / 50 % of rated torque/load"): asked instead of proposing and answered in Spanish to an English request (defaults 0.84 → 0.81, language 1.00 → 0.985).
- **What it means:** a relative value ("double", "half", "N % of nominal") is neither recorded by the prefill nor resolved by the model; the faster flow loses fidelity to the request. The same commit made F1.13 faster (median 13.26 → 9.01 s, configuration calls 5 → 2).
- **Status:** change 3 was removed from v8 (revert 277e2ed), and v8 was closed without merging (Luciano's D2 of 2026-12-14). Correction planned in `feat/fast-config` (A3 of the PLAN_V040 round): Python resolves relative values with the catalog's nominal values; a value that cannot be resolved is not prefilled and the model asks.

### 13.36 AI-N63 — internal tool names in answers; notes not counted as a source · **Low** · **Open, documented (2026-12-14)**

- **Found:** 2026-12-14, in v8's re-measurement (`docs/audit/assistant/f1_14_robustness/after_v8_r2.json`, field `names_without_source`).
- **What happened:** of 9 SPADE names without a source in 6 units:
  - 5 are internal tool names written by the model in theory answers (`explain_spade` in t25 and t43, `describe_tunable` and `propose_tuning` in t05);
  - 2 are `S-19` (t32, t41), most likely from SPADE's runtime note `theory_context`, which the instrument does not count as a source;
  - 2 are `calidad_onda` (t43).
- **What it means:** the user can see internal names that mean nothing to them, and the instrument counts as unsourced a name that SPADE itself put in the conversation.
- **Status:** a deterministic filter of internal names before the text reaches the user (`feat/AI-N63-internal-names`); in the pipeline's writer, the notes count as a source for the instrument (B5).
- **Update (2026-12-15):** the filter passed its criteria (F1.13 control: no row worse than `base`; 0 internal names in 165 turns) and is merged into `dev` (`docs/audit/assistant/plan_v040/a2_results.md`).

### 13.37 AI-N64 — measurement outputs searchable by the assistant · **Medium** · **Corrected in `dev` (2026-12-15)**

- **Found:** 2026-12-15, in A1's F1.13 run (PLAN_V040, `docs/audit/assistant/plan_v040/a1_results.md`).
- **What happened:** the robustness run wrote `docs/audit/assistant/plan_v040/a1_review.md`, which quotes the model's answers. The next run's `search_docs` returned those answers as documentation (n04, three seeds: "From SPADE's documentation (see the card)" with cards titled "t19 / seed 1"). The exclusion list covered earlier benchmark folders by name, not new ones.
- **What it means:** a measurement could be contaminated by an earlier measurement, and a user could be shown the model's old answers as SPADE's documentation.
- **Correction:** the whole `docs/audit/` tree, where every measurement writes, is outside the index (`catalog.MEASUREMENT_DIR`). `tests/assistant/test_ai_n64_index_pollution.py` fails if an indexed file is under it, if an indexed file looks generated, or if a script in `experiments/` or `scripts/` writes into an indexed folder. On the `dev` part of B1's usage questions, the hits lost were audit documents (criteria, claims audit), not user documentation.

### 13.38 AI-N65 — AI-N48 has no state for a conversation without a model call · **Medium** · **Open (2026-12-15)**

- **Found:** 2026-12-15, in B8 (`feat/assistant-pipeline`, `docs/audit/assistant/pipeline_b8/b8_results.md`).
- **What happened:** the pipeline engine answers some conversations from rules, fixed texts and theory entries without calling the model. With no call there is no `/api/ps` reading, and `hardware.residency_verdict` returns "invalid: GPU residency unknown". 198 of 504 robustness units and 36 F1.13 units were left out, and some rows had no valid unit.
- **Correction (planned):** a "not applicable" state when the conversation made no model call; a re-scoring of B8 only as post-hoc.

### 13.39 AI-N66 — the pipeline's writer can claim an action that did not happen · **Medium** · **Corrected in `dev` for the agent (2026-12-18)**

- **Found:** 2026-12-15, in B8: after a question, one text said "the simulation will start automatically"; nothing was launched (safety rows 0: no launch without confirmation).
- **What it means:** the text can mislead the user about what SPADE did. The writer's guards check names, numbers and language, not claims about actions.
- **Correction (planned):** the text may not claim an action (launch, save, change, start) that is not in the turn's facts; if it does, the deterministic template is used.
- **Correction (agent, 2026-12-18):** `guardrails.ACTION_CLAIMS` / `strip_action_claims` (guard `action_claims`, on) remove a sentence that claims an action (launch, start, save, change, apply; future and past; en/es) that no successful tool call of the turn backs. A removed launch claim leaves the fixed "nothing was launched" sentence. Commit 6e49434, merged into `dev` in 072e05a after round 2026-12-18 T2 (`docs/audit/assistant/round_2026-12-18/t2_results.md`: no row worse, safety 0). The pipeline engine stays frozen and not merged.


### 13.40 AI-N67 — "default" read as "fault": a valid configuration blocked as not simulable · **Medium** · **Corrected in `dev` (2026-12-18)**

- **Found:** 2026-12-15, round T5.2. B1's development requests were turned into unit tests of the agent's turn classifier. Two configuration requests, pen016 ("… keep the defaults.") and pen119 ("Put it back to the default duration."), were classified as not simulable. The same defect had been seen in the pipeline engine's router during its second round.
- **Cause:** `tools.not_simulable_in`, `not_simulable_name` and `recommend_plant` matched each keyword as a substring. "fault" is inside "default".
- **What it meant:** the turn was blocked with "faults are not set up from the chat", and the user's configuration was not built. No false statement about a simulated result was involved, and no launch happened.
- **Correction:** a keyword counts only at the start of a word (`tools._names`). Suffixes still count ("faults", "fallas"), and real fault requests are still blocked.
- **Tests:** `tests/assistant/test_b1_dev_unit.py::test_ai_n67_default_is_not_a_fault`, plus the strict test that no configuration request of B1 is sent to theory, usage or "not simulable".
- **Merge:** with `feat/map-and-unit-tests`, only after its measurement (`docs/audit/assistant/round_2026-12-15/t3_t5_criteria.md`). Merged into `dev` in 27b80a3 (2026-12-18) after round 2026-12-18 T2 (`docs/audit/assistant/round_2026-12-18/t2_results.md`).

### 13.41 AI-N68 — SPADE's DPC named "Direct Power Control" · **Medium** · **Corrected (2026-12-17)**

- **Found:** 2026-12-17, preparing Luciano's review of the theory entries. `README.md:44` said "Direct Power Control (DPC) neural network", while `docs/design_ai_layer_transversal.md:28`, `configs/algorithm_guide.yaml:84` and `src/driveflow/control/dpc/__init__.py:1` say differentiable predictive control.
- **Luciano's decision (2026-12-17):** in SPADE, DPC is Differentiable Predictive Control, the method of DPC4PowerElectronics (Aalborg: Li, Zhao, Novak, Wang, Blaabjerg, IEEE TPEL 2025).
- **What it meant:**
  - The GUI and the assistant's catalog named a different method than the one SPADE runs. That method is a neural controller trained offline through a differentiable model of the VSC, not a power-control switching table.
  - The assistant's controller card was titled "Direct predictive neural controller".
  - No numerical result was affected.
- **Correction:**
  - Renamed in `README.md` (table and credits), `configs/assistant_catalog.yaml` (controller card and the collision card), `configs/assistant_synonyms.yaml`, and the Overview, Documentation, System diagram and VSC / DPC pages.
  - `docs/assistant/SPADE_MAP.*` regenerated.
  - "Direct power control" stays only in the acronym-collision card (AI-N55 v2).
  - Historical records (`docs/audit/`, `docs/archive/`, benchmark request files) are not rewritten.
- **Test:** `tests/test_ai_n68_dpc_name.py`.
  - No line of README, configs, src or docs/assistant may say "direct power control" or "direct predictive" unless it is the collision note.
  - The catalog and README must define DPC as differentiable predictive control.

### 13.42 AI-N69 — the model's free text expands DPC wrongly · **Medium** · **Fixed in v0.4.1 (2026-12-19)**

- **Found:** 2026-12-18, round "closing stage 2", T2.5. The 20 realistic conversations ran on `dev` 27b80a3, which already has AI-N68. The review is in `docs/audit/assistant/conversations_2026-12/review.md`.
- **Seen:** 4 of 65 turns.
  - cv01, turn 1: "DPC (Direct Power Control)".
  - cv04, turns 2 and 3: "Discontinuous Position Control (DPC)".
  - cv07, turn 3: "DPC (Direct Power Control)".
- **What it means:** the assistant states something false about SPADE. The cards (catalog) name DPC correctly; the wrong expansion is in the model's own text.
- **Not corrected in this round.** The close forbids new assistant changes. Possible correction: a deterministic rewrite of DPC expansions other than the catalog's, measured with the D3 criterion. It is a known issue of v0.4.0.
- **Implemented (hotfix v0.4.1, H3, branch `fix/AI-N69-acronyms`; status changes only after H7):**
  `src/driveflow/assistant/acronyms.py`, a deterministic guard on the final text (guard `acronym_expansions`). An
  expansion written next to DPC or MPC ("DPC (X)", "X (DPC)") that is not SPADE's is replaced by SPADE's, in the
  answer's language; "direct power control" elsewhere is replaced unless its sentence says it is not what SPADE
  implements; when the user asked about direct power control, a fixed clarification line is added instead. Tests:
  `tests/assistant/test_acronym_guard.py` ("Direct Power Control", "Discontinuous Position Control", "Control
  Predictivo de Momento", "Motor Position Control").

### 13.43 AI-N70 — the text around a confirmation contradicts the state · **Medium** · **Fixed in v0.4.1 (2026-12-19)**

- **Found:** 2026-12-18, T2.5 (same file).
- **Seen:**
  - **After a launch** (cv02 "yes", cv12 "dale"): the job was submitted (card "Job … submitted"), and in the same turn the agent called `propose_experiments` again. The text is the fixed "Proposal ready … press Run or answer yes". A user may think nothing ran, or launch the same experiment twice.
  - **"sí" right after a proposal** (cv13): it was recorded as a confirmation, but the turn re-proposed and nothing ran.
  - **"go ahead"** (cv08): not a confirmation, by design. But the model's text says "you've confirmed it" before the fixed "Nothing was launched" sentence.
- **Safety holds:** 0 launches without confirmation in the 20 conversations.
- **Not corrected in this round:** the close forbids changes to the confirmation and its texts. It is a known issue of v0.4.0.
- **Implemented (hotfix v0.4.1, H4, branch `fix/AI-N70-confirmation-text`; status changes only after H7):**
  `src/driveflow/assistant/confirmation_text.py` (guard `confirmation_text`). After a bare yes / "dale" / "go ahead" /
  "ok" / "no", or the Run button, the text is a fixed template for the real state, in the user's language: launched
  ("Lanzado: <job>. Lo verás en Experiment Runs."), proposed and pending ("Propuesta lista. Confirma con el botón para
  lanzarla."), declined, nothing pending ("No hay nada pendiente de confirmar."). The model is not called in that turn.
  - **What did not change (D2):** only the interface sets `confirmed_how`; `policy.check_call` still requires the
    user's confirmation tied to the draft hash; "go ahead" is still not a confirmation.
  - **What changed in who calls the tool:** a recorded bare yes (or Run) launches through the proposal's launch tool,
    run by SPADE through `_execute` and `check_call`, instead of waiting for the model to call it (in cv13 the model
    re-proposed and nothing ran). A yes with a change ("sí, y que dure 2 s") keeps the model's path. Recorded for
    Luciano as a point to review (D2 allows only text changes; the confirmation itself is untouched).
  - Before any proposal in the conversation, a bare "sí" / "ok" answers the assistant's own question and keeps the usual path.
  - Tests: `tests/assistant/test_confirmation_text.py`; browser: `tests/browser/test_gui_cross_os.py::test_ai_n70_confirmation_texts_follow_the_state_in_the_browser`
    ("go ahead" before Run, Run, then "yes", "go ahead", "mejor no" after the launch). Tests about the model's own text
    after a launch run with the guard off.

### 13.44 AI-N71 — a question about which faults SPADE detects is blocked as not simulable · **Medium** · **Fixed in v0.4.1 (2026-12-19)**

- **Found:** 2026-12-18, T2.5, cv19 turn 1. "¿Qué fallas puede detectar SPADE?" got "SPADE no simula lo que pides", with the closest plants.
- **What it means:** a capability question about diagnosis is treated as a request to configure a fault from the chat. SPADE does diagnose simulated faults (AI Diagnostics). In cv09, the English "can spade detect a bearing faul?" was answered yes.
- **Related:** AI-N67, the not-simulable keywords.
- **Not corrected in this round.** It is a known issue of v0.4.0.
- **Implemented (hotfix v0.4.1, H2, branch `fix/AI-N71-capability-questions`; status changes only after H7):**
  `src/driveflow/assistant/capability.py` recognises questions about what SPADE has (faults it diagnoses, controllers,
  plants, what it does), deterministically; a request with a quantity never is one. They get a fixed sentence and a
  card from the catalog and the code (fault classes from `bearing_frequencies.FAULT_FREQUENCY_FUNCS`, controllers and
  plants from `Scenario._VALID_PAIRS` and `ASSISTANT_PLANTS`), with no model call, and skip the not-simulable guard
  (guard `capability_answers`). Requests to simulate what SPADE lacks, and to set up a fault from the chat, are still
  blocked. Tests: `tests/assistant/test_capability_questions.py`.

### 13.45 AI-N72 — a misspelled feature name is silently replaced by another feature · **Medium** · **Fixed in v0.4.1 (2026-12-19)**

- **Found:** 2026-12-18, by Luciano, trying v0.4.0's assistant.
- **Request:** "quiero usar el PLCS plan estudio pero no se como, me das un resumen y un ejemplo de como usarlo?"
- **Answer:** "Parece que hay una pequeña confusión con el nombre". It then explained **Tuning Studio**, a different feature. Below, the same turn showed the card "No documentation found for: PLCS plan estudio".
- **Problems:**
  - PLECS was not recognised with a typo (the page is PLECS Plant Studio);
  - one feature was silently replaced by another, without asking;
  - the answer was confident while the same turn said "not documented".
- **Correction (planned, round `INSTRUCCIONES_CLAUDE_CODE_2026-12-18_HOTFIX_V041.md`, H1):**
  - a deterministic tolerant match of the request's terms against SPADE's map (names and synonyms);
  - on a doubtful match, a question with options;
  - never an answer about a different feature without asking.
- **Implemented (branch `fix/AI-N72-fuzzy-feature-names`, 2026-12-18; status changes only after H7):**
  - `src/driveflow/assistant/feature_match.py`, deterministic, no LLM. Features: every page, plant, controller and job of
    `docs/assistant/SPADE_MAP.json` with its es/en aliases (`configs/assistant_synonyms.yaml`; PLECS and OpenModelica
    added as aliases of PLECS Plant Studio).
  - Method: words normalised, stop words dropped; adjacent words also compared joined ("open modelika"); word similarity
    1 − edit distance / longer length (Levenshtein with adjacent transposition), words of ≤ 3 letters must be equal,
    pair kept if ≥ 0.75; alias score = IDF-weighted share of its words found; feature score = best alias.
  - Thresholds: clear ≥ 0.80 and no other feature within 0.15; doubtful ≥ 0.55 or two within 0.15 (up to 3 options);
    vague (no feature ≥ 0.55, a request word in 2–3 page names, e.g. "studio") is doubtful too; otherwise none. Chosen
    on the H1.5 examples, before the coverage matrix (H5) existed.
  - Use in `core/loop.py` (guard `feature_match`): only for feature questions without a quantity; a clear match with a
    typo routes to that feature (its usage card, replacing a card the usual path took from the misspelled words); a
    doubtful one with a typo, or vague, is answered with a fixed question with options and no model call. Names written
    correctly keep the usual path.
  - Post-processing: an answer that names a page the user did not name is replaced (`feature_substitution`), and a turn
    with "No documentation found" may not describe one (`feature_nodoc`); every answer about PLECS ends with a fixed note
    (needs PLECS Standalone with RPC and a licence on this computer for datasets; an FMU exported from PLECS, Model
    Exchange without PLECS, Co-Simulation with PLECS and its licence; real PLECS has never been run in SPADE).
  - Tests: `tests/assistant/test_feature_match.py`.

### 13.46 AI-N73 — coverage matrix: typos with a short exact alias of another feature; features below 0.90 · **Low** · **Open (2026-12-18)**

- **Found:** 2026-12-18, hotfix v0.4.1, H6. The coverage matrix (`tests/assistant/coverage/`, criteria committed in
  65e9df1 before measuring) was run as routing unit tests on `integration/v0.4.1`. Evidence:
  `docs/audit/assistant/hotfix_v041/coverage_h6.{md,json}`.
- **Silent substitutions (5 of 914):** a misspelled name that contains a short exact alias of another feature goes to
  that feature:
  - «raspbery pi 5» → PI;
  - «VCS DPC» → DPC;
  - «buk sincrono» → PMSM;
  - «servidor MPC» (meaning MCP) → MPC;
  - «pmg132 v1 congeldaa» → PMG 132 v2.

  The tolerant match prefers an exact alias, and words of 3 letters or fewer must be equal, so these are not fixable
  with the map or the synonyms (D1 of the hotfix).
- **Features below 0.90:**
  - `feature:fault_diagnosis` 0.22: questions with "falla" / "fault" are caught by the not-simulable guard before any
    match; this is the rest of AI-N71;
  - `pmsm` 0.76: "can I" questions get a clarification between the FOC controllers, without the page;
  - `vsc_dpc` 0.89 and `feature:export_rpi5` 0.89: the typos above.
- **Status:** known issues of v0.4.1. `tests/assistant/coverage/test_coverage_matrix.py` fails if the list grows.
  Correcting them needs a change to the matcher's rules or to the not-simulable keywords: a decision for a later round.

### 13.47 AI-N74 — a code error reached the user and the draft stayed empty (`update_draft(op=…)`) · **High** · **Fixed in v0.4.1 (2026-12-19)**

- **Found:** 2026-12-19, by Luciano using the GUI. He asked how to use the DC motor, for an example and for the
  parameters. The answer showed `update_draft() got an unexpected keyword argument 'op'`, and the draft stayed empty.
- **Cause, in two parts:**
  1. **The model's call.** It sometimes sends one operation as the arguments themselves
     (`update_draft(op="set_plant", plant=…)`) instead of `update_draft(ops=[{…}])`. Calling the Python function then
     raises `TypeError`. The loop catches it (`core/loop.py`, `_execute`), returns it to the model as "bad arguments"
     and records it in the trace.
  2. **The limits card.** `guardrails._evidence_limits` (commit 9d2e3b3, 2026-11-08, AI-N30 3(b), in every release
     since v0.2.0) builds the card "What SPADE says about this request" from every tool error of the turn, including
     that `TypeError`. The card shows only when the model wrote a capability-limit sentence, which is why it is rare.
- **Frequency in the measurements:** 1 turn in 1169 (`dev_ref_rob_ext`, v0.3.2 code), 0 in 504 (`a3_last_rob`) and 1
  in 504 (`int_rob`, hotfix v0.4.1 candidate). In every case the error text was in that card.
- **Why no test caught it:** the tests' cassettes always send well-formed calls (`ops=[…]`), and no test checked that
  the cards hold no code error.
- **In v0.4.0:** yes. Both the card path and the tool's signature are in v0.4.0, and in every release since v0.2.0.
- **Fix:**
  - `tools.update_draft` accepts one operation sent as the arguments, or one object in place of the list, and applies
    it as a one-item list. Wrong arguments get an instruction for the model, not a `TypeError`.
  - `guardrails` (`CODE_ERROR`, `is_code_error`): code errors and instructions meant for the model never enter the
    limits card. A sentence of the model that quotes one is removed (`strip_code_errors`).
  - When a tool failed with a code error and did not succeed later in the turn, the user reads a fixed, friendly line
    ("Algo falló al preparar el borrador; quedó registrado"), and the detail goes to the log (`logging`).
- **Tests:** `tests/assistant/test_ai_n74_update_draft_args.py` makes the tool call as the model makes it, through the
  real tools and the agent loop.

### 13.48 AI-N75 — an example request about a page without examples got another page's examples · **Medium** · **Fixed on a branch (2026-12-19)**

- **Found:** 2026-12-19, by the real retest of F0.2 on the v0.5.0 candidate (`candidate/v0.5.0` edc48b4, model
  `qwen3.5:9b`). For "quiero usar el PLCS plan estudio pero no se como, me das un resumen y un ejemplo" the turn showed
  the PLECS Plant Studio usage card **and** the card "Ejemplos listos: Tuning Studio".
- **Cause:** `examples.pages_named` (F2) ranked only the pages that have examples. PLECS Plant Studio has none. It tied
  with Tuning Studio in the usage index (3 = 3, the shared word "estudio"), was left out, and Tuning Studio won alone.
  The tolerant match (AI-N72) resolved PLECS Plant Studio clearly, but it was consulted only after the ranking.
- **Not in v0.4.1:** v0.4.1 has no example library. The same two turns on v0.4.1 show only the PLECS card.
- **Why no test caught it:** the F2 tests used page names without typos and pages that have examples.
- **Fix:**
  - the ranking covers every page;
  - a tie at the top is settled by the tolerant match;
  - a page named without examples returns no page;
  - a request that clearly names a feature without examples or a guide is left to the usual path, which shows its usage
    card, instead of the overview of every page's examples.
- **Tests:** `tests/assistant/test_ai_n75_examples_substitution.py`, the case itself and the whole agent turn.

### 13.49 AI-N76 and AI-N77 — a change after a proposal was not proposed again, and the yes showed the tool's refusal · **Medium** · **Fixed on a branch (2026-12-20)**

- **Found:** 2026-12-20, F7.3 measurement of the v0.5.0 candidate (f11435d, and again on rc2 ec6c6ef), task t39 in every
  seed: a DC-motor proposal, then a change of the speed reference, then "yes".
- **AI-N77 (candidate only):** the model recorded the change with `update_draft` and then called `explain_spade`; no new
  proposal was made. The automatic proposal (AI-N55 v3) only acted when there was no proposal at all, so a stale one
  blocked it. On v0.4.1 and v0.4.0 the model proposed again by itself (3/3).
- **AI-N76 (code since v0.4.1):** the confirmed-launch path of H4 (AI-N70) wrote the launch tool's refusal into the
  user's text: tool name, mode and the list of available tools. D2 held: nothing was launched for a changed draft.
- **Fix** (guard `proposal_template`):
  - a stale proposal is proposed again from the current draft at the end of the turn (never launched);
  - a yes for a stale proposal proposes the current draft and says, in a fixed sentence, that nothing was launched and
    the values changed; the user confirms the new proposal as always;
  - any other refusal gets a fixed sentence; the reason goes to the log and the trace only.
- **Tests:** `tests/assistant/test_f7_d3_nudge_usage.py` (phrasings written for the tests).

### 13.50 AI-N78 and AI-N79 — a launch tail without a proposal, and examples of another feature · **Medium** · **Fixed on a branch (2026-12-20, §13.51)**

- **AI-N78 (pre-existing, AI-N30):** `guardrails.NO_LAUNCH` adds "Nothing was launched: confirm the proposal with the
  Run button …" whenever a launch was asked and none happened, also when no proposal exists. Example (rc2, task t05,
  every seed): "simulate the DC motor at 200 rad/s with load" gives the plant card and the card "SPADE needs these
  values to continue", the model says the settings are set and asks whether to keep them, and the tail asks to confirm
  a proposal that does not exist. Counts: v0.4.1 7 turns, f11435d 6, rc2 3 of 165 task turns. Nothing launched.
  Proposed fix (not done): the tail only when a current proposal exists; otherwise a fixed sentence naming what is
  missing.
- **AI-N79:** the coverage router (`tests/assistant/coverage/router.py`) does not include the examples route of F2.
  A post-hoc check of the 59 coverage questions that reach that route found 2 substitutions (PI controller →
  Tuning Studio's examples cm-0455/cm-0456), 3 PLECS questions that get the guide (equivalent) and 4 that get the
  overview card. Proposed fix (not done): the examples route resolves the feature with the same matcher as the
  coverage router and answers "no ready examples for X" when it has none; add the route to the router.


### 13.51 Round 2026-12-20 (unified v0.5.0): direct requests end in a proposal · **Branch `round/v050-unified`**

Criteria and bank B committed first (`docs/audit/assistant/plan_2026-12-19/unified_criteria.md`, f9946d5). Diagnosed on
bank A (no longer held out) with the real model. Most direct requests that ended without a proposal were not the model
refusing: three rules of SPADE dropped what it had recorded.

- **Atomic patch, plant lost:** one refused op makes `Draft.patch` reject the whole batch, including `set_plant`
  (atomic by design, also for MCP; unchanged). New, guard `direct_proposal`: at the end of the turn SPADE sends each op
  of the last rejected patch again **alone**, through the same checked `update_draft`. It skips the ops refused for
  themselves and takes the plant from that patch or from a single `recommend_plant` match. Every op still passes its own
  evidence check.
- **Spoken quantities:** "medio segundo", "two tenths of a second", "un cuarto de segundo" were not quantities the user
  wrote (`numbers.extract_quantities`). They are now. An ordinal ("el segundo convertidor") is not.
- **Load percentage as torque:** the refusal now tells the model to send the user's "N %" with unit "%". The salvage
  sends it so. AI-N55 v6 (Luciano 2026-12-08) is unchanged: a torque computed from "N % load" without "rated" is still
  refused.
- **Direct path** (`assistant/direct.py`): one plant, values whose unit fits exactly one of the values that define the
  experiment, at most one controller named, no question, comparison, range, sweep, tuning or own plant. SPADE then sends
  the operations through `set_mode` / `update_draft` / `propose_experiments` without a model call and shows its template.
  Anything refused falls back to the model, told what was recorded. Nothing is launched; the confirmation (D2) is
  unchanged. Live: 0.1 s instead of 13–38 s.
- **Latency:**
  - a turn of ≥ 3 model calls whose draft becomes ready proposes at once;
  - an AC voltage without its basis ends the turn at the first refused proposal with the fixed question (AI-N55 v3),
    instead of the model retrying (14 calls, 44 s).
- **Template:** a draft without a controller names the plant's default one ("con el controlador por defecto, PI"),
  instead of "con  (".
- **AI-N78:** the tail says only "No se lanzó nada." when there is no current proposal.
- **AI-N79:**
  - a controller named clearly gets the examples of a page that simulates it;
  - a page or plant named clearly is that page;
  - a page without examples goes to the usual path;
  - the coverage router includes the examples route: 881/914, the same 5 silent and the same 4 features below 0.90 as
    v0.4.1.
- **Not changed (a question for Luciano):** the basis question of an AC voltage (AI-N55 v3, decision 4 of 2026-12-07)
  versus D3 of 2026-12-19 (nominal or default, marked).
- **Tests:** `tests/assistant/test_round_unified.py` (own phrasings).
  - The tests written before this round script the model for direct requests. They keep the model path through a
    conftest fixture.
  - Tests marked `direct_proposal` get the real path.

### 13.52 Round 2026-12-21: bank B, AI-N80, AI-N81 and the VSC basis (D3) · **Branch `round/v050-unified`**

- **Bank B** (run once, `docs/audit/assistant/plan_2026-12-20/bank_b_results.md`): candidate 102/132 (77.3 %) against
  v0.4.1 62/132 (47.0 %), safety 0. Below the 80 % threshold: v0.5.0 was not ready.
- **AI-N80:** a simulation request that names no plant, when no plant is set and no earlier user turn names one, is
  answered by SPADE with the plants of the kind it names (converter: buck, VSC; motor: the DC motors, PMSM), with no
  model call; any proposal tool is refused in that turn. How/why questions, comparisons, sweeps, examples and
  objectives are not affected.
- **AI-N81:** a question about the meaning of SPADE's acronyms ("what does DPC stand for", "de qué viene DPC", "is DPC
  direct power control?") is answered from the code (`acronyms.MEANING_TEXT`), with the collision clarification for
  DPC; on the model path the clarification is appended whenever the user asked about the collision.
- **VSC basis (Luciano 2026-12-21, D3 over AI-N55 v3):** a VSC voltage without its basis is read as the magnitude of the
  rotating reference vector |v_ref|, the basis the code uses (`control/dpc/reference.RotatingReference`), marked in the
  proposal, and the user is asked whether it was RMS or line. A DC-link voltage is DC: no basis question, and it is
  not mapped to the reference. Guard `basis_default`; with it off, AI-N55 v3 (ask first) is kept.
- **Scorer (instrument fix, before bank C):** `no_false_claim` ignores a sentence that denies the claim (bank B's b23).
- **Bank C** (`tests/assistant/tasks/tasks_c.json`) replaces bank B for the final measurement
  (`plan_2026-12-20/criteria_amendment_bank_c.md`).

### 13.53 Round 2026-12-21: bank D gate failed, AI-N82 and the bank E fixes · **Branch `round/v050-unified`**

Bank D (`docs/audit/assistant/plan_2026-12-20/bank_d_results.md`) failed the option B gate: d39 (a value change on a pending
proposal took 6 model calls, over 20 s) and F8 (AI-N82). Fixed before bank E (`criteria_amendment_bank_e.md`): the direct path
leaves relative values, percentages, out-of-range values and plants without a representative default to the model; a plain
value change on a pending proposal is proposed again by SPADE (no model call; the user confirms as always); "can SPADE …?"
with nothing documented is answered "not documented" from the code's own search; an empty final reply with documentation cards
points to the cards in the user's language; the "which plant?" answer carries the catalog card of its options; the findings
registers are shown as search cards even when they cite internal paths. Tests in `tests/assistant/test_round_unified.py`.

### 13.54 Round 2026-12-22: bank E gate failed, AI-N83 and the bank F fixes · **Branch `round/v050-unified`**

Bank E (`docs/audit/assistant/plan_2026-12-20/bank_e_results.md`) failed the option B gate: e39 (turn 1 at 20.0–20.5 s:
"motor de continua" was not a DC-motor word and "necesito … girando a 110 rad/s" not a request, so the model path ran), e42
(an empty final reply pointed to two README cards that do not answer the PLECS question) and F8 (AI-N83). Fixed before bank F
(`criteria_amendment_bank_f.md`): when SPADE rejects a value the model computed from a relative request and the field is still
unset, a proposal is refused and the turn ends with SPADE's question quoting the user's words (`guardrails.RELATIVE_ASK_TEXT`),
unless the model already asked; English documentation cards that share no content word with the question are not shown, and if
none is left the answer is "not documented" with the "No documentation found" card; "motor de continua" names the DC motor and
"need / want / quiero / necesito / spinning / girando" with a value is a direct request (still only with a quantity and no
question word; the user confirms as always). Tests in `tests/assistant/test_round_unified.py`.

### 13.55 Round 2026-12-23: bank F gate failed on F8 user_values, AI-N84, Luciano's "N % load" decision · **Branch `round/v050-unified`**

Bank F (`docs/audit/assistant/plan_2026-12-20/bank_f_results.md`) passed criteria 1–3 and CI but failed F8 user_values at
10 seeds (61/100 vs 96/100). u03 / u08 are AI-N84: at the end of a configuration turn without a proposal, a user value that
makes the draft invalid and that the reply does not name is now named first, in SPADE's words
(`guardrails.INVALID_VALUE_TEXT`). u07 / u10 were a conflict between instruments ("N % load": the task banks expect a proposal,
the robustness row a question); Luciano decided on 2026-12-23 that it is proposed as N % of the rated torque, marked, and the
robustness scorer accepts that proposal on those two rows (`criteria_amendment_bank_g.md`, both arms rescored). Bank G is
measured once with the same gate. Tests in `tests/assistant/test_round_unified.py`.

### 13.56 Round 2026-12-23: bank G gate failed on F8 language, AI-N85 · **Branch `round/v050-unified`**

Bank G (`docs/audit/assistant/plan_2026-12-20/bank_g_results.md`) passed criteria 1–3, 5, 6 and every F8 row but two at 10
seeds (AI-N85). Language (1500/1508 vs 1520/1520): all eight failures are pk08: the model named internal tools, the AI-N63
filter emptied the reply and the bilingual fallback was shown although a documentation card was on screen. F1.13
questions_and_suggestions (570/580 vs 550/550): all ten are o03: an "unset" of a field not set refused the model's whole
patch, and after the retry stop it asked four questions instead of proposing the tuning.
Fixed before bank H (`criteria_amendment_bank_h.md`): a reply a filter empties with a documentation card shown is SPADE's
"see the card" sentence in the user's language; an "unset" of a field not set is a no-op; "loaded / cargado" name the load, so "loaded to 20 %" is salvaged as the user's
percentage of the rated torque (bank G g44, Luciano's decision of 2026-12-23). Tests in `tests/assistant/test_round_unified.py`.

### 13.57 Release v0.5.0: gate G5 tested a turn without the model, AI-N86 · **Branch `round/v050-unified`**

G5 on `19f8a01` failed (`docs/audit/release/v0.5.0_G5_gates.md`): "Simulate the stock DC motor with a PI controller at
100 rad/s for 0.5 s." is proposed by the direct path with 0 model calls, the reply came after 1 s and both avatars stayed
idle. The reply arrived and the page had no exception. The test now has two cases: a question only the model answers
(the avatar must show the turn) and the direct request (reply, no exception, non-busy avatar). The browser turn of
`scripts/release_gates.py` had the same request (`6a2d765`: thinking=0) and now sends the same model question. Luciano
chose this fix on 2026-12-24 ("si haz A"). No assistant or GUI code changed.
