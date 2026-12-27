# SPADE Motor Twin: 3D models

Generic designs made for SPADE. **Illustrative: they define no motor, drive or board parameter, and they are not replicas of any product.** Units: metres. glTF: Y up.

| File | What it is | Nodes the app uses |
|---|---|---|
| `glb/motor_industrial.glb` | TEFC foot-mounted motor, IEC frame 132M main dimensions; inside: stator, 36-slot winding, 6-pole rotor with buried magnets | `rotor` (spin about its local X), `winding_u`, `winding_v`, `winding_w`, shell: `frame`, `end_shield_de`, `end_shield_nde`, `terminal_box`, `fan_cowl`; `anchor_cable`, `anchor_shaft_end` |
| `glb/drive_vfd.glb` | Wall-mounted drive, about 170 x 330 x 205 mm | `display` (own material, UV 0-1), `led_power`, `led_run`, `led_fault`, `wire_u`, `wire_v`, `wire_w`, `wire_pe`, `anchor_motor_cable`, `anchor_control` |
| `glb/control_c2000.glb` | Control board of our own layout with a TMS320F28379D-class MCU | `mcu`, `led_power`, `led_status`, `led_fault`, `anchor_pwm`, `anchor_usb`, `anchor_encoder` |
| `glb/control_esp32s3.glb` | Node board of our own layout with an ESP32-S3-class module | `module`, `led_power`, `led_status`, `anchor_link`, `anchor_usb` |
| `glb/control_rpi5.glb` | Raspberry Pi 5, official CAD converted by FirmLab (`10fefa5`) | its own names; scale it to the 85 mm board |
| `bench_frame.glb`, `bench_shaftline.glb`, `load_machine.glb`, `bench_aux.glb` | The test bench around the motor (2026-12-27). All share the origin of the motor, so none is moved | `shaftline`, `load_rotor` (spin about their local X), `torque_display`, `guard_glass`, `guard_frame`, `supply_display`, `resistor_element`, `hmi_screen`, `estop_button`, `tower_green`, `tower_amber`, `tower_red`, `accelerometer`, `encoder`, `anchor_*` |

The places of the drive, the boards, the cables and the cameras of the bench are in `configs/motor_twin/testbench/scene.yaml`.

- **Loading in three.js:** `GLTFLoader`. All use `KHR_mesh_quantization` (built in). Only the Raspberry Pi needs `MeshoptDecoder`.
- **Rebuild:** `pip install bpy==5.0.1 pillow` (Python 3.11), `python scripts/motor.py`, `drive.py`, `boards.py`, `bench.py`, then `scripts/build_glb.sh` from the folder that holds `out/` (needs `@gltf-transform/cli`). The label textures use the Inter font at the path set in `scripts/kit.py`.
- **Checked:** loaded in Chrome with three.js, no console errors and no network requests; the shaft centre stays within 0.01 mm at five angles.
- **Licence:** MIT for our models (`LICENSE`). `control_rpi5.glb` is (c) 2026 Raspberry Pi Ltd, MIT (`glb/LICENSE-control_rpi5.txt`).
