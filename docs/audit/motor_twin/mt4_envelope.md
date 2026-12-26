# MT4 — torque–speed envelope against the twin

**SIMULATED.** Command: `python -m experiments.motor_twin.mt4_gate1 envelope` · code at `61bbc43+uncommitted` · data: [`mt4_envelope.json`](mt4_envelope.json)

The envelope is the constant-torque (MTPA) region at I_max = 240 A with 95 % of V_dc/√3 (181 V). No field weakening (decision L02).

**20 points, 0 to 400 rad/s:** the twin in current control gives the envelope's torque within 0.00 % of the maximum, and never needs more than 181 V of the 190.5 V available. **pass** against a 1 % bound set in this script (not a pre-registered criterion).

| ω (rad/s) | envelope (N·m) | twin (N·m) | current (A) | voltage (V) |
|---|---|---|---|---|
| 0 | 160.6 | 160.6 | 240 | 4 |
| 21 | 160.6 | 160.6 | 240 | 17 |
| 42 | 160.6 | 160.6 | 240 | 31 |
| 63 | 160.6 | 160.6 | 240 | 45 |
| 84 | 160.6 | 160.6 | 240 | 60 |
| 105 | 160.6 | 160.6 | 240 | 74 |
| 126 | 160.6 | 160.6 | 240 | 88 |
| 147 | 160.6 | 160.6 | 240 | 102 |
| 168 | 160.6 | 160.6 | 240 | 116 |
| 189 | 160.6 | 160.6 | 240 | 130 |
| 211 | 160.6 | 160.6 | 240 | 144 |
| 232 | 160.6 | 160.6 | 240 | 159 |
| 253 | 160.6 | 160.6 | 240 | 173 |
| 274 | 151.5 | 151.5 | 232 | 181 |
| 295 | 132.6 | 132.6 | 213 | 181 |
| 316 | 117.0 | 117.0 | 198 | 181 |
| 337 | 104.0 | 104.0 | 184 | 181 |
| 358 | 93.1 | 93.1 | 171 | 181 |
| 379 | 83.7 | 83.7 | 160 | 181 |
| 400 | 75.6 | 75.6 | 150 | 181 |
