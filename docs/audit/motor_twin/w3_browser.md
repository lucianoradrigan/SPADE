# W3: the engine in the browser

**SIMULATED.** Command: `python -m experiments.motor_twin.w3_browser` · code at `8fc3617` · data: [`w3_browser.json`](w3_browser.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| K2 | 30 of 30 conditions with the same 11276 bytes of state after 10 s | 30 of 30 | **pass** |
| K7, browser | 159 times real time; 1 h of motor in 22.7 s, with a machine load of 2 on 12 cores | 50 times; 60 s | **pass** |

Chrome 159.0.8154.58, in a Web Worker, with the committed `testbench.wasm` (45863 bytes, SHA-256 37b50e1e10da…). K2 has noise, the three topologies and the cycle of faults at 5 s; 10 of its conditions are repeated with the start with alignment of X1 (10 find the angle); 6 of its runs end tripped, as they should. The state is compared byte by byte without the one pointer of the controller.
