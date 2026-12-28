# W13: the look of the map of the motor, K25

**SIMULATED.** Command: `python -m experiments.motor_twin.w13_map_look` · code at `35bc2f4` · data: [`w13_map_look.json`](w13_map_look.json)

- K25: **pass**

| Measured | Value | Limit |
|---|---|---|
| Contrast of the scale of temperature with the background: low end, middle, high end | 3.3, 6.3, 13.8 | ≥ 3 |
| Contrast of the scale of torque with the background: low end, middle, high end | 5.3, 3.4, 5.1 | ≥ 3 |
| Contrast of the scale of pulsation with the background: low end, middle, high end | 3.5, 6.9, 14.7 | ≥ 3 |
| Pulsation, healthy: stator, shaft (median of 30 readings) | 4.0, 2.2 N·m; place on the scale 0.30, 0.17 | < 1 |
| Pulsation, mechanical ripple: stator, shaft (median of 30 readings) | 12.6, 11.2 N·m; place on the scale 0.55, 0.53; 0.35 over the healthy one | ≥ 0.15; < 1 |
| Pulsation, current offset: stator, shaft (median of 30 readings) | 11.3, 6.3 N·m; place on the scale 0.53, 0.40; 0.23 over the healthy one | ≥ 0.15; < 1 |
| Largest difference between the wave drawn and the number beside it | 0.00 % | ≤ 1 % |

The colour is lit so that the shape of the motor can be seen: the number and the mark on the scale are what gives the value.
