# W8: the change of board in the test bench, K14 to K17

**SIMULATED.** Command: `python -m experiments.motor_twin.w8_boards` · code at `30abd28` · data: [`w8_boards.json`](w8_boards.json)

- K14: **pass**
- K15: **pass**
- K16: **pass**
- K17: **pass**

| ID and graphics mode | Measured | Limit |
|---|---|---|
| K14, chosen by Chrome | c2000 59.9 (5th percentile 59.9); esp32s3 59.9 (5th percentile 59.9); rpi5 59.9 (5th percentile 59.9); during 20 changes 59.9 (5th percentile 59.9) frames/s | median ≥ 50 |
| K15, chosen by Chrome | geometries 273 → 273, textures 33 → 33, heap 43.8 → 44.0 MB, 0 errors | same; ≤ +10 %; 0 |
| K16, chosen by Chrome | 51.1 s of simulation: 1 different hash(es) with the three boards; native engine the same | 1; the same |
| K17, chosen by Chrome | 0 of 240 frames | 0 |
| K14, Vulkan | c2000 59.9 (5th percentile 59.9); esp32s3 59.9 (5th percentile 59.9); rpi5 59.9 (5th percentile 59.9); during 20 changes 59.9 (5th percentile 59.9) frames/s | median ≥ 50 |
| K15, Vulkan | geometries 273 → 273, textures 33 → 33, heap 36.7 → 36.9 MB, 0 errors | same; ≤ +10 %; 0 |
| K16, Vulkan | 51.1 s of simulation: 1 different hash(es) with the three boards; native engine the same | 1; the same |
| K17, Vulkan | 0 of 240 frames | 0 |

- chosen by Chrome: ANGLE (NVIDIA Corporation, NVIDIA GeForce RTX 5060 Ti/PCIe/SSE2, OpenGL ES 3.2), canvas 2232×1240, high quality.
- Vulkan: ANGLE (NVIDIA, Vulkan 1.4.329 (NVIDIA NVIDIA GeForce RTX 5060 Ti (0x00002D04)), NVIDIA), canvas 1116×620, high quality.
- The board is a choice of the view: nothing is sent to the engine when it changes inside the same set-up.
