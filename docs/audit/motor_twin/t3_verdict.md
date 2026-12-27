# T3 — verdict of the retuned FOC

**SIMULATED.** Command: `python -m experiments.motor_twin.t3_retune verdict` · code at `eb1cf41+uncommitted` · data: [`t3_verdict.json`](t3_verdict.json)

Criteria: [`criteria.md`](criteria.md), section 5.3, committed before the search. Search: [`t3_retune.md`](t3_retune.md). Final run: [`t3_test_b.md`](t3_test_b.md).

**Outcome: not delivered. The retuned FOC does not meet B2. The designed FOC stays.**

| Criterion | Retuned FOC | Designed FOC | Limit | Result |
|---|---|---|---|---|
| E1, `test_b` | 0 of 2,000 | 0 of 2,000 | 0 | **pass** |
| E2, `test_b` | 260.8 A | 254.1 A | 276 A in 100 % | **pass** |
| E3, `test_b` | 100.00 % | 100.00 % | ≥ 99 % | **pass** |
| E4, `test_b` | 99.95 % | 100.00 % | ≥ 99 % | **pass** |
| E5, `test_b`, uncalibrated | 80 °C | 80 °C | 155 °C in 100 % | **pass** |
| C1 | 2.5e-06 | 4.2e-06 | 1e-5 | **pass** |
| C2 | i_q 0.266 %, ω 0.0117 % | i_q 0.297 %, ω 0.0031 % | 0.5 %; 0.1 % | **pass** |
| S1 | 15 of 15; 0 false trips | 15 of 15; 0 false trips | 15 of 15; 0 in 1,000 | **pass** |
| B1 | worst 0.715 s, 0 late | worst 0.715 s, 0 late | 0.715 s in 100 % of 4,000 | **pass** |
| B2, 1 mF | 1,916 of 2,000 | 1,944 | no worse than the designed FOC | **pass** |
| B2, 5 mF | 1,065 of 2,000 | 1,009 | no worse than the designed FOC | **FAIL** |
| B2, 20 mF | 1 of 2,000 | 0 | no worse than the designed FOC | **FAIL** |

- **What it gains:** the speed error after a load step falls to 0.629 of the designed one (median of 2,000 conditions).
- **What it costs:** in closed loop the current tracking error is 1.080 times the designed one (each follows its own references), and the largest peak goes from 254 to 261 A.
- **Why B2 matters here:** B2 was not a constraint of the search. The 20 mF of T2 is the smallest value that worked for the designed FOC in a scan, so another controller has no margin there. A larger capacitance with this controller: **not executed**.
- **No second candidate was tried.** `test_b` is spent for this purpose, and choosing again after seeing the result would not be a test.
- **Parity, not the peak, stopped the fast candidates.** Inside the peak limit there are points with a fifth of the speed error, but they amplify the quantization of the encoder and fail C2 ([`t3_parity.md`](t3_parity.md)).
- **Detector:** with this controller it keeps its rates ([`t3_detector.md`](t3_detector.md)).
- The artifact is not in the repository: on the stiff bus, where B2 is not judged, the gate would give it a `GO — SIMULATION ONLY`.
