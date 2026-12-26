# MT8 — board adapters

**SIMULATED.** Command: `python -m experiments.motor_twin.mt8_targets <artifact folder>` · code at `0ccb7de+uncommitted` · data: [`mt8_targets.json`](mt8_targets.json)

Artifact `foc-8d02a52baf63` (foc, 0 MAC).

| Board | Level, computed | Steps |
|---|---|---|
| TI LAUNCHXL-F28379D | **Cross-compiled** | Host-tested: yes (replay on the PC: largest duty error 0.000e+00); Cross-compiled: yes (cl2000 builds and links replay and dryrun; flash 27,320 B, RAM 2,862 B in dryrun); Board-measured: no (not executed) |
| Espressif ESP32-S3 | **Described** | Host-tested: no (not executed); Cross-compiled: no (not executed); Emulated: no (not executed); Board-measured: no (not executed) |
| Raspberry Pi 5 | **Host-tested** | Host-tested: yes (supervisor self-test and core replay on a PC: largest duty error 0.0e+00); Cross-compiled: no (not executed); Board-measured: no (not executed) |

| C2000 binary | Flash | RAM (with a 1,792-byte stack) |
|---|---|---|
| `replay` | 129,810 B | 2,702 B |
| `dryrun` | 27,320 B | 2,862 B |

The `replay` flash includes the reference vectors. Maps: `docs/audit/motor_twin/maps/`.

- **No board was connected, flashed or energized.** There is no measured time on any of them.
- **C2000:** every driverlib call exists in the installed SDK, because the project compiles and links against it. ADC channels, scales and dead time in `board_map.h` are placeholders: no power stage is defined.
- **ESP32-S3:** the UART pins of the link are not assigned.
- **Raspberry Pi 5:** `aarch64` build and timing **not executed**: this machine has no arm64 containers.
