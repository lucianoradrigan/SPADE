# MT7 — residual detector, criterion F1

**SIMULATED.** Command: `python -m experiments.motor_twin.mt7_detector test` · code at `0cb1469` · data: [`mt7_f1.json`](mt7_f1.json)

## Thresholds: F1 **not met**

False alarms: 0.8 % [0.6, 1.0] of 8,000 healthy windows (limit 1 %). Healthy episodes with any alarm: 2.4 % [1.6, 3.5].

| Fault | Detected in 5 windows (95 % CI) | Windows alarmed | 0-100 rad/s | 100-200 rad/s | >200 rad/s | ≥ 90 % |
|---|---|---|---|---|---|---|
| `current_gain` | 95.8 % [91.1, 98.1] | 96 % | 88.9 % [76.5, 95.2] | 98.1 % [90.1, 99.7] | 100.0 % [92.1, 100.0] | yes |
| `current_offset` | 100.0 % [97.4, 100.0] | 97 % | 100.0 % [92.3, 100.0] | 100.0 % [93.5, 100.0] | 100.0 % [91.6, 100.0] | yes |
| `demagnetization` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.1, 100.0] | 100.0 % [93.1, 100.0] | 100.0 % [92.3, 100.0] | yes |
| `encoder_offset` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [93.1, 100.0] | 100.0 % [93.9, 100.0] | 100.0 % [89.3, 100.0] | yes |
| `mechanical_ripple` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.6, 100.0] | 100.0 % [92.1, 100.0] | 100.0 % [92.9, 100.0] | yes |
| `open_phase` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.7, 100.0] | 100.0 % [93.4, 100.0] | 100.0 % [91.2, 100.0] | yes |
| `resistance_asymmetry` | 50.7 % [42.6, 58.8] | 41 % | 39.6 % [27.0, 53.7] | 55.2 % [42.5, 67.3] | 58.3 % [42.2, 72.9] | **no** |

## Network: F1 **pass**

False alarms: 0.7 % [0.5, 0.9] of 8,000 healthy windows (limit 1 %). Healthy episodes with any alarm: 1.5 % [0.9, 2.5].

| Fault | Detected in 5 windows (95 % CI) | Windows alarmed | 0-100 rad/s | 100-200 rad/s | >200 rad/s | ≥ 90 % |
|---|---|---|---|---|---|---|
| `current_gain` | 97.9 % [94.0, 99.3] | 98 % | 95.6 % [85.2, 98.8] | 98.1 % [90.1, 99.7] | 100.0 % [92.1, 100.0] | yes |
| `current_offset` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.3, 100.0] | 100.0 % [93.5, 100.0] | 100.0 % [91.6, 100.0] | yes |
| `demagnetization` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.1, 100.0] | 100.0 % [93.1, 100.0] | 100.0 % [92.3, 100.0] | yes |
| `encoder_offset` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [93.1, 100.0] | 100.0 % [93.9, 100.0] | 100.0 % [89.3, 100.0] | yes |
| `mechanical_ripple` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.6, 100.0] | 100.0 % [92.1, 100.0] | 100.0 % [92.9, 100.0] | yes |
| `open_phase` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.7, 100.0] | 100.0 % [93.4, 100.0] | 100.0 % [91.2, 100.0] | yes |
| `resistance_asymmetry` | 92.3 % [86.7, 95.6] | 89 % | 89.6 % [77.8, 95.5] | 91.4 % [81.4, 96.3] | 97.2 % [85.8, 99.5] | yes |

One run on `faults_test`: 2,000 episodes at a constant operating point, half of them healthy. The limits were frozen before it. The detector's output is an *AI SUGGESTION — REQUIRES VERIFICATION* and never trips the inverter. `demagnetization` and `mechanical_ripple` are **synthetic-only, uncalibrated amplitude**.
