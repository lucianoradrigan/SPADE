# W11: one controller at a time and the map of the motor, K19 to K22

**SIMULATED.** Command: `python -m experiments.motor_twin.w11_one_controller` (`detector`, `browser`, `report`) · code at `35bc2f4` · data: [`w11_one_controller.json`](w11_one_controller.json)

- K19: **pass**
- K20: **pass**
- K21: **pass**
- K22: **pass**

| ID and graphics mode | Measured | Limit |
|---|---|---|
| K19, chosen by Chrome | 53.7 s of simulation: 1 different hash(es) with the three boards; native engine the same; boards visible in 1083 frames: from 1 to 1 | 1; the same; 1 |
| K21, chosen by Chrome | 240 instants, largest difference 1.6e-13 N·m | ≥ 200; ≤ 0.1 N·m |
| K22, chosen by Chrome | temperature 59.9 (5th percentile 59.9); torque 59.9 (5th percentile 59.5); pulsation 59.9 (5th percentile 59.5); during 20 changes 59.9 (5th percentile 59.5) frames/s; geometries 277 → 277, in the map 24 → 24; heap 45.2 → 45.4 MB; 0 errors | median ≥ 50; same; ≤ +10 %; 0 |
| K19, Vulkan | 53.8 s of simulation: 1 different hash(es) with the three boards; native engine the same; boards visible in 1084 frames: from 1 to 1 | 1; the same; 1 |
| K21, Vulkan | 240 instants, largest difference 1.7e-13 N·m | ≥ 200; ≤ 0.1 N·m |
| K22, Vulkan | temperature 59.9 (5th percentile 59.9); torque 59.9 (5th percentile 59.9); pulsation 59.9 (5th percentile 59.9); during 20 changes 59.9 (5th percentile 59.9) frames/s; geometries 277 → 277, in the map 24 → 24; heap 38.1 → 38.3 MB; 0 errors | median ≥ 50; same; ≤ +10 %; 0 |

## K20: the detector on the chip of the control, against T2 (210 machines of `tuning`, 10 to 30 A)

| | One board | T2 | Limit |
|---|---|---|---|
| Healthy windows over 1 | 1.0 % [0.7–1.5] of 2100 | 0.9 % [0.6–1.4] of 2100 | ≤ 2 %; ≤ 0.5 points apart |
| Detected: current gain | 80.0 % [74.1–84.8] of 210 | 77.6 % [71.5–82.7] of 210 | ≤ 3 points apart |
| Detected: current offset | 100.0 % [98.2–100.0] of 210 | 99.5 % [97.4–99.9] of 210 | ≤ 3 points apart |
| Detected: demagnetization | 100.0 % [98.2–100.0] of 210 | 100.0 % [98.2–100.0] of 210 | ≤ 3 points apart |
| Detected: encoder offset | 100.0 % [98.2–100.0] of 210 | 100.0 % [98.2–100.0] of 210 | ≤ 3 points apart |
| Detected: mechanical ripple | 100.0 % [98.2–100.0] of 210 | 100.0 % [98.2–100.0] of 210 | ≤ 3 points apart |
| Detected: open phase | 100.0 % [97.9–100.0] of 178 | 100.0 % [97.9–100.0] of 177 | ≤ 3 points apart |
| Detected: resistance asymmetry | 27.1 % [21.6–33.5] of 210 | 24.8 % [19.4–31.0] of 210 | ≤ 3 points apart |

- That a board has time for all of it in 100 µs is **assumed**: nothing here measures it.
- `tuning` is a partition for design. This compares two arrangements of the same detector; it is not a new measurement of the limit of 10 A (K18).
- The third map is the pulsation of the torque. It is not a vibration level: the twin does not model vibration.
