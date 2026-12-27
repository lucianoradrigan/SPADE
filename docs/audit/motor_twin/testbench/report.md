# Test bench: testbench-001 · S5 · 0:03:24.70

**SIMULATED.** No motor, no bench and no board took part.

## Conditions

| | |
|---|---|
| Mode | S5 · start, load and electric braking |
| Length | 0:03:24.70 (h:mm:ss) |
| Boards | T2 |
| Control | speed |
| Supply | a capacitor, and a source that absorbs nothing |
| Braking resistor | connected |
| Source voltage | 100 % of nominal |
| Slow ageing | none |
| Noise of the sensors | seed 0 |
| State at the end | ready |

The letters S are inspired by the duty types of IEC 60034-1; nothing is certified.

## Segments

| # | Seconds | Value | Load (N·m) | Kind | Ramp (s) |
|---|---|---|---|---|---|
| 1 start | 1 | 250 | 0 | opposing | 0.3 |
| 2 load | 9 | 250 | 100 | opposing | 0.2 |
| 3 brake | 1 | 0 | 0 | opposing | 0.1 |
| 4 rest | 9 | 0 | 0 | opposing | 0 |

## Results

| | |
|---|---|
| Highest and lowest speed | 254.3 rad/s, -4.3 rad/s |
| Highest current | 187.9 A |
| Highest torque | 106.9 N·m |
| Highest bus voltage | 368.0 V |
| Highest winding temperature, uncalibrated | 52.1 °C |
| Highest housing temperature, uncalibrated | 43.1 °C |
| Highest resistor temperature, assumed | 47.1 °C |
| Energy from the source | 654.6 Wh |
| Energy returned by braking | 5.8 Wh |
| Energy burnt in the resistor | 5.2 Wh |
| Copper losses | 25.1 Wh |
| Energy taken by the load | 622.9 Wh |
| Trips | none |
| Windows of the detector | 787, 0 over 1 (AI SUGGESTION — REQUIRES VERIFICATION) |

## Events

| Time (h:mm:ss) | Event |
|---|---|
| 0:00:00.05 | power on |
| 0:00:01.20 | ready |
| 0:00:01.25 | run |
| 0:00:01.25 | segment 1, cycle 1 |
| 0:00:01.25 | detector reference |
| 0:00:01.75 | detector reference |
| 0:00:01.82 | resistor on |
| 0:00:02.25 | segment 2, cycle 1 |
| 0:00:02.45 | detector reference |
| 0:00:11.00 | detector reference |
| 0:00:11.25 | segment 3, cycle 1 |
| 0:00:11.33 | resistor on |
| 0:00:11.75 | detector reference |
| 0:00:12.25 | segment 4, cycle 1 |
| 0:00:21.25 | segment 1, cycle 2 |
| 0:00:21.75 | detector reference |
| 0:00:21.82 | resistor on |
| 0:00:22.25 | segment 2, cycle 2 |
| 0:00:22.45 | detector reference |
| 0:00:31.25 | segment 3, cycle 2 |
| 0:00:31.33 | resistor on |
| 0:00:31.75 | detector reference |
| 0:00:32.25 | segment 4, cycle 2 |
| 0:00:41.25 | segment 1, cycle 3 |
| 0:00:41.75 | detector reference |
| 0:00:41.82 | resistor on |
| 0:00:42.25 | segment 2, cycle 3 |
| 0:00:42.45 | detector reference |
| 0:00:51.25 | segment 3, cycle 3 |
| 0:00:51.33 | resistor on |
| 0:00:51.75 | detector reference |
| 0:00:52.25 | segment 4, cycle 3 |
| 0:01:01.25 | segment 1, cycle 4 |
| 0:01:01.75 | detector reference |
| 0:01:01.82 | resistor on |
| 0:01:02.25 | segment 2, cycle 4 |
| 0:01:02.45 | detector reference |
| 0:01:11.25 | segment 3, cycle 4 |
| 0:01:11.33 | resistor on |
| 0:01:11.75 | detector reference |
| 0:01:12.25 | segment 4, cycle 4 |
| 0:01:21.25 | segment 1, cycle 5 |
| 0:01:21.75 | detector reference |
| 0:01:21.82 | resistor on |
| 0:01:22.25 | segment 2, cycle 5 |
| 0:01:22.45 | detector reference |
| 0:01:31.25 | segment 3, cycle 5 |
| 0:01:31.33 | resistor on |
| 0:01:31.75 | detector reference |
| 0:01:32.25 | segment 4, cycle 5 |
| 0:01:41.25 | segment 1, cycle 6 |
| 0:01:41.75 | detector reference |
| 0:01:41.82 | resistor on |
| 0:01:42.25 | segment 2, cycle 6 |
| 0:01:42.45 | detector reference |
| 0:01:51.25 | segment 3, cycle 6 |
| 0:01:51.33 | resistor on |
| 0:01:51.75 | detector reference |
| 0:01:52.25 | segment 4, cycle 6 |
| 0:02:01.25 | segment 1, cycle 7 |
| 0:02:01.75 | detector reference |
| 0:02:01.82 | resistor on |
| 0:02:02.25 | segment 2, cycle 7 |
| 0:02:02.45 | detector reference |
| 0:02:11.25 | segment 3, cycle 7 |
| 0:02:11.33 | resistor on |
| 0:02:11.75 | detector reference |
| 0:02:12.25 | segment 4, cycle 7 |
| 0:02:21.25 | segment 1, cycle 8 |
| 0:02:21.75 | detector reference |
| 0:02:21.82 | resistor on |
| 0:02:22.25 | segment 2, cycle 8 |
| 0:02:22.45 | detector reference |
| 0:02:31.25 | segment 3, cycle 8 |
| 0:02:31.33 | resistor on |
| 0:02:31.75 | detector reference |
| 0:02:32.25 | segment 4, cycle 8 |
| 0:02:41.25 | segment 1, cycle 9 |
| 0:02:41.75 | detector reference |
| 0:02:41.82 | resistor on |
| 0:02:42.25 | segment 2, cycle 9 |
| 0:02:42.45 | detector reference |
| 0:02:51.25 | segment 3, cycle 9 |
| 0:02:51.33 | resistor on |
| 0:02:51.75 | detector reference |
| 0:02:52.25 | segment 4, cycle 9 |
| 0:03:01.25 | segment 1, cycle 10 |
| 0:03:01.75 | detector reference |
| 0:03:01.82 | resistor on |
| 0:03:02.25 | segment 2, cycle 10 |
| 0:03:02.45 | detector reference |
| 0:03:11.25 | segment 3, cycle 10 |
| 0:03:11.33 | resistor on |
| 0:03:11.75 | detector reference |
| 0:03:12.25 | segment 4, cycle 10 |
| 0:03:21.25 | segment 1, cycle 11 |
| 0:03:21.75 | detector reference |
| 0:03:21.82 | resistor on |
| 0:03:22.25 | segment 2, cycle 11 |
| 0:03:22.45 | detector reference |
| 0:03:22.47 | fault injected: open phase |
| 0:03:22.48 | trip: open phase |
| 0:03:24.70 | rearm |

## What is assumed

- the whole bench: supply, capacitance, braking resistor, load machine, holding brake and links (configs/motor_twin/testbench/rig.yaml)
- the thermal parameters of the motor: every temperature is uncalibrated
- sensor offsets, gains and noise

## What is not modelled

- vibration (the accelerometer of the bench shows "not modelled")
- switching of the inverter and its ripple: the model is averaged
- axial and radial forces, and the flexibility of the shaft
- alignment of the encoder: the absolute angle is assumed known
- time the C2000 needs for each step: not measured here

## To repeat it

The setup, the seed and the 4 commands with their period are in the JSON file; `driveflow.twin.testbench.runner.reproduce` runs them again and compares the final state.

- Repetition: not checked
- Final state: `38b1aaf6e5a7a9e4` after 2047013 periods of 100 µs
- Engine: `0997066aed63a23b`; C sources of the controller: `2db4b8fbe2ff92fb`
