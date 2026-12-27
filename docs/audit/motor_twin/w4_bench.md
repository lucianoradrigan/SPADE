# W4: the test bench in the browser

**SIMULATED.** Command: `python -m experiments.motor_twin.w4_bench --only k8 k9` · code at `6e71650` · data: [`w4_bench.json`](w4_bench.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| K8 | 60 of 60 instants with every text equal to the native engine; rotor angle, at most 0° apart | all; ≤ 0.1° | **pass** |
| K9 | median 59.9 frames/s, 5th percentile 30.0 | ≥ 50; ≥ 30 | **pass** |
| K10 | heap -1.8 % from minute 2 to minute 10; 0 errors in the console | ≤ +10 %; 0 | **pass** |
| K11 | 100 of 100 conditions: open in the next period, still without rearm and without run, 0 trips after | all | **pass** |
| K12 | 0 of 124 requests outside this computer | 0 | **pass** |

K8 replays in the native engine the commands the page recorded, up to the instant shown, and writes the texts again in Python. In the first measurement one text of 60 differed (125 and 124 for a reference of exactly 124.5): the checker rounded a tie to the even digit and the browser away from zero. The checker was corrected, not the page or the limit, and everything was measured again. Ten instants of each run are of the slow motion (1:100) while it plays and ten of the timeline.
K9 ran on ANGLE (NVIDIA, Vulkan 1.4.329 (NVIDIA NVIDIA GeForce RTX 5060 Ti (0x00002D04)), NVIDIA), canvas of 1116×620, high quality; load average 20.7 on 12 cores.
K10 simulated 9.4 h of S5 on three boards. Heap after collection, by minute: 35.3, 35.8, 35.7, 35.7, 34.9, 35.2, 35.2, 35.2, 35.0, 35.2 MB.
