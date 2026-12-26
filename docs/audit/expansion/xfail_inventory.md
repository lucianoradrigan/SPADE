# xfail inventory (T4, round 2026-10-22; updated in T8: 6 xfails after T6; B1 added 7–8, R2.1 added 9)

- **Commands:**
  - `grep -rn "xfail" tests conftest.py pyproject.toml`
  - `pytest -rx -q`: the full suite on `bca4396` gives 1131 passed and 5 xfailed (`round_2026-10-22_baseline.txt`).
- **Guard:** `tests/test_xfail_inventory.py` fails if any xfail lacks `strict=True` or a finding ID (`AI-N…` / `S-…`) in its reason. It also fails if the cited ID is not defined in `docs/AI_TECHNICAL_AUDIT.md` or `docs/SIMULATION_STABILITY_REPORT.md`.

| # | Test | Strict | Finding | What it asserts (the property SPADE does not have yet) | Status of the defect |
|---|---|---|---|---|---|
| 1 | `tests/test_findings_e10.py::test_ai_n15_pinn_capacitance_unbiased_with_noise` | yes | AI-N15 | PINN capacitance estimate unbiased at 1–5 % noise | Open (−1.3 % to −9.1 % mean error) |
| 2 | `tests/test_findings_e10.py::test_ai_n16_pinn_interval_has_nominal_coverage` | yes | AI-N16 | PINN 5–95 % bootstrap interval covers the truth ≥ 90 % | Open (52–78 %) |
| 3 | `tests/test_findings_e14.py::test_ai_n18_gui_detector_flags_most_faulted_windows` | yes | AI-N18 | run01 residual detector flags ≥ 90 % of faulted windows | Cause addressed in run02, not adopted (AI-N21); run01 still fails |
| 4 | `tests/test_findings_e14.py::test_ai_n20_edge_detectors_usable` | yes | AI-N20 | Distilled RPi5/ESP32 residual detectors usable | Open |
| 5 | `tests/test_findings_e14.py::test_ai_n21_gated_detector_meets_the_false_alarm_criterion` | yes | AI-N21 | Gated (run02) residual detector ≤ 1 % false alarms at 100 % noise | Not fixed: superseded by AI-N22 (E14 closed, negative) |
| 6 | `tests/test_findings_e14.py::test_ai_n22_noise_aware_detector_meets_the_false_alarm_criterion` | yes | AI-N22 | Noise-aware (T6) detector meets criterion 3 | Closed as a negative result; added in T6 |
| 7–8 | `tests/fmu/test_om_fmus.py::test_switching_fmus_simulate_10_ms_at_the_pwm_period[BuckSwitching, DcMotorSwitching]` | yes | S-15 | OpenModelica switching FMUs simulate 10 ms at the PWM period | Open; added in B1 (round PLECS/OM, 2026-10-24). Skipped when the FMUs are not built. The outcome depends on the build, so an XPASS on another build fails the suite on purpose |
| 9 | `tests/test_r2_dc_plant_integration.py::test_s17_euler_substeps_evaluate_inside_the_step` | yes | S-17 | `EulerSolver(nsteps > 1)` evaluates the right-hand side inside the step it integrates | Open; added in R2.1 (round PLECS/OM, 2026-10-25). Fixing the solver needs the user's confirmation |
| 10–11 | `tests/simulation/test_physics_invariants.py::test_i1_energy_balance_at_start_up[dc_pmg132_v1]`, `::test_i3_no_energy_created_when_braking_at_light_load[dc_pmg132_v1]` | yes | S-21 | Energy balance within 2 % at start-up; no speed above 1.02 × reference and no current below −1 A when braking at light load | Open in the frozen v1 plants (corrected in v2); added in B3 (2026-11-16). The v2 plants pass the same tests |

- **Non-compliant xfails:** none. No finding had to be assigned or created, and no xfail was converted to a normal test: none of the five defects is fixed.
- **Other skip mechanisms:** none. There are no `pytest.xfail()` calls inside tests and no conftest-level xfail.
- **Converted to a normal test:** number 12, `tests/twin/test_s26_shared_rhs_array.py` (S-26), fixed on 2026-12-26. There are 11 xfails left.
