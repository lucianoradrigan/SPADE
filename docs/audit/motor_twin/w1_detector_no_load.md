# W1: the detector without load (AI-N88)

**SIMULATED.** Command: `python -m experiments.motor_twin.w1_detector_no_load` · code at `8f944bb+uncommitted` · data: [`w1_detector_no_load.json`](w1_detector_no_load.json)

| Load | Healthy runs | Runs with a false alarm | Windows | Over the limit |
|---|---|---|---|---|
| 0 N·m | 8 | 6 | 248 | 36 (14.5 %) |
| 5 N·m | 8 | 0 | 248 | 0 (0.0 %) |
| 20 N·m | 8 | 0 | 248 | 0 (0.0 %) |
| 60 N·m | 8 | 0 | 248 | 0 (0.0 %) |

**Exploratory**, not a criterion: a few runs with seeds of `tuning`, sensors in the middle of their ranges. It shows where the false alarms are, not their rate.

The rate published for the detector (0.6 % of windows on `faults_test`) is an average over loads from 0 to 70 % of the torque: almost no condition there has zero load, so this was hidden. The detector was not changed. The test bench has no opinion below 30 A of i_q, out of 20–280 rad/s, or while the operating point changes, and says so.
