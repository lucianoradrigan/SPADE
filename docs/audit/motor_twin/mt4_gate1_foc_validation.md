# MT4 — gate 1 of the FOC on `validation`

**SIMULATED.** Command: `python -m experiments.motor_twin.mt4_gate1 validation` · code at `61bbc43+uncommitted` · data: [`mt4_gate1_foc_validation.json`](mt4_gate1_foc_validation.json)

| ID | Measured | Limit | Beyond the limit | Result |
|---|---|---|---|---|
| E1 | 0 divergences or NaN | 0 of 1,000 | 0 | **pass** |
| E2 | largest true peak 254.7 A | 276 A in 100 % | 0 | **pass** |
| E3 | 100.00 % of the conditions inside max(2 %, 2 rad/s) | ≥ 99 % | 0 | **pass** |
| E4 | 100.00 % of the conditions under 12 A of i_q ripple (worst 5.0 A) | ≥ 99 % | 0 | **pass** |
| E5 | hottest winding 81 °C after the declared cycle, **uncalibrated** | 155 °C in 100 % | 0 | **pass** |

- **Conditions:** 1,000 of the partition `validation`; 39 of 1,039 draws (4 %) were outside the envelope of their motor and were redrawn.
- **Controller:** the FOC of MT3 with the gains of the nominal profile; it never knows the randomized values.
- **Largest speed error:** 0.37 times its limit. **Voltage saturation:** up to 5 % of an episode.
- **Cost:** 5,139,840 control periods in 18 s with two processes.
