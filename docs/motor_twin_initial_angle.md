# Finding the initial angle with an incremental encoder

**Simulated, Python only. Nothing here is in the firmware, and no board or motor was used.** The bench will have an incremental encoder with index (Luciano, 2026-12-27). At power-on it does not know the angle of the rotor, and the FOC does not work without it. Evidence: [`v2_initial_angle.md`](audit/motor_twin/v2_initial_angle.md). Code: `src/driveflow/twin/control/startup.py`. Gate check `G4-alignment` stays pending.

**Since 2026-12-27 the sequence also exists in C, only in the simulated test bench** (`twin/testbench/csrc/testbench_align.c`, evidence [`x1_alignment.md`](audit/motor_twin/x1_alignment.md)): without load it finds the angle in 1,000 of 1,000 new machines, wrong by 2.04° at most. Its speed reference grows from zero, and no machine tripped the frozen-sensor protection. It is not part of `twin/csrc/`.

## Recommendation

**Align and then search the index, with the shaft free or almost free** (up to about 10 % of the bring-up torque, 0.7 N·m with the stock motor). Alignment alone is for commissioning, without load: it is how the angle of the index is measured and stored.

| On 1,000 simulated starts each | Align only | Align and search the index |
|---|---|---|
| No load | 1,000 finish, worst error 1.3° | 1,000 finish, worst error 2.0° (the assumed error of the stored angle) |
| Dry friction up to 3.7 N·m | 470 finish, **268 of them wrong by more than 5° without noticing** | 764 finish, none wrong; 236 give up and say so |
| Constant torque up to 3.7 N·m | 909 finish, **823 of them wrong by more than 5° without noticing** | 854 finish, none wrong; 146 give up and say so |

An error of 5° electrical is the limit used here: with it the designed FOC still meets E1–E5 on 1,000 conditions. In an exploration, −10° broke two of them. No method passed with loads up to 50 % of the bring-up torque: 20 A cannot hold them in every machine.

## The sequence

| Step | What | Time |
|---|---|---|
| 1 | Gates off: average the three current sensors and subtract it from then on | 0.05 s |
| 2 | Field of 20 A at a fixed angle, growing from zero; the rotor swings to it | 0.3 + 1.7 s |
| 3 | The field turns 90° electrical forwards and holds | 0.3 + 1.7 s |
| 4 | Check: the encoder must have counted 90° ± 60° and the rotor must be still. If not, stop | — |
| 5 | FOC with that angle, 5 rad/s forwards, until the index. Then the angle is the one stored at commissioning | ≤ 2.5 s |
| 6 | No index in 1.1 turns or 2.5 s: gates off, and the drive does not start | — |

- **The shaft moves**: without load, up to 86° mechanical backwards during the alignment and 1.3 turns in all. A constant torque that beats the field turned it more than one turn backwards before the sequence gave up. Nobody may be near it, and a load that cannot turn backwards cannot use this.
- **Giving up means gates off:** nothing holds the shaft then. A load that pushes needs a brake.
- **Two field angles, not one**, because a rotor that starts opposite to the field feels no torque, and because the 90° show whether it followed.

## What would have to change in the firmware

| Where | Change | Why |
|---|---|---|
| `main_dryrun.c`, `encoder_init` | Latch the counter at the index: `EQEP_setLatchMode` with `EQEP_LATCH_RISING_INDEX`, `EQEP_getIndexPositionLatch`, flag `EQEP_INT_INDEX_EVNT_LATCH`. Connect the index pin | Today only A and B are read. Reading the counter in the interrupt instead of latching it adds the travel of one period |
| `board_map.h` | Pin of the index, real counts per turn, and `MAP_THETA_OFFSET_RAD` measured at commissioning | It is 0 today, a placeholder. An error there goes straight to the FOC |
| New file outside the core, for example `spade_startup.c` | Steps 1 to 6 as a state machine. It calls `spade_ctrl_step_current` in steps 2–3 with the angle of the field and zero speed, and `spade_ctrl_step` in step 5 | The core already accepts current references; the sequence does not exist |
| Parameters of that phase | A second `spade_params_t`: both axes with **half the gain of the d axis**, and the torque table of 20 A | With the angle unknown, the q axis of the controller can be on the low inductance, where its normal gain is too high. With the full d gain, the noise of the sensors took the true current over 24 A |
| Step 1 | The average of the offsets | The dry-run project does not do it. Without it the alignment was wrong by up to 13° |
| Steps 2–3 | Quadrature current opposed to the speed, 5 A per rad/s, 14 A at most | Without it no rotor settled in the time given |
| Supervisor | Stop codes of steps 4 and 6; the limit of 15 rad/s while aligning | A start that gives up must say why |
| Evidence | `csrc/` changes: parity, trips, SiL, boards and the C2000 kit are measured again | So it waits until the kit is measured |

## Before a real motor

- **Commissioning:** store the angle of the index with the shaft free, as the average of several alignments. In the twin one alignment without load is wrong by 1.3° at most. The ±2° used for the stored angle is an assumption.
- **What the protections do not see here:** the open-phase protection only judges above 40 A, so it does not act during a start of 20 A.
- **The frozen-sensor protection can stop the search.** It judges when the speed reference is 5 rad/s or more, and trips if the angle repeats for 10 ms. A shaft that takes longer to begin to turn would trip it, so the reference has to grow from zero or stay under 5 rad/s. This comes from reading `spade_safety.c`; it was not run.
- **Not simulated:** cogging torque, which can hold a small rotor away from the field; a compliant shaft; noise on the index; wrong phase order. In that last case step 4 should see the rotor turn the other way, but it was not tested.
- The currents, times and gains belong to the stock motor (330 V, 240 A). They have to be computed again for the real one.
