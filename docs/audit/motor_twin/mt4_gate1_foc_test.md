# MT4 — gate 1 of the FOC on `test`

**SIMULATED.** Command: `python -m experiments.motor_twin.mt4_gate1 test` · code at `f9b73c4` · data: [`mt4_gate1_foc_test.json`](mt4_gate1_foc_test.json)

| ID | Measured | Limit | Beyond the limit | Result |
|---|---|---|---|---|
| E1 | 0 divergences or NaN | 0 of 2,000 | 0 | **pass** |
| E2 | largest true peak 254.0 A | 276 A in 100 % | 0 | **pass** |
| E3 | 100.00 % of the conditions inside max(2 %, 2 rad/s) | ≥ 99 % | 0 | **pass** |
| E4 | 100.00 % of the conditions under 12 A of i_q ripple (worst 5.5 A) | ≥ 99 % | 0 | **pass** |
| E5 | hottest winding 79 °C after the declared cycle, **uncalibrated** | 155 °C in 100 % | 0 | **pass** |

- **Conditions:** 2,000 of the partition `test`; 86 of 2,086 draws (4 %) were outside the envelope of their motor and were redrawn.
- **Controller:** the FOC of MT3 with the gains of the nominal profile; it never knows the randomized values.
- **Largest speed error:** 0.39 times its limit. **Voltage saturation:** up to 5 % of an episode.
- **Cost:** 10,140,474 control periods in 28 s with two processes.
- **`test` was used once for this controller**, at the commit above. The script refuses to repeat it.
