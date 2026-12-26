# MT9 — emulated processor-in-the-loop, ESP32-S3

**SIMULATED.** Command: `python -m experiments.motor_twin.mt9_pil <staged esp32s3 folder>` · code at `0ccb7de+uncommitted` · data: [`mt9_pil_esp32s3.json`](mt9_pil_esp32s3.json)

**Emulated firmware (QEMU).** QEMU does not reproduce the timing of the chip: no latency is reported.

| ID | Measured | Limit | Result |
|---|---|---|---|
| C3 | 7.2e-07 per unit of V_dc/√3, worst of 2,000 control periods (start-up, load step, speed reversal); 0 different enable words | 1e-5 | **pass** |

- The binary is the one a board would get: application image of 13,760 bytes, built in `espressif/idf@sha256:a9231d0697ab8f7517cc072e93b7c83e04907bfbfba80b6440d7dbbf90665cf2` with 0 compiler warnings in SPADE's code, without network.
- The vectors go in and the answers come out through UART0, while the 1 ms and the 100 ms tasks run. Counters after the replay: {'reference_runs': 13126, 'reference_late': 33, 'detector_runs': 132, 'windows_seen': 0, 'link_rejected': 0, 'build_mode': 0, 'detector_score': -1.0}.
- **Not executed on a board.** The pins of the link to the C2000 are not assigned.
