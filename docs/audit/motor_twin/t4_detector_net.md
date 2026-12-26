# T4 — the detector network in C

**SIMULATED.** Command: `python -m experiments.motor_twin.t4_detector windows && python -m experiments.motor_twin.t4_detector report` · code at `3343609+uncommitted` · data: [`t4_detector_net.json`](t4_detector_net.json)

Criteria: [`criteria.md`](criteria.md), section 5.4, committed at `b596f4f` before this code. The network is the one frozen in MT7 (seed 0, 1,584 MAC, float32 in C); it was not trained again and `faults_test` was not used.

| ID | Measured on 2,000 `faults_validation` episodes | Limit | Result |
|---|---|---|---|
| D1 | largest error of the score 1.9e-06, 0 different alarms in 16,000 windows | 1e-5; 0 | **pass** |
| D2 | with the windows also computed in C: largest error 7.4e-04, 1 different alarms | reported | — |
| D3 | ESP32-S3 binary in QEMU: see [`mt9_pil_esp32s3.md`](mt9_pil_esp32s3.md) | 1e-5; 0 | see there |

- **The first version in C did not pass D1:** 2.4e-05 on these same windows. It subtracted the healthy reference from large means in float32. The features are now computed from differences; the network, its threshold and the limit are the same.
- **D2, one alarm that differs:** the accumulator adds 1,000 samples in float32, so its windows are not those of Python to the last digit. The limit of D1 is for the detector on the same windows.
- The scored window closest to its threshold is 3.3e-05 away from it.
- **Backup.** The thresholds in C differ from Python by at most 1.0e-06 (relative), with 0 different alarms. They answer when the artifact has no network or when the network gives no finite number.
- **The C detector says nothing** in the first 8 windows of every episode: confirmed.

## Rates of the C network, next to those of MT7 on the same partition

A check of the port, not a new measurement of criterion F1.

| | MT7, Python | T4, C |
|---|---|---|
| False alarms, healthy windows | 0.60 % | 0.61 % |
| `current_gain` detected in 5 windows | 99.30 % | 99.30 % |
| `current_offset` detected in 5 windows | 100.00 % | 100.00 % |
| `demagnetization` detected in 5 windows | 100.00 % | 100.00 % |
| `encoder_offset` detected in 5 windows | 100.00 % | 100.00 % |
| `mechanical_ripple` detected in 5 windows | 100.00 % | 100.00 % |
| `open_phase` detected in 5 windows | 100.00 % | 100.00 % |
| `resistance_asymmetry` detected in 5 windows | 95.77 % | 95.77 % |

## Margin of criterion F1

In resistance asymmetry the network detected 92.3 % on `faults_test` (131 of 142), with a 95 % interval of 86.7 to 95.6 %. It meets F1 (≥ 90 %) by its point value; the lower end of the interval is below 90 %.

The output is an *AI SUGGESTION — REQUIRES VERIFICATION* and is not connected to any trip. It was measured with the designed FOC, at a constant operating point.
