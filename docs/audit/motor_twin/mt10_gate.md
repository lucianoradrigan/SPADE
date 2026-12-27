# MT10 — go/no-go gate and safety injections

**SIMULATED.** Command: `python -m experiments.motor_twin.mt10_artifacts report` · code at `f7aedce+uncommitted` · data: [`mt10_gate.json`](mt10_gate.json)

| Artifact | Topology | Simulation | Bring-up | Not passed |
|---|---|---|---|---|
| `foc` | T1 | **GO — SIMULATION ONLY** | **INCOMPLETE** | M3 (not_executed), M3e (estimated), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `foc` | T2 | **GO — SIMULATION ONLY** | **INCOMPLETE** | M3 (not_executed), M3e (estimated), B-esp32s3 (not_executed), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `foc` | T3 | **GO — SIMULATION ONLY** | **INCOMPLETE** | M3 (not_executed), M3e (estimated), B-esp32s3 (not_executed), B-rpi5 (not_executed), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `foc_tuned` | T1 | **NO-GO** | **NO-GO** | E2 (fail), M3 (not_executed), M3e (estimated), C1 (fail), C2 (fail), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `foc_tuned` | T2 | **NO-GO** | **NO-GO** | E2 (fail), M3 (not_executed), M3e (estimated), B-esp32s3 (not_executed), C1 (fail), C2 (fail), C3 (not_executed), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `foc_tuned` | T3 | **NO-GO** | **NO-GO** | E2 (fail), M3 (not_executed), M3e (estimated), B-esp32s3 (not_executed), B-rpi5 (not_executed), C1 (fail), C2 (fail), C3 (not_executed), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `residual` | T1 | **NO-GO** | **NO-GO** | E2 (fail), M3 (not_executed), M3e (estimated), C1 (fail), C2 (fail), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `residual` | T2 | **NO-GO** | **NO-GO** | E2 (fail), M3 (not_executed), M3e (estimated), B-esp32s3 (not_executed), C1 (fail), C2 (fail), C3 (not_executed), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |
| `residual` | T3 | **NO-GO** | **NO-GO** | E2 (fail), M3 (not_executed), M3e (estimated), B-esp32s3 (not_executed), B-rpi5 (not_executed), C1 (fail), C2 (fail), C3 (not_executed), G4-motor (not_executed), G4-bus (not_executed), G4-current (not_executed), G4-voltage (not_executed), G4-position (not_executed), G4-temperature (not_executed), G4-alignment (not_executed), G4-hardware (not_executed), G4-approval (not_executed) |

Full tables: `configs/motor_twin/artifacts/<name>/gate_<topology>/gate_report.md`. **No verdict allows a motor to be energized.**

## S1: every trip, on `foc`

| Injection | Motors disabled | Latched | Worst reaction (periods of 100 µs) | Worst reaction (electrical periods) | Pass |
|---|---|---|---|---|---|
| `overcurrent` | 20 of 20 | yes | 1 | 0.01 | yes |
| `overvoltage` | 20 of 20 | yes | 1 | 0.01 | yes |
| `undervoltage` | 20 of 20 | yes | 1 | 0.01 | yes |
| `overspeed` | 20 of 20 | yes | 1 | 0.01 | yes |
| `overtemperature` | 20 of 20 | yes | 1 | 0.01 | yes |
| `nan_current` | 20 of 20 | yes | 1 | 0.01 | yes |
| `nan_angle` | 20 of 20 | yes | 1 | 0.01 | yes |
| `nan_bus` | 20 of 20 | yes | 1 | 0.01 | yes |
| `current_sum` | 20 of 20 | yes | 1 | 0.01 | yes |
| `frozen_encoder` | 20 of 20 | yes | 101 | 0.95 | yes |
| `frozen_current` | 20 of 20 | yes | 52 | 0.21 | yes |
| `open_phase` | 20 of 20 | yes | 237 | 0.99 | yes |
| `period_overrun` | 20 of 20 | yes | 1 | 0.01 | yes |
| `watchdog` | 20 of 20 | yes | 1 | 0.01 | yes |
| `link_loss` | 20 of 20 | yes | 200 | 2.65 | yes |

- **False trips:** 0 in 1,000 healthy `validation` conditions.
- **Frozen sensors:** in some motors another protection answered first (overcurrent, open phase or current sum). The output was disabled in all of them; which protection answers is reported, not required.
- **Link loss:** the trip latches 200 periods (20 ms) after the last message and starts the ramp; the output goes off when the motor stops, at worst 0.33 s later (decision L10, closed by T2: see `t2_braking.md`).

## Software in the loop, on `foc`

| Topology | Conditions | Worst speed error / E3 limit | Trips |
|---|---|---|---|
| T1 | 10 | 0.22 | 0 |
| T2 | 10 | 0.25 | 0 |
| T3 | 10 | 0.22 | 0 |

Link delay, jitter and loss are assumed. With the C2000's link cut, the output went off and stayed off in 3 of 3 runs; without the Raspberry Pi the ESP32-S3 asked for zero speed and nothing tripped.
