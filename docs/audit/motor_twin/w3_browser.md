# W3: the engine in the browser

**SIMULATED.** Command: `python -m experiments.motor_twin.w3_browser` · code at `7ee6b2c` · data: [`w3_browser.json`](w3_browser.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| K2 | 20 of 20 conditions with the same 11132 bytes of state after 10 s | 20 of 20 | **pass** |
| K7, browser | 158 times real time; 1 h of motor in 22.7 s, with a machine load of 3 on 12 cores | 50 times; 60 s | **pass** |

Chrome 159.0.8154.58, in a Web Worker, with the committed `testbench.wasm` (42357 bytes, SHA-256 f4161e058c90…). K2 has noise, the three topologies and the cycle of faults at 5 s; 4 of its runs end tripped, as they should. The state is compared byte by byte without the one pointer of the controller.
