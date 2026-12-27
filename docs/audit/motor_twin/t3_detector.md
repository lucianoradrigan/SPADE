# T3 — the detector with the retuned FOC

**SIMULATED.** Command: `python -m experiments.motor_twin.t4_detector retuned` · code at `eb1cf41+uncommitted` · data: [`t3_detector.json`](t3_detector.json)

The detector was trained and calibrated with the designed FOC. This is the same frozen network, in C, watching the same 2,000 `faults_validation` machines driven by `foc_retuned`. 95 % Wilson intervals.

| | Designed FOC, network | `foc_retuned`, network | `foc_retuned`, backup thresholds |
|---|---|---|---|
| False alarms, healthy windows | 0.61 % [0.46, 0.81] | 0.65 % [0.50, 0.85] | 0.56 % [0.42, 0.75] |
| Healthy episodes with any alarm | 2.00 % [1.30, 3.07] | 2.00 % [1.30, 3.07] | 2.00 % [1.30, 3.07] |
| `current_gain` detected in 5 windows | 99.30 % [96.15, 99.88] | 98.60 % [95.04, 99.62] | 95.80 % [91.15, 98.06] |
| `current_offset` detected in 5 windows | 100.00 % [97.38, 100.00] | 99.30 % [96.15, 99.88] | 100.00 % [97.38, 100.00] |
| `demagnetization` detected in 5 windows | 100.00 % [97.38, 100.00] | 100.00 % [97.38, 100.00] | 100.00 % [97.38, 100.00] |
| `encoder_offset` detected in 5 windows | 100.00 % [97.38, 100.00] | 100.00 % [97.38, 100.00] | 100.00 % [97.38, 100.00] |
| `mechanical_ripple` detected in 5 windows | 100.00 % [97.38, 100.00] | 99.30 % [96.15, 99.88] | 100.00 % [97.38, 100.00] |
| `open_phase` detected in 5 windows | 100.00 % [97.38, 100.00] | 100.00 % [97.38, 100.00] | 100.00 % [97.38, 100.00] |
| `resistance_asymmetry` detected in 5 windows | 95.77 % [91.09, 98.05] | 95.77 % [91.09, 98.05] | 53.52 % [45.33, 61.52] |

- **False alarms with `foc_retuned`:** 0.65 %, inside the 1 % of criterion F1.
- **Faults under 90 %:** none.
- This is a measurement of a limit and not criterion F1: the partition is the one the threshold was calibrated on, with the other controller. Nothing was adjusted after seeing it.
- It holds for a constant operating point only.
