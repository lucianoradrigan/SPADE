# U4 — gate 1 with other encoders

**SIMULATED.** Command: `python -m experiments.motor_twin.u4_encoder report` · code at `96e459d` · data: [`u4_encoder.json`](u4_encoder.json)

Definition: [`criteria.md`](criteria.md), section 5.7, committed before running it. Designed FOC, Python, 1,000 `validation` conditions, all non-idealities on. The gains and the speed observer are the same with the three encoders.

| | 4,000 counts | 10,000 counts | 16,384 counts | Limit |
|---|---|---|---|---|
| E1, divergences | 0: **pass** | 0: **pass** | 0: **pass** | 0 |
| E2, largest true current | 254.9 A: **pass** | 254.9 A: **pass** | 254.7 A: **pass** | 276 A in 100 % |
| E3, speed error inside max(2 %, 2 rad/s) | 100.00 %: **pass** | 100.00 %: **pass** | 100.00 %: **pass** | ≥ 99 % |
| E4, i_q ripple under 12 A | 100.00 %, worst 8.3 A: **pass** | 100.00 %, worst 4.6 A: **pass** | 100.00 %, worst 5.0 A: **pass** | ≥ 99 % |
| E5, hottest winding, **uncalibrated** | 81 °C: **pass** | 81 °C: **pass** | 81 °C: **pass** | 155 °C in 100 % |
| Median i_q ripple | 2.81 A | 2.42 A | 2.35 A | — |
| Median steady speed error | 0.035 rad/s | 0.030 rad/s | 0.029 rad/s | — |
| Median current tracking error, RMS | 6.36 A | 6.15 A | 6.12 A | — |
| Median speed error after the load step, RMS | 2.00 rad/s | 1.99 rad/s | 2.00 rad/s | — |

- **Result:** 4,000 counts meets E1–E5; 10,000 counts meets E1–E5; 16,384 counts meets E1–E5.
- **Same as gate 1 with 16,384 counts, bit by bit:** yes.
- **The default stays at 16,384 counts**, an assumption: the encoder of the bench is not chosen (`counts_per_turn: null` in `configs/motor_twin/bench/sensors.yaml`).
- **To simulate another one:** `python -m driveflow.twin run --encoder-counts 4000`, or `--encoder-counts bench` once the file has a value.
- **Not covered:** the index and the search for zero, lost counts, the C core, the detector and the braking with these encoders. The detector was trained with 16,384.
