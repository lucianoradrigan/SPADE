# MT2 — inverter, sensors, thermal model and faults

**SIMULATED.** Command: `python -m experiments.motor_twin.mt2_effects` · code at `10b9006+uncommitted` · data: [`mt2_effects.json`](mt2_effects.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| P4 | 2.1e-09 % of the temperature rise, worst of three step sizes (100 µs, 0.1 s, 10 s) | 0.1 % | **pass** |
| P5, healthy | NRMS 7.5e-07, abc against dq, 36 cases of the P1 grid | 1e-6 | **pass** |
| P5, open phase | 1.4e-13 A in the open phase, each of the three phases; the other two still carry up to 122 A | 1e-9 A | **pass** |
| P6 | two runs with every error on: SHA-256 21a8996f74e7… and 21a8996f74e7… | identical | **pass** |

The phase opens at the first zero crossing after the fault (here at most 5.1 ms later).

## Size of each effect

Open loop at 150 rad/s, voltage of the point i_d = −60 A, i_q = 100 A, last 50 ms. Thermal values are **uncalibrated**.

| Effect | mean i_d (A) | mean i_q (A) | std i_q (A) |
|---|---|---|---|
| SVPWM and limit only | -75.6 | 101.3 | 1.61 |
| one-period delay | -60.5 | 100.2 | 1.62 |
| dead time 2 µs | -106.2 | 88.2 | 0.55 |
| temperature (40 °C at start) | -72.5 | 101.2 | 1.21 |
| ideal | -75.6 | 101.3 | 1.61 |

The delay row differs because the voltage angle is compensated for 1.5 periods: without the delay that is one period too much.

| Fault at the F1 severity | mean torque (N·m) | std torque (N·m) | std of the measured current modulus (A) |
|---|---|---|---|
| healthy | 58.7 | 2.28 | 3.55 |
| resistance_asymmetry | 59.1 | 2.33 | 3.66 |
| demagnetization | 39.7 | 2.04 | 2.31 |
| mechanical_ripple | 58.7 | 2.28 | 3.55 |
| current_gain | 58.7 | 2.28 | 4.82 |
| current_offset | 58.7 | 2.28 | 8.01 |
| open_phase | 25.8 | 23.00 | 37.25 |

`demagnetization` and `mechanical_ripple` are synthetic-only, uncalibrated amplitude. The torque ripple acts on the shaft, not on the electromagnetic torque, and at this imposed speed it is not visible.
