# v0.2.3: release gates

Commit `1d33493` on `dev`, 2026-12-01T17:47:35-03:00 → 2026-12-01T18:17:08-03:00 (linux, Python 3.12.13). **All SPADE results are simulated.** Written by `scripts/release_gates.py`; raw: `v0.2.3_gates.json`.

| Gate | Status | Result | Command |
|---|---|---|---|
| G1 | **pass** | 2170 passed, 1 skipped, 11 xfailed, 521 warnings in 1608.90s (0:26:48) | `-m pytest -q -p no:cacheprovider -rx` |
| G2 | **pass** | 2026-12-01 18:14:32.015 Thread 'MainThread': missing ScriptRunContext! This warning can be ignored when running in bare mode. | `scripts/smoke_test.py --launch` |
| G3 | **manual** | no completed tests.yml run for 1d33493 yet (push, then re-run --only G3) | `gh run list --workflow tests.yml --commit 1d3349351e63459816f471aa8084eeb64f131b97 --limit 5 --json databaseId,status,conclusion` |
| G4 | **pass** | commit 1d33493: smoke ok; 18/18 pages without exception | `fresh clone; smoke --launch; every page in Chrome (Playwright)` |
| G5 | **pass** | LLM tests: 1 passed, 2181 deselected in 3.29s; browser turn: messages=3 after 19 s | `-m pytest -q -p no:cacheprovider --run-llm -m llm tests/ + one real turn in Chrome (Playwright)` |
| G6 | **fail** | sweep failed: FileNotFoundError: AppTest script not found at /mnt/datos/spade/r1201/a3/work/src/driveflow/viz/app.py. Relative paths are resolved against the file that calls AppTest.from_file(). | `AppTest sweep` |
| G7 | **pass** | unchanged since v0.2.2 | `git diff --stat v0.2.2 1d3349351e63459816f471aa8084eeb64f131b97 -- tests/test_datagen.py tests/test_scml_system_regression.py tests/test_patch3_regression.py te` |
| G8 | **pass** | none outside the documented files | `git grep -l /home/ 1d3349351e63459816f471aa8084eeb64f131b97 -- *.py *.yaml *.toml *.sh` |

Verdict: **not all gates pass** (a 'manual' gate is not a pass).
