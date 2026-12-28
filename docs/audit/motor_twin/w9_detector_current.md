# W9: the detector by current, K18 (AI-N88)

**SIMULATED.** Command: `python -m experiments.motor_twin.w9_detector_current --final` · code at `a9dc84a` · data: [`w9_detector_current.json`](w9_detector_current.json)

| i_q | Healthy machines | Windows | False alarms (95 % interval) | Machines with one | Limit |
|---|---|---|---|---|---|
| 0–3 A | 352 | 3428 | 902: 26.3 % (24.9–27.8) | 193 | reported |
| 3–6 A | 365 | 3446 | 435: 12.6 % (11.6–13.8) | 122 | reported |
| 6–10 A | 369 | 3466 | 164: 4.7 % (4.1–5.5) | 54 | reported |
| 10–15 A | 365 | 3476 | 62: 1.8 % (1.4–2.3) | 28 | ≤ 2 %, ≥ 300 machines |
| 15–20 A | 357 | 3449 | 28: 0.8 % (0.6–1.2) | 16 | ≤ 2 %, ≥ 300 machines |
| 20–30 A | 368 | 3573 | 11: 0.3 % (0.2–0.6) | 8 | ≤ 2 %, ≥ 300 machines |
| > 30 A | 369 | 3662 | 0: 0.0 % (0.0–0.1) | 0 | ≤ 2 %, ≥ 300 machines |

Detected in the five windows after the fault, % of the machines (95 % interval):

| Fault (severity of section 2) | 0–3 A | 3–6 A | 6–10 A | 10–15 A | 15–20 A | 20–30 A | > 30 A |
|---|---|---|---|---|---|---|---|
| current gain | 48.4 % (43.1–53.7) | 56.3 % (51.1–61.4) | 64.8 % (59.7–69.7) | 77.7 % (73.0–81.8) | 81.2 % (76.8–85.0) | 86.3 % (82.3–89.5) | 98.6 % (96.8–99.4) |
| current offset | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 99.4 % (98.0–99.8) | 99.5 % (98.0–99.9) |
| demagnetization | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 99.5 % (98.0–99.9) |
| encoder offset | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 99.5 % (98.0–99.9) |
| mechanical ripple | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (99.0–100.0) |
| open phase | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (98.9–100.0) | 100.0 % (97.8–100.0) | 100.0 % (34.2–100.0) |
| resistance asymmetry | 43.7 % (38.5–49.0) | 25.0 % (20.7–29.8) | 16.4 % (12.9–20.7) | 22.0 % (18.0–26.7) | 29.2 % (24.6–34.2) | 48.2 % (43.0–53.4) | 94.0 % (91.1–96.0) |

Runs that the protections stopped before five windows and without a detection, not counted above: open_phase 547. Machines without 10 healthy windows: 0.

K18: **pass**. By the decision written before measuring, the limit is **10 A** of |i_q| for the whole page and the bench. The network and its thresholds did not change: AI-N88 is mitigated, not corrected.
