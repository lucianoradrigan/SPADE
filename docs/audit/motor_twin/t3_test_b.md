# T3 — the retuned FOC and the designed one on `test_b`

**SIMULATED.** Command: `python -m experiments.motor_twin.t3_retune test_b` · code at `b8a1d08` · data: [`t3_test_b.json`](t3_test_b.json)

One run of each frozen controller on `test_b` (2,000 new conditions, seeds 60000–61999).

## Retuned FOC

| ID | Measured | Limit | Beyond the limit | Result |
|---|---|---|---|---|
| E1 | 0 divergences or NaN | 0 of 2,000 | 0 | **pass** |
| E2 | largest true peak 260.8 A | 276 A in 100 % | 0 | **pass** |
| E3 | 100.00 % of the conditions inside max(2 %, 2 rad/s) | ≥ 99 % | 0 | **pass** |
| E4 | 99.95 % of the conditions under 12 A of i_q ripple (worst 13.7 A) | ≥ 99 % | 1 | **pass** |
| E5 | hottest winding 80 °C after the declared cycle, **uncalibrated** | 155 °C in 100 % | 0 | **pass** |

## Designed FOC, the default

| ID | Measured | Limit | Beyond the limit | Result |
|---|---|---|---|---|
| E1 | 0 divergences or NaN | 0 of 2,000 | 0 | **pass** |
| E2 | largest true peak 254.1 A | 276 A in 100 % | 0 | **pass** |
| E3 | 100.00 % of the conditions inside max(2 %, 2 rad/s) | ≥ 99 % | 0 | **pass** |
| E4 | 100.00 % of the conditions under 12 A of i_q ripple (worst 5.2 A) | ≥ 99 % | 0 | **pass** |
| E5 | hottest winding 80 °C after the declared cycle, **uncalibrated** | 155 °C in 100 % | 0 | **pass** |

Retuned against designed, median over the 2,000 conditions: speed error after the load 0.629; current tracking in closed loop 1.080 (each follows its own references).
