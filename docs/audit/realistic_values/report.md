# Unusual values: results

2026-12-29, branch `feat/realistic-values`. Criteria: [`criteria.md`](criteria.md), committed in `4721b32` before the machines of R2 were
collected (one amendment, before they were seen). Numbers of R1 to R4: `PYTHONPATH=src:. python experiments/evaluate_unusual_values.py`
→ [`evaluation.json`](evaluation.json).

| # | Criterion | Result |
|---|---|---|
| R1 | Stock values and ready-made examples | 22 cases, 0 with a warning: met |
| R2 | New real machines, at most 10 % with a warning and none "unrealistic" | DC: 24 machines of 11 makers, 0 with a warning. PMSM: 26 machines of 11 makers, 0 with a warning. Met |
| R3 | A motor value wrong by 1,000 | 24 of 24 noticed: met |
| R4 | Accepting the suggestions leaves no warning | 20,000 combinations, 0 left: met |
| R5 | Never blocked, same run | `test_the_page_warns_never_blocks_and_takes_the_suggestion`, `test_an_unusual_run_is_the_same_run_as_without_the_rules`: met |
| R6 | The panel in a real browser | `tests/browser/test_unusual_values.py`, 3 tests in Chrome, one at 390 px: met |

All the collected rows count, also the doubtful ones named in their `notes`. No range changed after R2.

## How small an error is noticed (descriptive, after the evaluation)

One value of each new machine multiplied and divided by a factor; share of the cases with a warning.

| Factor | DC (236 cases) | PMSM (308 cases) |
|---|---|---|
| 3 | 40 % | 24 % |
| 10 | 66 % | 67 % |
| 100 | 96 % | 96 % |
| 1,000 | 100 % | 99 % |

The rules find values that make no sense, not small mistakes: real machines differ by more than 3 times in inductance and inertia. The
inertia and the inductance of a DC motor are the least protected (24 % and 19 % at 10 times).

## Limits

- No warning is not a validation of the values, and a warning is not an error: the ranges describe common machines.
- The complete new DC rows stop at 0.5 kW and the PMSM ones at 75 kW (one incomplete row at 1.5 kW and one at 125 kW). The machines were
  chosen because their datasheets print everything; it is not a random sample.
- Limits with `basis: assumed` are SPADE's own: supply, load and torque setpoint of the DC motor; duty, output ripple, resonance and
  inductor loss of the buck. The panel lists "Limit chosen by SPADE" among the sources.
- The PMSM page does not ask for the rated current: the size of the motor is estimated from ψ/L_d and the supply.
- The buck's ripple is computed from the switching period; the simulated model is averaged and does not show it.
- Not covered: PLECS Plant Studio, Tuning Studio, Motor Twin, noise and fault severities, and the tuning proposals of the chat.
- In the chat the warning is only in the proposal's card. The tool result that the model reads did not change, so no assistant benchmark was run.
- Datasheet rows were collected by a research agent. Checked by hand against the document: maxon RE 40, PMG 132, Baldor CDP3585, SLVA477
  (20–40 %), LM5170 (80 %), LM5146 (on-time), thesis 75707 (saliency 2–5). The others keep `raw_as_printed` and `source` for checking.
