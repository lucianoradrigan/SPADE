# W2: return to an instant

**SIMULATED.** Command: `python -m experiments.motor_twin.w2_return` · code at `914b942+uncommitted` · data: [`w2_return.json`](w2_return.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| K5 | 20 of 20 random instants with the same bits as the run | 20 of 20 | **pass** |

A run of 1203 s (S5, three boards, noise, a sensor fault at 60 s and a link cut of 20 ms) keeps 376 saved points. Going back computes at most 31321 periods and took 24 ms at most. The run itself is not changed by looking back.
