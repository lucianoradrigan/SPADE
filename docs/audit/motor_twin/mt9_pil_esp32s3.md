# MT9 — emulated processor-in-the-loop, ESP32-S3

**SIMULATED.** Command: `python -m experiments.motor_twin.mt9_pil <staged esp32s3 folder>` · code at `3343609+uncommitted` · data: [`mt9_pil_esp32s3.json`](mt9_pil_esp32s3.json)

**Emulated firmware (QEMU).** QEMU does not reproduce the timing of the chip: no latency is reported.

| ID | Measured | Limit | Result |
|---|---|---|---|
| C3 | 7.2e-07 per unit of V_dc/√3, worst of 2,000 control periods (start-up, load step, speed reversal); 0 different enable words | 1e-5 | **pass** |
| D3 | detector: score error 4.8e-07 against the C detector on the PC, 0 different alarms, in 640 windows of 40 simulated machines (320 scored, 320 by the network, 159 alarms) | 1e-5; 0 | **pass** |

- The binary is the one a board would get: application image of 179,248 bytes, built in `espressif/idf@sha256:a9231d0697ab8f7517cc072e93b7c83e04907bfbfba80b6440d7dbbf90665cf2` with 0 compiler warnings in SPADE's code, without network.
- The vectors go in and the answers come out through UART0, while the 1 ms and the 100 ms tasks run. The 1 ms task had run 26,679 times and the 100 ms task 267 times at the end.
- **Not executed on a board.** The pins of the link to the C2000 are not assigned.
