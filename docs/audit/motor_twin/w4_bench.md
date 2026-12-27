# W4: the test bench in the browser

**SIMULATED.** Command: `python -m experiments.motor_twin.w4_bench --only k8 k11 k12` · code at `983da37` · data: [`w4_bench.json`](w4_bench.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| K8 | 60 of 60 instants with every text equal to the native engine; rotor angle, at most 0° apart | all; ≤ 0.1° | **pass** |
| K11 | 100 of 100 conditions: open in the next period, still without rearm and without run, 0 trips after | all | **pass** |
| K12 | 0 of 124 requests outside this computer | 0 | **pass** |

K8 replays in the native engine the commands the page recorded, up to the instant shown, and writes the texts again in Python. In the first measurement one text of 60 differed (125 and 124 for a reference of exactly 124.5): the checker rounded a tie to the even digit and the browser away from zero. The checker was corrected, not the page or the limit, and everything was measured again. Ten instants of each run are of the slow motion (1:100) while it plays and ten of the timeline.
