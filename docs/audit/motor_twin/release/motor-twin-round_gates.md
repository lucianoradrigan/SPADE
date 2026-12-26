# motor-twin-round: release gates

Commit `097e667` on `round/v060-motor-twin`, 2026-12-26T16:41:42-03:00 → 2026-12-26T16:41:49-03:00 (linux, Python 3.12.13). **All SPADE results are simulated.** Written by `scripts/release_gates.py`; raw: `motor-twin-round_gates.json`.

| Gate | Status | Result | Command |
|---|---|---|---|
| G2 | **pass** | 2026-12-26 16:41:45.426 Thread 'MainThread': missing ScriptRunContext! This warning can be ignored when running in bare mode. | `scripts/smoke_test.py --launch` |
| G7 | **pass** | unchanged since v0.5.1 | `git diff --stat v0.5.1 097e66771e610502cf8bc89d73edf71ad665fc63 -- tests/test_datagen.py tests/test_scml_system_regression.py tests/test_patch3_regression.py te` |
| G8 | **pass** | none outside the documented files | `git grep -l /home/ 097e66771e610502cf8bc89d73edf71ad665fc63 -- *.py *.yaml *.toml *.sh` |

Verdict: **not all gates pass** (a 'manual' gate is not a pass).
