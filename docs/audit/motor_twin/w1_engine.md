# W1: the engine of the test bench in C

**SIMULATED.** Command: `python -m experiments.motor_twin.w1_engine` · code at `811f9a1` · data: [`w1_engine.json`](w1_engine.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| K1 | 200 conditions: currents 7.5e-10 A, speed 5.8e-11 rad/s, temperature 9.2e-14 °C, bus 1.8e-10 V | 1e-6 A, 1e-7 rad/s, 1e-6 °C, 1e-6 V | **pass** |
| K3 | 1000 conditions: E1 0 not finite; E2 peak 253.9 A; E3 100.0 %; E4 100.0 %; E5 78.7 °C (uncalibrated); 0 trips | 0; 276 A; 99 %; 99 %; 155 °C | **pass** |
| K6 | 1 h at 100, 300, 600 W: 1.7e-08 °C | 0.5 °C | **pass** |
| K7, native | 183 times real time; 1 h of motor in 19.7 s, with a machine load of 21 on 12 cores | 100 times; 60 s | **pass** |

K1 replays the duties and gates that the C controller gave with `TwinPlant` on the plant in C. It covers 8 cases (current_gain, current_offset, demagnetization, encoder_offset, mechanical_ripple, none, open_phase, resistance_asymmetry), the two buses and the gates open. A closed loop is not compared point by point: an encoder edge that changes period changes the current for one period.

The browser part of K7 and K2 belong to task W3.
