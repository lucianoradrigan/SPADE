# T3 — why `foc_tuned` failed its parity

**SIMULATED.** Command: `python -m experiments.motor_twin.t3_parity` · code at `922f010` · data: [`t3_parity.json`](t3_parity.json)

| Gains | C1 | Error of the q integrator | from the current references | from the measured currents | C2 i_q: C against Python | Python against itself, voltage rounded to float32 |
|---|---|---|---|---|---|---|
| designed | 1.1e-06 | 7.6e-05 V | 5.6e-05 V | 2.1e-05 V | 0.35 % | 0.29 % |
| foc_tuned | 5.4e-05 | 2.9e-03 V | 3.0e-03 V | 5.2e-04 V | 1.01 % | 0.49 % |
| only its ki | 1.3e-05 | 1.8e-03 V | 1.5e-03 V | 4.4e-04 V | 0.43 % | 0.32 % |
| only its speed gains | 1.5e-06 | 1.8e-04 V | 1.8e-04 V | 2.3e-05 V | 1.19 % | 0.37 % |
| ki x 5 | 2.9e-06 | 3.6e-04 V | 3.0e-04 V | 1.3e-04 V | 0.40 % | 0.00 % |
| start of T3: ki x 5, kp_w x 3.6, ki_w x 10 | 7.0e-06 | 6.2e-04 V | 7.1e-04 V | 1.1e-04 V | 1.52 % | 0.85 % |
