# MT11b — inventory of the 3D models

**SIMULATED.** Command: `python -m experiments.motor_twin.mt11b_models` · code at `47f23d1+uncommitted` · data: [`mt11b_models.json`](mt11b_models.json)

The five files are byte-identical to the delivered ones, under 3 MB each, with no reference to outside files: **yes**.

| File | Bytes | Nodes | Box, mm (x × y × z) | Missing nodes | Licence | SHA-256 (start) |
|---|---|---|---|---|---|---|
| `motor_industrial.glb` | 2,445,216 | 14 | 507 × 332 × 268 | none | MIT, (c) 2026 Luciano Radrigan | `e0c96810fc4ca2f0` |
| `drive_vfd.glb` | 1,083,016 | 23 | 171 × 386 × 211 | none | MIT, (c) 2026 Luciano Radrigan | `b1ec0f1a75557ca4` |
| `control_c2000.glb` | 1,404,980 | 12 | 130 × 13 × 59 | none | MIT, (c) 2026 Luciano Radrigan | `28edfc880cdf6940` |
| `control_esp32s3.glb` | 610,376 | 10 | 27 × 16 × 69 | none | MIT, (c) 2026 Luciano Radrigan | `5373243fccf6b915` |
| `control_rpi5.glb` | 2,251,772 | 60 | 88500 × 18977 × 57628 | none | MIT, (c) 2026 Raspberry Pi Ltd | `f497730f63f8026c` |

- **Rotor:** separate node `rotor`; the shaft end is 0.000 mm away from its local X axis, the spin axis.
- **Raspberry Pi 5:** its CAD has its own scale; the scene fits its long side to 88 mm (`configs/motor_twin/scene.yaml`).
- **Illustrative.** The motor model is a generic 132M frame. The profile is a 400 A traction motor: the model does not represent its size.
- `three.js` 0.188.0 (MIT) is one local file, `three.bundle.min.js`, SHA-256 `ea9f1f08a638c9fe`; how it was made: `assets/motor_twin_src/three_bundle_entry.js`.
