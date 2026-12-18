# Coverage matrix, H6 (hotfix v0.4.1)

Round `INSTRUCCIONES_CLAUDE_CODE_2026-12-18_HOTFIX_V041.md`, task H6.

- **Matrix:** `tests/assistant/coverage/` (914 questions, 50 features plus questions about what SPADE lacks). It was
  committed in 65e9df1 with its criteria, before any measurement.
- **Routing:** run without the model (`router.py`), on `integration/v0.4.1` (`dev` + H1–H5).
- **Iterations:** only map, synonyms and catalog cards were changed (D1); iterations used only questions outside the
  sample of 60 and outside `near_sample`.
- **Everything is simulated;** this measures routing, not the model's answers (that is H7).

**Command:** the same routing and judging as `tests/assistant/coverage/test_coverage_matrix.py` (CI), with per-feature
output. Numbers: `coverage_h6.json`.

## Summary

| Run | Correct routing or clarification | Silent substitutions | Features below 0.90 (of 51) |
|---|---|---|---|
| r0: before H6 (H1–H4 applied) | 721/914 (78.9%) | 36 | 38 |
| r1: features without a page enter the map; synonyms | 856/914 (93.7%) | 19 | 13 |
| r2: more descriptive synonyms | 879/914 (96.2%) | 7 | 5 |
| r3: final | 881/914 (96.4%) | 5 | 4 |

**Criterion:** ≥ 0.90 per feature and 0 silent substitutions. Not met in full. Two causes are left, and both would need
code, not the map (D1):

- **Silent substitutions (5, AI-N73):** a misspelled name that contains a short exact alias of another feature goes
  to that feature. The tolerant match prefers an exact alias, and words of 3 letters or fewer must be equal:
  - «raspbery pi 5» → PI;
  - «VCS DPC» → DPC;
  - «buk sincrono» → PMSM;
  - «servidor MPC» (meaning MCP) → MPC;
  - «pmg132 v1 congeldaa» → PMG 132 v2.
- **Features below 0.90 (4):**
  - `feature:fault_diagnosis` 0.22: questions with "falla" / "fault" are caught by the not-simulable guard before
    any match (the rest of AI-N71);
  - `pmsm` 0.76: "can I" questions get a clarification between the FOC controllers without the page;
  - `vsc_dpc` 0.89 and `feature:export_rpi5` 0.89: the typos above.

  These are the known issues of v0.4.1.

## What was fixed (map, synonyms, cards)

- **New catalog entries:** 11 entries of kind `feature`:
  - PLECS and OpenModelica FMU;
  - fault diagnosis;
  - ESP32, RPi5 and C2000 export;
  - cloud mode, MCP, `spade doctor`, `spade gui`;
  - Gymnasium environments.

  Their facts come from the code and from `docs/VALIDATION_SUMMARY.md`. `spade_map.py` adds them to the map as kind
  `feature`.
- **Synonyms:**
  - names in `es` / `en`;
  - descriptive phrases in a new `match` list. The tolerant match reads it; it stays out of `SPADE_MAP.md`, which
    stays under its 20 000-character limit (19 958).
- **H1:** `feature_match.py` reads the `match` list, and became faster (a length bound and caches). Its results are
  the same; the routing of the 914 questions is identical before and after.

## Per feature (r0 → final)

| Feature | r0 | Final | Silent |
|---|---|---|---|
| `feature:fault_diagnosis` | 2/18 (0.11) | 4/18 (0.22) | 0 → 0 |
| `pmsm` | 13/17 (0.77) | 13/17 (0.77) | 0 → 0 |
| `feature:export_rpi5` | 14/18 (0.78) | 16/18 (0.89) | 1 → 1 |
| `vsc_dpc` | 15/18 (0.83) | 16/18 (0.89) | 1 → 1 |
| `dcdc_converters` | 12/16 (0.75) | 15/16 (0.94) | 0 → 0 |
| `dc_motor` | 16/17 (0.94) | 16/17 (0.94) | 0 → 0 |
| `feature:mcp` | 2/18 (0.11) | 17/18 (0.94) | 1 → 1 |
| `feature:spade_gui` | 0/18 (0.00) | 17/18 (0.94) | 2 → 0 |
| `job_classifier_training` | 15/18 (0.83) | 17/18 (0.94) | 0 → 0 |
| `job_selftest` | 13/18 (0.72) | 17/18 (0.94) | 0 → 0 |
| `job_surrogate_fit` | 14/18 (0.78) | 17/18 (0.94) | 2 → 0 |
| `overview` | 14/18 (0.78) | 17/18 (0.94) | 2 → 0 |
| `plant_buck_v1` | 17/18 (0.94) | 17/18 (0.94) | 1 → 1 |
| `plant_dc_pmg132_v1` | 14/18 (0.78) | 17/18 (0.94) | 4 → 1 |
| `none` | 20/20 (1.00) | 19/20 (0.95) | 0 → 0 |
| `ai_diagnostics` | 14/18 (0.78) | 18/18 (1.00) | 0 → 0 |
| `alert_history` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `algorithm_guide` | 13/17 (0.77) | 17/17 (1.00) | 3 → 0 |
| `assistant` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `controller_DPC` | 15/18 (0.83) | 18/18 (1.00) | 1 → 0 |
| `controller_FOC_MTPA` | 18/18 (1.00) | 18/18 (1.00) | 0 → 0 |
| `controller_FOC_naive` | 15/18 (0.83) | 18/18 (1.00) | 0 → 0 |
| `controller_MPC` | 14/18 (0.78) | 18/18 (1.00) | 2 → 0 |
| `controller_PI` | 18/18 (1.00) | 18/18 (1.00) | 0 → 0 |
| `documentation` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `edge_deployment` | 14/18 (0.78) | 18/18 (1.00) | 2 → 0 |
| `experiment_runs` | 18/18 (1.00) | 18/18 (1.00) | 0 → 0 |
| `feature:assistant_cloud` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `feature:export_c2000` | 13/18 (0.72) | 18/18 (1.00) | 0 → 0 |
| `feature:export_esp32` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `feature:gym_envs` | 6/18 (0.33) | 18/18 (1.00) | 6 → 0 |
| `feature:openmodelica_fmu` | 17/18 (0.94) | 18/18 (1.00) | 0 → 0 |
| `feature:plecs` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `feature:spade_doctor` | 0/18 (0.00) | 18/18 (1.00) | 0 → 0 |
| `job_controller_tuning` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `job_fmu_fetch` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `job_fmu_verification` | 17/18 (0.94) | 18/18 (1.00) | 0 → 0 |
| `job_plecs_sweep` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `job_rl_training` | 17/18 (0.94) | 18/18 (1.00) | 0 → 0 |
| `job_scenario_sweep` | 14/18 (0.78) | 18/18 (1.00) | 1 → 0 |
| `model_registry` | 18/18 (1.00) | 18/18 (1.00) | 0 → 0 |
| `monitoring` | 14/18 (0.78) | 18/18 (1.00) | 1 → 0 |
| `plant_dc_perm_ex_v1` | 18/18 (1.00) | 18/18 (1.00) | 0 → 0 |
| `plant_dc_perm_ex_v2` | 17/17 (1.00) | 17/17 (1.00) | 0 → 0 |
| `plant_dc_pmg132_v2` | 16/18 (0.89) | 18/18 (1.00) | 0 → 0 |
| `plant_pmsm_v1` | 18/18 (1.00) | 18/18 (1.00) | 0 → 0 |
| `plant_vsc_dpc_v1` | 15/18 (0.83) | 18/18 (1.00) | 0 → 0 |
| `plecs_plant_studio` | 14/18 (0.78) | 18/18 (1.00) | 1 → 0 |
| `rl_lab` | 14/18 (0.78) | 18/18 (1.00) | 2 → 0 |
| `transfer_learning` | 15/18 (0.83) | 18/18 (1.00) | 1 → 0 |
| `tuning_studio` | 14/18 (0.78) | 18/18 (1.00) | 2 → 0 |
