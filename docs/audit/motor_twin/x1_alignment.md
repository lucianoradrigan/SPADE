# X1: the start with alignment in the test bench

**SIMULATED.** Command: `python -m experiments.motor_twin.x1_alignment` · code at `1eb8a8f` · data: [`x1_alignment.json`](x1_alignment.json)

| Case | Angle found | Wrong by more than 5° | Worst error | Peak current | Speed | Time | Voltage | Trips | Result |
|---|---|---|---|---|---|---|---|---|---|
| K13: no load | 1000 of 1000 | 0 | 2.04° | 22.8 A | 10.0 rad/s | 5.53 s | 7.8 % | 0 | **pass** |
| K13b: no load, index removed | 0 of 1000 | 0 | – | 22.8 A | 10.0 rad/s | 5.56 s | 7.8 % | 0 | **pass** |
| opposing load, 10 % of the bring-up torque (no limit) | 1000 of 1000 | 0 | 2.03° | 22.8 A | 9.4 rad/s | 5.54 s | 7.8 % | 0 | none gave up |
| opposing load, 50 % (no limit) | 973 of 1000 | 0 | 2.03° | 22.8 A | 5.2 rad/s | 5.77 s | 7.8 % | 0 | the rotor did not follow the field: 1, the rotor did not settle: 26 |

Limits: found in 99 % (K13) or in none (K13b); 0 wrong by more than 5°; 24 A; 31.4 rad/s; 10 s; 10 %. The controller is the C code of the boards with the parameters of the study; the sequence around it is `testbench_align.c`. **It is not in the firmware**, and `G4-alignment` stays `not_executed`.

The shaft turns up to 87° backwards. The opposing load of the bench is smooth near zero speed: it is not the dry friction of the Python study.
