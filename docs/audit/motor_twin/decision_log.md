# Motor twin — decision log

One entry per technical decision: date, options, choice and reason. Luciano's decisions D1–D17 are in the round document and are not repeated here.

| ID | Date | Question | Options | Choice | Reason |
|---|---|---|---|---|---|
| L01 | 2026-12-26 | Where do the measurement definitions the criteria leave open live? | in each report; next to the criteria | `criteria.md` section 5, committed with the criteria | A definition chosen after seeing a number is a tuned criterion |
| L02 | 2026-12-26 | Field weakening (MT3.3) | voltage-margin loop adding i_d; none | **None.** The envelope is the constant-torque (MTPA) region | The requested speeds end at 280 rad/s, about where MTPA meets the voltage limit at 240 A. A second loop would add states to the C core, to the parity tests and to the safety analysis for a region the round does not ask for |
| L03 | 2026-12-26 | Which envelope decides that a condition is feasible? | nominal motor; randomized motor; randomized motor with margins | Randomized motor, 95 % of the voltage and 90 % of the torque | The controller only knows the nominal motor, so it cannot reach the true optimum. The margins are pre-registered |
| L04 | 2026-12-26 | Where is the speed estimated? | in the plant (true speed); in the encoder model and in C | A tracking observer in the C core (`spade_speed_est_step`), mirrored in `sensors.py` | The controller may only see what a firmware sees; a real encoder gives an angle, not a speed |
| L05 | 2026-12-26 | How is an open phase imposed? | force the current to zero at onset; wait for the zero crossing | The phase opens at the first zero crossing after onset, then i = 0 is a constraint of the abc model | An instantaneous cut of an inductive current has no finite voltage; a real break extinguishes near the crossing |
| L06 | 2026-12-26 | Thermal parameters without a source | copy "typical" values; derive from the profile | Total resistance derived from "240 A is the continuous rating at the temperature limit"; the split and the capacities are `assumed` | Consistent with the profile and traceable. Every thermal result says "uncalibrated" |
| L07 | 2026-12-26 | How is the suite run? | one process; parts | Two independent parts at a time (`-m "not slow"`: same tests, same count) | The machine is shared; the round allows two heavy processes |
