# MT6 — criterion R1: the AI residual against the tuned FOC

**SIMULATED.** Command: `python -m experiments.motor_twin.mt6_train test` · code at `bd71e39` · data: [`mt6_r1.json`](mt6_r1.json)

**R1: **not met: the tuned FOC stays as the default controller**.**

| Comparison on `test` (2,000 paired conditions, same dq reference) | Median improvement of the tracking RMS (95 % bootstrap) | Conditions improved |
|---|---|---|
| Candidate `diff_12_seed1` (96 MAC) against the tuned FOC (A) | 2.44 % [2.34, 2.53] — asked: ≥ 5 % with the interval above 0 | 98 % |
| Tuned FOC (A) against the designed FOC of MT3 | 7.65 % [7.31, 8.04] | 90 % |

Criteria worse than A: E2. Median tracking RMS: designed 6.11 A, tuned 5.60 A, candidate 5.45 A.

## Gate 1 of the tuned FOC (A)

| ID | Measured | Limit | Beyond the limit | Result |
|---|---|---|---|---|
| E1 | 0 divergences or NaN | 0 of 2,000 | 0 | **pass** |
| E2 | largest true peak 283.9 A | 276 A in 100 % | 1 | **FAIL** |
| E3 | 100.00 % of the conditions inside max(2 %, 2 rad/s) | ≥ 99 % | 0 | **pass** |
| E4 | 99.95 % of the conditions under 12 A of i_q ripple (worst 12.4 A) | ≥ 99 % | 1 | **pass** |
| E5 | hottest winding 78 °C after the declared cycle, **uncalibrated** | 155 °C in 100 % | 0 | **pass** |

## Gate 1 of the candidate

| ID | Measured | Limit | Beyond the limit | Result |
|---|---|---|---|---|
| E1 | 0 divergences or NaN | 0 of 2,000 | 0 | **pass** |
| E2 | largest true peak 284.4 A | 276 A in 100 % | 60 | **FAIL** |
| E3 | 100.00 % of the conditions inside max(2 %, 2 rad/s) | ≥ 99 % | 0 | **pass** |
| E4 | 99.95 % of the conditions under 12 A of i_q ripple (worst 12.1 A) | ≥ 99 % | 1 | **pass** |
| E5 | hottest winding 78 °C after the declared cycle, **uncalibrated** | 155 °C in 100 % | 0 | **pass** |

`test` was used once for each of the two frozen controllers, at the commit above; the script refuses to repeat it. The references are those the single run of MT4 stored. The designed FOC was not run again: its tracking error is the one of that same run.

## Read after the test (added by hand; it changes no verdict)

- **The tuned FOC does not become the default either.** The generated line above says it "stays as the default controller"; that wording was written before the result. The tuned FOC fails E2 (one condition of 2,000 reaches 283.9 A; the limit is 276 A), and its C core fails C1 (5.8e-05 against 1e-05) and C2 (i_q 0.85 % against 0.5 %; `configs/motor_twin/artifacts/foc_tuned/evidence/parity.json`). Its gate verdict is `NO-GO`.
- **The default is the FOC designed in MT3.** It met E1–E5 in its own single run on `test` (MT4) and C1 and C2 (MT3). See decision L22.
- **Why E2 fails** (corrected on 2026-12-26): it is the combination of a high current integral gain (ki × 22) and high speed gains (kp_w × 2.1, ki_w × 19). Neither alone passes the limit in the exploratory sweep of 1,000 `tuning` conditions: only ki 257.8 A, only speed 271.9 A, both 283.7 A. An earlier version of this line blamed ki × 22 alone. On `validation` the count beyond E2 was 0 of 1,000, so the selection did not see it.
- Nothing was retuned after seeing this. A tuning with a penalty on the peak current needs new conditions for its test.
