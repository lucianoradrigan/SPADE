# W12: the wiring of the boards, K23 and K24

**SIMULATED.** Command: `python -m experiments.motor_twin.w12_wiring` · code at `ae303ba` · data: [`w12_wiring.json`](w12_wiring.json)

- K23: **pass**
- K24: **pass**

| ID and graphics mode | Measured | Limit |
|---|---|---|
| K23, chosen by Chrome | 79 wires, at most 0.50 mm from their connector; 9 places of a connector, at most 0.95 mm from the board; 0 of 1083 frames with the cables of another board | ≤ 1 mm; 0 |
| K24, chosen by Chrome | c2000 59.9 (5th percentile 59.9); esp32s3 59.9 (5th percentile 59.9); rpi5 59.9 (5th percentile 59.9); during 20 changes 59.9 (5th percentile 59.5) frames/s; geometries 277 → 277, textures 33 → 33; heap 44.9 → 45.4 MB; 0 errors; 1 different hash(es) | median ≥ 50; same; ≤ +10 %; 0; 1 |
| K23, Vulkan | 79 wires, at most 0.50 mm from their connector; 9 places of a connector, at most 0.95 mm from the board; 0 of 1083 frames with the cables of another board | ≤ 1 mm; 0 |
| K24, Vulkan | c2000 59.9 (5th percentile 59.9); esp32s3 59.9 (5th percentile 59.5); rpi5 59.9 (5th percentile 59.9); during 20 changes 59.9 (5th percentile 59.5) frames/s; geometries 277 → 277, textures 33 → 33; heap 38.0 → 38.0 MB; 0 errors; 1 different hash(es) | median ≥ 50; same; ≤ +10 %; 0; 1 |

The wiring is a drawing. No wire has a pin or a signal, and it is not a guide to connect a real board.
