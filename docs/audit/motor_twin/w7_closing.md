# W7: criteria of the test bench with the final engine

**SIMULATED.** Command: `python -m experiments.motor_twin.w7_closing` · code at `5c6f0f9` · data: [`w7_closing.json`](w7_closing.json)

| Criterion | Result | Evidence | Code | Measured (UTC) |
|---|---|---|---|---|
| K1 | **pass** | [`w1_engine.md`](w1_engine.md) | `983da37` | 2026-12-27 17:06 |
| K2 | **pass** | [`w3_browser.md`](w3_browser.md) | `983da37` | 2026-12-27 17:06 |
| K3 | **pass** | [`w1_engine.md`](w1_engine.md) | `983da37` | 2026-12-27 17:06 |
| K4 | **FAIL** | [`w1_braking_resistor.md`](w1_braking_resistor.md) | `983da37` | 2026-12-27 17:07 |
| K4b | **pass** | [`w1_braking_resistor_b.md`](w1_braking_resistor_b.md) | `983da37` | 2026-12-27 17:07 |
| K5 | **pass** | [`w2_return.md`](w2_return.md) | `983da37` | 2026-12-27 17:07 |
| K6 | **pass** | [`w1_engine.md`](w1_engine.md) | `983da37` | 2026-12-27 17:06 |
| K7 | **pass** | [`w1_engine.md`](w1_engine.md) | `983da37` | 2026-12-27 17:06 |
| K7 (browser) | **pass** | [`w3_browser.md`](w3_browser.md) | `983da37` | 2026-12-27 17:06 |
| K8 | **pass** | [`w4_bench.md`](w4_bench.md) | `ff482fc` | 2026-12-27 17:19 |
| K9 | **pass** | [`w4_bench.md`](w4_bench.md) | `ff482fc` | 2026-12-27 17:19 |
| K10 | **pass** | [`w4_bench.md`](w4_bench.md) | `ff482fc` | 2026-12-27 17:19 |
| K11 | **pass** | [`w4_bench.md`](w4_bench.md) | `ff482fc` | 2026-12-27 17:19 |
| K12 | **pass** | [`w4_bench.md`](w4_bench.md) | `ff482fc` | 2026-12-27 17:19 |
| K13 | **pass** | [`x1_alignment.md`](x1_alignment.md) | `1eb8a8f` | 2026-12-27 16:50 |
| K13b | **pass** | [`x1_alignment.md`](x1_alignment.md) | `1eb8a8f` | 2026-12-27 16:50 |

Every row was measured with the C sources of the final version (engine `93066bd2dc1c…`, controller core `2db4b8fbe2ff…`). K4b was declared after seeing K4 and measured on new seeds; it does not change the verdict of K4. K13 and K13b belong to the extra X1, a study that is not in the firmware.

The whole story of a person at the bench is in [`testbench/`](testbench/): the pictures of each step and the report of the run (`tests/browser/test_testbench.py -k story --run-browser`, with `SPADE_PICTURES`).
