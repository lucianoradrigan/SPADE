# V2 — the initial angle with an incremental encoder

**SIMULATED.** Command: `python -m experiments.motor_twin.v2_initial_angle report` · code at `23e3441+uncommitted` · data: [`v2_initial_angle.json`](v2_initial_angle.json)

Definition: [`criteria.md`](criteria.md), sections 5.9 and 5.10, committed before measuring. 1,000 machines of the new partition `startup_b` (seeds 65000–65999) per load. **This is the second version of the sequence**; the first one is at the end. Python only: **the firmware has none of this**, and `G4-alignment` stays `not_executed`. What it means for the firmware: [`motor_twin_initial_angle.md`](../../motor_twin_initial_angle.md).

`align`: a field turns the rotor to a known angle. `index`: the same, then a slow turn until the index. Loads up to 50 % of the bring-up torque (3.7 N·m).

| Load | Method | Finished, of 1,000 | Gave up | Finished with more than 5° | Median error | 95 % | Worst | Verdict |
|---|---|---|---|---|---|---|---|---|
| none | `align` | 1000 | 0 | **0** | 0.23° | 0.67° | 1.28° | **pass** |
| none | `index` | 1000 | 0 | **0** | 0.95° | 1.88° | 2.02° | **pass** |
| dry friction | `align` | 470 | 530 | **268** | 6.93° | 39.42° | 57.58° | **FAIL** |
| dry friction | `index` | 764 | 236 | **0** | 0.96° | 1.89° | 2.02° | **FAIL** |
| constant torque | `align` | 909 | 91 | **823** | 24.56° | 50.97° | 63.29° | **FAIL** |
| constant torque | `index` | 854 | 146 | **0** | 0.97° | 1.88° | 2.03° | **FAIL** |

- Passes with ≥ 99 % finished, none of them over 5° electrical, and every limit below held.
- The sequence also gives up if the rotor runs away (15 rad/s, or one electrical turn while aligning). That was in the code committed before measuring, but section 5.9 does not mention it.
- **The error of `index` is the error of the stored angle, ±2°, which is an assumption.** Nobody has commissioned an encoder.
- Reasons for giving up: dry friction, `align`: the rotor did not follow the field 529, the rotor did not settle 1; dry friction, `index`: the rotor did not follow the field 214, the rotor did not settle 1, the search took too long 21; constant torque, `align`: the rotor ran away 91; constant torque, `index`: no index in the travel allowed 35, the search took too long 20, the rotor ran away 91.

## Limits of `SAFE_BRINGUP` and movement of the shaft

| Load | Method | True current (≤ 24 A) | Speed (≤ 31.4 rad/s) | Time (≤ 10 s) | Voltage (≤ 10 %) | Furthest turn, mechanical | Furthest backwards, mechanical | Limits |
|---|---|---|---|---|---|---|---|---|
| none | `align` | 23.0 A | 9.7 rad/s | 4.05 s | 7.0 % | 97° | 86° | **pass** |
| none | `index` | 23.0 A | 9.7 rad/s | 5.53 s | 7.9 % | 467° | 86° | **pass** |
| dry friction | `align` | 23.0 A | 9.5 rad/s | 4.05 s | 6.9 % | 94° | 83° | **pass** |
| dry friction | `index` | 23.0 A | 9.5 rad/s | 6.55 s | 7.9 % | 462° | 83° | **pass** |
| constant torque | `align` | 22.9 A | 11.8 rad/s | 4.05 s | 7.1 % | 120° | 120° | **pass** |
| constant torque | `index` | 22.9 A | 20.8 rad/s | 6.55 s | 9.5 % | 474° | 433° | **pass** |

Without load, `align` turns the shaft backwards by more than 5° mechanical in 472 of 1,000 machines: it cannot know which way the rotor will go.

## By load level

| Load | Share of the bring-up torque | `align` finished | over 5° | `index` finished | over 5° |
|---|---|---|---|---|---|
| dry friction | 0–10 % | 180 of 200 | 25 | 199 of 200 | 0 |
| dry friction | 10–20 % | 93 of 183 | 49 | 174 of 183 | 0 |
| dry friction | 20–30 % | 61 of 191 | 58 | 169 of 191 | 0 |
| dry friction | 30–40 % | 78 of 229 | 78 | 156 of 229 | 0 |
| dry friction | 40–50 % | 58 of 197 | 58 | 66 of 197 | 0 |
| constant torque | 0–10 % | 200 of 200 | 114 | 200 of 200 | 0 |
| constant torque | 10–20 % | 178 of 183 | 178 | 178 of 183 | 0 |
| constant torque | 20–30 % | 176 of 191 | 176 | 176 of 191 | 0 |
| constant torque | 30–40 % | 196 of 229 | 196 | 192 of 229 | 0 |
| constant torque | 40–50 % | 159 of 197 | 159 | 108 of 197 | 0 |

Highest load level, starting from zero, under which a method still finishes in ≥ 99 % with no error over 5°: dry friction, `align`: **none of the levels**; dry friction, `index`: **10 % (0.7 N·m)**; constant torque, `align`: **none of the levels**; constant torque, `index`: **10 % (0.7 N·m)**.

## If the index does not appear

| Load | Says it has finished | Longest attempt; furthest turn of the shaft, alignment included | Why it stopped | Result |
|---|---|---|---|---|
| none | 0 of 1,000 | 5.56 s; 1.35 turns | no index in the travel allowed 1000 | **pass** |
| friction | 0 of 1,000 | 6.55 s; 1.35 turns | the rotor did not follow the field 214, the rotor did not settle 1, no index in the travel allowed 758, the search took too long 27 | **pass** |

## What the sequence needs (first 250 seeds, without load, method `align`)

| Variant | Finished | Over 5° | Worst error | True current | Why it gave up |
|---|---|---|---|---|---|
| no offset average | 161 of 250 | 59 | 13.39° | 27.3 A | the rotor did not follow the field 88, the rotor did not settle 1 |
| no damping | 0 of 250 | 0 | — | 22.7 A | the rotor did not settle 250 |
| 4000 counts | 250 of 250 | 0 | 1.06° | 23.0 A | — |
| 10000 counts | 250 of 250 | 0 | 1.04° | 23.0 A | — |

## Is 5° admissible?

E1–E5 of the designed FOC on the 1,000 `validation` conditions with that error in all of them:

| Error | E1 | E2 | E3 | E4 | E5 |
|---|---|---|---|---|---|
| +5° | 0: **pass** | 255.1: **pass** | 0.999: **pass** | 1: **pass** | 83.14: **pass** |
| -5° | 0: **pass** | 254.2: **pass** | 1: **pass** | 1: **pass** | 80.48: **pass** |

## The first version of the sequence, seeds 64000–64999

It failed the current limit: 27 of 1,000 machines without load went over 24 A. The noise of the current sensors passed through too high a gain. The second version halves the current gains and changes nothing else.

| Load | Method | Finished, of 1,000 | Over 5° | Worst error | True current | Verdict |
|---|---|---|---|---|---|---|
| none | `align` | 1000 | 0 | 1.77° | 25.6 A | **FAIL** |
| none | `index` | 1000 | 0 | 2.04° | 25.6 A | **FAIL** |
| dry friction | `align` | 457 | 253 | 58.32° | 25.0 A | **FAIL** |
| dry friction | `index` | 768 | 0 | 2.02° | 25.0 A | **FAIL** |
| constant torque | `align` | 922 | 833 | 65.39° | 24.7 A | **FAIL** |
| constant torque | `index` | 867 | 0 | 2.04° | 24.7 A | **FAIL** |

**Not covered:** cogging torque, a compliant shaft, a noisy index, a wrong phase order, the C core, a real motor.
