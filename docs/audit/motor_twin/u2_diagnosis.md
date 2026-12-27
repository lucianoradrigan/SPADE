# U2 — post-hoc: the worst conditions of C2

**SIMULATED.** Command: `python -m experiments.motor_twin.u2_diagnosis` · code at `262edb6+uncommitted` · data: [`u2_diagnosis.json`](u2_diagnosis.json)

Post-hoc, designed FOC, `validation` seeds 20020–20119. It explains [`u2_c2.md`](u2_c2.md); it changes no criterion, limit or verdict.

**1 of 100 conditions are above 0.1 % of i_q.** Median 0.0153 %, 95th percentile 0.0240 %, worst 0.133 %.

| Seed | C against Python (C2) | Python against itself, voltage rounded to float32 | C against Python, nothing quantized | C1 of that condition | Point | Largest difference at |
|---|---|---|---|---|---|---|
| 20089 | 0.133 % | 0.156 % | 0.0826 % | 2.0e-05 | 275 rad/s, 51 N·m | 0.162 of 0.79 s |
| 20071 | 0.047 % | 0.045 % | 0.0058 % | 3.9e-06 | 271 rad/s, 85 N·m | 0.270 of 1.72 s |
| 20051 | 0.027 % | 0.023 % | 0.0000 % | 1.9e-06 | 190 rad/s, 75 N·m | 0.567 of 0.90 s |
| 20112 | 0.025 % | 0.027 % | 0.0000 % | 4.1e-06 | 177 rad/s, 79 N·m | 0.872 of 1.62 s |
| 20025 | 0.024 % | 0.020 % | 0.0000 % | 2.1e-06 | 191 rad/s, 80 N·m | 0.765 of 1.05 s |
| 20091 | 0.024 % | 0.022 % | 0.0000 % | 7.8e-07 | 217 rad/s, 17 N·m | 0.445 of 0.57 s |

| Over the 100 conditions | Worst |
|---|---|
| C against Python, C2 | 0.133 % |
| Python against itself, voltage rounded to float32 (no C code) | 0.156 % |
| C against Python, nothing quantized | 0.0826 % |
| C1, same inputs to both (limit 1e-5) | 2.0e-05 |

## C1 over the 1,000 `validation` conditions (finding S-28)

**10 of 1,000 conditions have at least one period above 1e-5.** Median 1.8e-06, worst 1.2e-04 of V_dc/√3. Criterion C1 is defined on seeds 20000–20019, where it passes.

| Seed | C1 | Only the speed ramp in float32, no C | Voltage taken by the d axis | At | C2 of that condition: i_q; ω |
|---|---|---|---|---|---|
| 20902 | 1.2e-04 | 1.0e-04 | 33.75 % | 1.389 s | 0.101 %; 0.0028 % |
| 20865 | 1.2e-04 | 1.2e-04 | 99.81 % | 0.064 s | 0.013 %; 0.0002 % |
| 20421 | 1.0e-04 | 1.0e-04 | 99.62 % | 0.068 s | 0.125 %; 0.0198 % |
| 20613 | 5.0e-05 | 1.3e-02 | 26.22 % | 2.030 s | 0.012 %; 0.0002 % |
| 20561 | 3.7e-05 | 7.0e-07 | 100.00 % | 0.451 s | 0.105 %; 0.0021 % |
| 20089 | 2.0e-05 | 4.1e-07 | 99.99 % | 0.161 s | 0.133 %; 0.0022 % |
| 20116 | 1.8e-05 | 3.4e-07 | 100.00 % | 0.276 s | 0.012 %; 0.0001 % |
| 20134 | 1.3e-05 | 1.9e-07 | 100.00 % | 0.139 s | 0.011 %; 0.0003 % |
| 20757 | 1.3e-05 | 1.0e-07 | 99.98 % | 0.149 s | 0.265 %; 0.0249 % |
| 20879 | 1.1e-05 | 1.4e-07 | 99.97 % | 0.137 s | 0.098 %; 0.0026 % |

- **The three largest (about 1e-4)** come from the ramp of the speed reference. The core adds its steps in float32 without the compensation its integrators have, and the third column shows that this piece alone gives the same size of error. C1 has no feedback, so the integrators keep it until the end.
- **20613** also reacts to that piece, but not with the same size: a different anti-windup decision. Its cause was not isolated.
- **The other six** happen with the voltage saturated and more than 99.9 % of it taken by the d axis. What is left for q is then very sensitive to the last digit of the d voltage. This is consistent with the numbers and was not isolated.
- **Size:** 1.2e-4 is 0.023 V of the 191 V available. In closed loop 5 of these ten are above the 0.1 % of C2 (worst 0.265 %). C2 was measured only on these ten, the 20 of the gate and the 100 of the confirmation.
- **Not corrected.** It needs a change in `csrc/spade_ctrl.c`, which invalidates the C2000 kit and all the evidence of the artifacts.
