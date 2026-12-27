# Test bench: testbench-001 · S5 · 0:03:24.74

**SIMULATED.** No motor, no bench and no board took part.

## Conditions

| | |
|---|---|
| Mode | S5 · start, load and electric braking |
| Length | 0:03:24.74 (h:mm:ss) |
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
| Highest current | 188.0 A |
| Highest torque | 106.9 N·m |
| Highest bus voltage | 368.0 V |
| Highest winding temperature, uncalibrated | 52.1 °C |
| Highest housing temperature, uncalibrated | 43.1 °C |
| Highest resistor temperature, assumed | 47.1 °C |
| Energy from the source | 654.8 Wh |
| Energy returned by braking | 5.8 Wh |
| Energy burnt in the resistor | 5.3 Wh |
| Copper losses | 25.1 Wh |
| Energy taken by the load | 623.1 Wh |
| Trips during the run | open phase at 0:03:22.50 |
| Trips active at the end | none |
| Windows of the detector | 787, 0 over 1 (AI SUGGESTION — REQUIRES VERIFICATION) |

## Events

| Time (h:mm:ss) | Event |
|---|---|
| 0:00:00.03 | power on |
| 0:00:01.18 | ready |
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
| 0:03:22.49 | fault injected: open phase |
| 0:03:22.50 | trip: open phase |
| 0:03:24.74 | rearm |

The run recorded 103 events and the JSON has them all. After the first 30, the table leaves out 31 changes of segment, 24 references of the detector, 15 times the braking resistor came on.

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
- Final state: `712b42a56ebcb581` after 2047396 periods of 100 µs
- Engine: `0997066aed63a23b`; C sources of the controller: `2db4b8fbe2ff92fb`
