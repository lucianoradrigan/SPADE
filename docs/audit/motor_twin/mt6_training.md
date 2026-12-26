# MT6 — tuning and training, selection on validation

**SIMULATED.** Command: `python -m experiments.motor_twin.mt6_train select` · code at `cf894dd` · data: [`mt6_training.json`](mt6_training.json)

Everything on this page is on `validation` (1,000 conditions). Nothing here used `test`.

## A. Classical tuning (Bayesian optimization)

| Seed | Multipliers (kp_d, kp_q, ki, kp_w, ki_w) | Tracking RMS / designed FOC | Conditions beyond E1–E5 |
|---|---|---|---|
| 0 | 0.87, 0.82, 22.43, 2.07, 19.35 | 0.9281 | {'E1': 0, 'E2': 0, 'E3': 0, 'E4': 2, 'E5': 0} |
| 1 | 0.86, 0.73, 9.95, 3.96, 19.97 | 0.9236 | {'E1': 0, 'E2': 1, 'E3': 4, 'E4': 8, 'E5': 0} |
| 2 | 0.81, 1.07, 9.14, 3.61, 19.82 | 0.9234 | {'E1': 0, 'E2': 1, 'E3': 0, 'E4': 1, 'E5': 0} |

Chosen: seed 0. It is the rival of every policy below, and also the FOC they add their residual to.

## B, C and D. Bounded residuals against A

Improvement of the dq tracking RMS, median over conditions with the same reference (95 % bootstrap interval).

| Run | MAC | Improvement over A | Conditions improved |
|---|---|---|---|
| diff_12_seed1 | 96 | 2.30 % [2.20, 2.43] | 97 % |
| diff_6x6_seed1 | 84 | 2.20 % [2.10, 2.32] | 99 % |
| diff_12_seed0 | 96 | 2.19 % [2.08, 2.32] | 94 % |
| imitation_8_seed1 | 64 | 2.18 % [2.10, 2.27] | 98 % |
| diff_8_seed2 | 64 | 2.17 % [2.06, 2.28] | 96 % |
| diff_8_seed0 | 64 | 2.12 % [2.03, 2.23] | 96 % |
| diff_8_seed1 | 64 | 2.05 % [1.94, 2.15] | 95 % |
| diff_6x6_seed0 | 84 | 2.04 % [1.91, 2.14] | 94 % |
| imitation_8_seed2 | 64 | 1.96 % [1.83, 2.06] | 92 % |
| imitation_8_seed0 | 64 | 1.94 % [1.87, 2.07] | 95 % |
| diff_6x6_seed2 | 84 | 1.90 % [1.78, 2.02] | 93 % |
| diff_12_seed2 | 96 | 1.76 % [1.63, 1.90] | 90 % |
| rl_8_seed2 | 64 | -1.71 % [-1.89, -1.56] | 5 % |
| rl_8_seed0 | 64 | -7.37 % [-7.72, -6.98] | 0 % |
| imitation_8_seed2 (imitation only) | 64 | -9.39 % [-9.82, -9.01] | 0 % |
| rl_8_seed1 | 64 | -14.08 % [-15.02, -13.58] | 0 % |
| imitation_8_seed1 (imitation only) | 64 | -15.15 % [-16.87, -13.30] | 0 % |
| imitation_8_seed0 (imitation only) | 64 | -20.83 % [-24.33, -18.66] | 0 % |

Chosen for `test`: **diff_12_seed1**.

## Read before the test (written before `test` was run)

- No run reaches the 5 % of R1 on `validation`: the best is 2.30 %. R1 is expected to fail.
- The selection rule looks for the best of the first three runs whose count of conditions beyond E1–E5 is not worse than A's. None of the three meets it: their peak current goes beyond E2 in 19, 36 and 56 of 1,000 conditions, against 0 for A. The rule then takes the first of the list. The rule and the budget were not changed.
- The three reinforcement learning runs, stopped by the clock at 20 minutes each, are worse than the tuned FOC.
