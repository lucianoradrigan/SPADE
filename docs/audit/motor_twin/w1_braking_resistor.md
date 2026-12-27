# W1: braking resistor of the test bench

**SIMULATED.** Command: `python -m experiments.motor_twin.w1_braking_resistor` · code at `811f9a1` · data: [`w1_braking_resistor.json`](w1_braking_resistor.json)

**K4: **FAIL****. 3.5 Ω with 5 mF, on at 1.115 and off at 1.105 times the nominal voltage. **All these values are assumed**: the supply and the resistor of the bench do not exist yet.

| Resistor | Load | Runs | Overvoltage trips | Overspeed trips | Highest bus voltage | Stopped (median, worst) | Burnt without braking |
|---|---|---|---|---|---|---|---|
| yes | constant | 1000 | 0 | 0 | 387 V | 1000 (0.08 s, 0.44 s) | 9.680 % at most |
| yes | opposing | 1000 | 0 | 0 | 387 V | 1000 (0.08 s, 0.44 s) | 9.680 % at most |
| no (comparison) | constant | 1000 | 514 | 165 | 426 V | 973 (0.08 s, 1.40 s) | – |
| no (comparison) | opposing | 1000 | 514 | 0 | 426 V | 925 (0.23 s, 1.47 s) | – |

- `constant`: the load keeps pushing when the motor stops, as a hanging weight. `opposing`: it opposes the motion, as friction.
- Every motor starts at its speed; the reference goes to zero at 0.1 s and it is watched for 1.5 s. The source goes from −10 % to +10 %; the thresholds stay on the nominal 330 V.
- "Burnt without braking": energy of the resistor over energy of the source in 1 s at constant speed; limit 1 %.
- **S-27** (a motor held by a load that pushes loses the bus after the braking torque is taken away): mitigated in simulation with this resistor. It stays open for a bench without one.
