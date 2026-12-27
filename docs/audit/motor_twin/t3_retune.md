# T3 — the FOC tuned again

**SIMULATED.** Command: `python -m experiments.motor_twin.t3_retune report` · code at `acfb53b+uncommitted` · data: [`t3_retune.json`](t3_retune.json)

54 evaluations of 1,000 `tuning` conditions; 9 feasible, 6 of them better than the designed FOC. In 2 of them the protections of the C core tripped a healthy motor, so there is no parity: they are not feasible. Ratios: 1 = designed FOC, lower is better. The peak limit of the search is 264 A.

The run stopped once, at the 14th point: the code did not expect a candidate that trips the protections. It was corrected and continued from the 13 stored points, with the same criteria, seed and bounds; the first point was measured again and gave the same numbers.

## The two given points

| kp_d / kp_q / ki / kp_w / ki_w | J | Speed error | Current tracking | Peak | C1 | C2 i_q | Feasible |
|---|---|---|---|---|---|---|---|
| 1.00 / 1.00 / 1.00 / 1.00 / 1.00 | 1.000 | 1.000 | 1.000 | 254.0 A | 2.2e-06 | 0.48 % | yes |
| 1.00 / 1.00 / 5.00 / 3.60 / 10.00 | 0.561 | 0.185 | 0.937 | 261.0 A | 1.3e-05 | 2.02 % | no |

## Best feasible points

| kp_d / kp_q / ki / kp_w / ki_w | J | Speed error | Current tracking | Peak | C1 | C2 i_q | Feasible |
|---|---|---|---|---|---|---|---|
| 1.48 / 0.80 / 0.67 / 0.92 / 3.75 | 0.819 | 0.629 | 1.009 | 259.0 A | 1.5e-06 | 0.47 % | yes |
| 0.74 / 1.28 / 0.95 / 0.92 / 4.05 | 0.819 | 0.613 | 1.025 | 263.1 A | 3.0e-06 | 0.45 % | yes |
| 0.80 / 0.58 / 1.01 / 0.94 / 4.53 | 0.824 | 0.602 | 1.046 | 263.1 A | 1.9e-06 | 0.46 % | yes |
| 1.06 / 0.60 / 2.32 / 1.30 / 1.55 | 0.846 | 0.716 | 0.977 | 252.1 A | 5.0e-06 | 0.48 % | yes |
| 1.26 / 0.65 / 0.65 / 1.29 / 1.36 | 0.901 | 0.764 | 1.038 | 255.8 A | 1.4e-06 | 0.45 % | yes |
| 1.35 / 0.56 / 0.53 / 1.05 / 1.37 | 0.975 | 0.883 | 1.067 | 257.1 A | 1.1e-06 | 0.40 % | yes |
| 1.00 / 1.00 / 1.00 / 1.00 / 1.00 | 1.000 | 1.000 | 1.000 | 254.0 A | 2.2e-06 | 0.48 % | yes |
| 1.43 / 0.68 / 1.46 / 0.71 / 1.70 | 1.006 | 1.026 | 0.985 | 253.7 A | 5.2e-06 | 0.25 % | yes |

## Front of peak current and J, ignoring the parity

| kp_d / kp_q / ki / kp_w / ki_w | J | Speed error | Current tracking | Peak | C1 | C2 i_q | Feasible |
|---|---|---|---|---|---|---|---|
| 1.31 / 0.72 / 8.42 / 4.93 / 11.87 | 0.540 | 0.146 | 0.933 | 314.9 A | 2.6e-05 | 9.65 % | no |
| 1.00 / 1.00 / 5.00 / 3.60 / 10.00 | 0.561 | 0.185 | 0.937 | 261.0 A | 1.3e-05 | 2.02 % | no |
| 0.59 / 0.80 / 4.13 / 2.65 / 4.85 | 0.624 | 0.292 | 0.955 | 260.9 A | 1.4e-04 | 1.52 % | no |
| 0.87 / 1.18 / 1.86 / 2.09 / 7.19 | 0.633 | 0.291 | 0.976 | 260.3 A | 4.3e-06 | 1.22 % | no |
| 0.68 / 1.10 / 5.87 / 1.67 / 2.13 | 0.738 | 0.539 | 0.937 | 258.1 A | 2.5e-05 | 0.94 % | no |
| 1.32 / 1.10 / 1.39 / 0.94 / 3.85 | 0.793 | 0.611 | 0.974 | 256.6 A | 3.8e-06 | 0.51 % | no |
| 1.47 / 0.53 / 1.49 / 0.89 / 3.45 | 0.832 | 0.661 | 1.003 | 255.3 A | 1.0e-05 | 0.38 % | no |
| 1.06 / 0.60 / 2.32 / 1.30 / 1.55 | 0.846 | 0.716 | 0.977 | 252.1 A | 5.0e-06 | 0.48 % | yes |

**Without the parity constraint** the best point inside the peak limit has J = 0.561 (C2 2.02 %).

## Selection on `validation`

- 1.48 / 0.80 / 0.67 / 0.92 / 3.75: J 0.819, peak 257.7 A, C1 2.5e-06, C2 0.27 %: **frozen**

The frozen candidate is in `configs/motor_twin/training/foc_retuned.json`.
