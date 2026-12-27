# W1: current with the output open and a phase fault (S-30)

**SIMULATED.** Command: `python -m experiments.motor_twin.w1_open_output` · code at `8f944bb` · data: [`w1_open_output.json`](w1_open_output.json)

Mean current amplitude from 0.18 s to 0.38 s after the output opens. The diodes should have ended it within a few milliseconds.

| Fault | Speed at the start | `TwinPlant` | Test bench |
|---|---|---|---|
| none | 0 rad/s | 0.0 A | 0.0 A |
| none | 60 rad/s | 0.0 A | 0.0 A |
| resistance_asymmetry | 0 rad/s | 29.4 A | 0.0 A |
| resistance_asymmetry | 60 rad/s | 28.7 A | 0.0 A |
| open_phase | 0 rad/s | 11.2 A | 0.0 A |
| open_phase | 60 rad/s | 14.3 A | 0.0 A |

**Cause.** With the output open, `TwinPlant` applies the voltage of the diodes, which opposes each phase current, for a whole period of 100 µs. When a current would change sign it is blocked (`_block`), but the motors with an open phase or unequal resistances leave the period by another path that skips it: the current goes back and forth around zero.

**Effect.** Only after a trip or an emergency stop with one of these two faults. Currents with the output on, the trips and the detector's data are not affected. The bench blocks them (`block_faulted = 1`); K1 uses 0 to compare with `TwinPlant` as it is.
