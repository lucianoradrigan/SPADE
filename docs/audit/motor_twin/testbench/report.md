# Test bench: testbench-001 · S5 · 0:03:24.68

**SIMULATED.** No motor, no bench and no board took part.

## Conditions

| | |
|---|---|
| Mode | S5 · start, load and electric braking |
| Length | 0:03:24.68 (h:mm:ss) |
| Boards | TI C2000 alone: ramp, control, protections and detector. That it does all of it in 100 µs is assumed, not measured |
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
| Energy from the source | 654.1 Wh |
| Energy returned by braking | 5.8 Wh |
| Energy burnt in the resistor | 5.2 Wh |
| Copper losses | 25.1 Wh |
| Energy taken by the load | 622.4 Wh |
| Trips during the run | open phase at 0:03:22.44 |
| Trips active at the end | none |
| Windows of the detector | 700, 0 over 1 (AI SUGGESTION — REQUIRES VERIFICATION) |

## Events

| Time (h:mm:ss) | Event |
|---|---|
| 0:00:00.04 | power on |
| 0:00:01.19 | ready |
| 0:00:01.27 | run |
| 0:00:01.27 | segment 1, cycle 1 |
| 0:00:01.84 | resistor on |
| 0:00:02.27 | segment 2, cycle 1 |
| 0:00:03.47 | detector reference |
| 0:00:11.27 | segment 3, cycle 1 |
| 0:00:11.35 | resistor on |
| 0:00:12.27 | segment 4, cycle 1 |
| 0:00:12.83 | detector reference |
| 0:00:21.27 | segment 1, cycle 2 |
| 0:00:21.84 | resistor on |
| 0:00:22.27 | segment 2, cycle 2 |
| 0:00:23.47 | detector reference |
| 0:00:31.27 | segment 3, cycle 2 |
| 0:00:31.35 | resistor on |
| 0:00:32.27 | segment 4, cycle 2 |
| 0:00:32.83 | detector reference |
| 0:00:41.27 | segment 1, cycle 3 |
| 0:00:41.84 | resistor on |
| 0:00:42.27 | segment 2, cycle 3 |
| 0:00:43.47 | detector reference |
| 0:00:51.27 | segment 3, cycle 3 |
| 0:00:51.35 | resistor on |
| 0:00:52.27 | segment 4, cycle 3 |
| 0:00:52.83 | detector reference |
| 0:01:01.27 | segment 1, cycle 4 |
| 0:01:01.84 | resistor on |
| 0:01:02.27 | segment 2, cycle 4 |
| 0:03:22.43 | fault injected: open phase |
| 0:03:22.44 | trip: open phase |
| 0:03:24.68 | rearm |

The run recorded 89 events and the JSON has them all. After the first 30, the table leaves out 28 changes of segment, 14 references of the detector, 14 times the braking resistor came on.

## What is assumed

- the whole bench: supply, capacitance, braking resistor, load machine, holding brake and links (configs/motor_twin/testbench/rig.yaml)
- the thermal parameters of the motor: every temperature is uncalibrated
- sensor offsets, gains and noise

## What is not modelled

- vibration (the accelerometer of the bench shows "not modelled")
- switching of the inverter and its ripple: the model is averaged
- axial and radial forces, and the flexibility of the shaft
- alignment of the encoder: the absolute angle is assumed known, except in a run with the start with alignment, which is a study and is not in the firmware
- time each board needs for its steps: not measured here

## To repeat it

The setup, the seed and the 4 commands with their period are in the JSON file; `driveflow.twin.testbench.runner.reproduce` runs them again and compares the final state.

- Repetition: not checked
- Final state: `db88b98dcd1bb9b5` after 2046825 periods of 100 µs
- Engine: `ae136ac0d31a44da`; C sources of the controller: `2db4b8fbe2ff92fb`
