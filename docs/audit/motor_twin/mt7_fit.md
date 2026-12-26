# MT7 — residual detector, fit on validation

**SIMULATED.** Command: `python -m experiments.motor_twin.mt7_detector fit` · code at `8413c97` · data: [`mt7_fit.json`](mt7_fit.json)

Thresholds and network threshold are set on `faults_validation`; `faults_test` has not been simulated yet.

## Deterministic thresholds

False alarms: 0.3 % [0.2, 0.5] of 8,000 healthy windows (limit 1 %). Healthy episodes with any alarm: 1.9 % [1.2, 2.9].

| Fault | Detected in 5 windows (95 % CI) | Windows alarmed | 0-100 rad/s | 100-200 rad/s | >200 rad/s | ≥ 90 % |
|---|---|---|---|---|---|---|
| `current_gain` | 97.9 % [94.0, 99.3] | 95 % | 98.4 % [91.3, 99.7] | 97.8 % [88.4, 99.6] | 97.3 % [86.2, 99.5] | yes |
| `current_offset` | 100.0 % [97.4, 100.0] | 99 % | 100.0 % [92.6, 100.0] | 100.0 % [93.9, 100.0] | 100.0 % [90.4, 100.0] | yes |
| `demagnetization` | 100.0 % [97.4, 100.0] | 99 % | 100.0 % [92.6, 100.0] | 100.0 % [93.4, 100.0] | 100.0 % [91.4, 100.0] | yes |
| `encoder_offset` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [91.6, 100.0] | 100.0 % [92.3, 100.0] | 100.0 % [93.5, 100.0] | yes |
| `mechanical_ripple` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.0, 100.0] | 100.0 % [93.6, 100.0] | 100.0 % [91.8, 100.0] | yes |
| `open_phase` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [90.4, 100.0] | 100.0 % [93.6, 100.0] | 100.0 % [93.0, 100.0] | yes |
| `resistance_asymmetry` | 52.1 % [43.9, 60.2] | 44 % | 52.1 % [38.3, 65.5] | 56.6 % [43.3, 69.0] | 46.3 % [32.1, 61.3] | **no** |

## Network (1584 MAC, seed 0, the best mean detection of three)

False alarms: 0.6 % [0.5, 0.8] of 8,000 healthy windows (limit 1 %). Healthy episodes with any alarm: 1.9 % [1.2, 2.9].

| Fault | Detected in 5 windows (95 % CI) | Windows alarmed | 0-100 rad/s | 100-200 rad/s | >200 rad/s | ≥ 90 % |
|---|---|---|---|---|---|---|
| `current_gain` | 99.3 % [96.1, 99.9] | 98 % | 98.4 % [91.3, 99.7] | 100.0 % [92.1, 100.0] | 100.0 % [90.6, 100.0] | yes |
| `current_offset` | 100.0 % [97.4, 100.0] | 99 % | 100.0 % [92.6, 100.0] | 100.0 % [93.9, 100.0] | 100.0 % [90.4, 100.0] | yes |
| `demagnetization` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.6, 100.0] | 100.0 % [93.4, 100.0] | 100.0 % [91.4, 100.0] | yes |
| `encoder_offset` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [91.6, 100.0] | 100.0 % [92.3, 100.0] | 100.0 % [93.5, 100.0] | yes |
| `mechanical_ripple` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [92.0, 100.0] | 100.0 % [93.6, 100.0] | 100.0 % [91.8, 100.0] | yes |
| `open_phase` | 100.0 % [97.4, 100.0] | 100 % | 100.0 % [90.4, 100.0] | 100.0 % [93.6, 100.0] | 100.0 % [93.0, 100.0] | yes |
| `resistance_asymmetry` | 95.8 % [91.1, 98.0] | 92 % | 97.9 % [89.1, 99.6] | 92.5 % [82.1, 97.0] | 97.6 % [87.4, 99.6] | yes |
