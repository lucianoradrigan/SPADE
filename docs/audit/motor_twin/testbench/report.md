# Test bench: testbench-001 · S5 · 0:03:24.68

**SIMULATED.** No motor, no bench and no board took part.

## Conditions

| | |
|---|---|
| Mode | S5 · start, load and electric braking |
| Length | 0:03:24.68 (h:mm:ss) |
| Boards | T2 |
| Control | speed |
| Supply | a capacitor, and a source that absorbs nothing |
| Braking resistor | connected |
| Source voltage | 100 % of nominal |
| Slow ageing | none |
| Noise of the sensors | seed 0 |
| Start | the absolute angle is assumed known |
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
| Trips during the run | open phase at 0:03:22.50 |
| Trips active at the end | none |
| Windows of the detector | 787, 0 over 1 (AI SUGGESTION — REQUIRES VERIFICATION) |

## Events

| Time (h:mm:ss) | Event |
|---|---|
| 0:00:00.05 | power on |
| 0:00:01.20 | ready |
| 0:00:01.28 | run |
| 0:00:01.28 | segment 1, cycle 1 |
| 0:00:01.28 | detector reference |
| 0:00:01.78 | detector reference |
| 0:00:01.85 | resistor on |
| 0:00:02.28 | segment 2, cycle 1 |
| 0:00:02.48 | detector reference |
| 0:00:11.00 | detector reference |
| 0:00:11.28 | segment 3, cycle 1 |
| 0:00:11.36 | resistor on |
| 0:00:11.78 | detector reference |
| 0:00:12.28 | segment 4, cycle 1 |
| 0:00:21.28 | segment 1, cycle 2 |
| 0:00:21.78 | detector reference |
| 0:00:21.85 | resistor on |
| 0:00:22.28 | segment 2, cycle 2 |
| 0:00:22.48 | detector reference |
| 0:00:31.28 | segment 3, cycle 2 |
| 0:00:31.36 | resistor on |
| 0:00:31.78 | detector reference |
| 0:00:32.28 | segment 4, cycle 2 |
| 0:00:41.28 | segment 1, cycle 3 |
| 0:00:41.78 | detector reference |
| 0:00:41.85 | resistor on |
| 0:00:42.28 | segment 2, cycle 3 |
| 0:00:42.48 | detector reference |
| 0:00:51.28 | segment 3, cycle 3 |
| 0:00:51.36 | resistor on |
| 0:03:22.50 | fault injected: open phase |
| 0:03:22.50 | trip: open phase |
| 0:03:24.68 | rearm |

The run recorded 103 events and the JSON has them all. After the first 30, the table leaves out 31 changes of segment, 24 references of the detector, 15 times the braking resistor came on.

## What is assumed

- the whole bench: supply, capacitance, braking resistor, load machine, holding brake and links (configs/motor_twin/testbench/rig.yaml)
- the thermal parameters of the motor: every temperature is uncalibrated
- sensor offsets, gains and noise

## What is not modelled

- vibration (the accelerometer of the bench shows "not modelled")
- switching of the inverter and its ripple: the model is averaged
- axial and radial forces, and the flexibility of the shaft
- alignment of the encoder: the absolute angle is assumed known, except in a run with the start with alignment, which is a study and is not in the firmware
- time the C2000 needs for each step: not measured here

## To repeat it

The setup, the seed and the 4 commands with their period are in the JSON file; `driveflow.twin.testbench.runner.reproduce` runs them again and compares the final state.

- Repetition: not checked
- Final state: `521a4e9c352435dd` after 2046817 periods of 100 µs
- Engine: `93066bd2dc1c6f84`; C sources of the controller: `2db4b8fbe2ff92fb`
