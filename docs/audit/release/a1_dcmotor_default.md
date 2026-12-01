# A1 (round 2026-12-01): DC Motor page default speed 300 → 150 rad/s

Decision D2 (Luciano, 2026-12-01). **Everything is simulated** (plant `dc_perm_ex_v2`, the page's default plant).

## What changed

- `src/driveflow/viz/views/dc_motor.py`: the "Speed setpoint ω_ref" slider of the single-simulation tab defaults to `DC_DEFAULT_OMEGA_REF = 150.0` rad/s (was 300.0, GEM's nominal speed). The slider range (10–350 rad/s) is not limited. The help text says why.
- **Not changed:** `Scenario.omega_ref_rad_s` (already 150.0), `datagen/`, the data scripts, the "Advanced flow" segment builder (it shows no prediction), any threshold or envelope.
- Existing tests changed: **one**, only to keep its pinned value: `tests/test_ai_n40_speed_grid_notice.py::test_dc_motor_ai_card_shows_the_notice_at_the_default_speed` now sets the slider to 300.0 explicitly (it checks the above-grid notice; it relied on the old default). No assertion and no threshold changed.
- New test: `tests/test_a1_default_pages_diagnose.py` (4 tests). Every page that shows a prediction shows one with its own defaults: DC Motor (AI card), AI Diagnostics (already 150 rad/s since v0.2.2) and Monitoring (classifier-confidence monitor; it has no speed control and uses `Scenario`'s 150 rad/s).

## Before / after (real Chrome, Playwright, default values, one click on the page's run button)

| Page | Before (`dev` `af02eed`) | After (`feat/A1-dcmotor-default-150`) |
|---|---|---|
| DC Motor, AI card | **"no diagnosis"** + "Outside the trained range (40–220 rad/s): no diagnosis" (300 rad/s) | **"normal", p = 1.00** (150 rad/s, `pc_server_5class_w2048/2026-11-10_run01`) |
| AI Diagnostics | prediction (150 rad/s since v0.2.2) | prediction (unchanged) |
| Monitoring | classifier output (150 rad/s) | classifier output (unchanged) |

Screenshots: `docs/screenshots/a1_dcmotor_default/{before,after}_{dc_motor,ai_diagnostics,monitoring}_default.png`.

## Commands

- Captures: `PYTHONPATH=src:. streamlit run src/driveflow/viz/app.py --server.headless true --server.port 8767 --server.fileWatcherType none`, then `/mnt/datos/spade/fresh_dev/.venv/bin/python -I /mnt/datos/spade/r1201/a1/shots.py http://localhost:8767 <out> {before|after}` (script outside git; machine-readable result in `a1_dcmotor_default.json`).
- Tests on the branch: `PYTHONPATH=src:. python -m pytest -q tests/test_a1_default_pages_diagnose.py tests/test_ai_n40_speed_grid_notice.py` → 15 passed. Every test that touches the DC Motor page (40 files, `-m "not slow"`, before the pinned-value change): 514 passed, 1 failed (the pinned-default test above, fixed as described), 2 xfailed (`/mnt/datos/spade/r1201/a1/dc_tests.txt`).
