# Motor twin — pre-registered criteria

Round 2026-12-26, branch `round/v060-motor-twin`. Source: section 5 of `INSTRUCCIONES_CLAUDE_CODE_2026-12-26_GEMELO_MOTOR.md` (Luciano, 2026-12-26), translated with every number unchanged. **Committed before any measurement of this round**; the commit date is the evidence. The criteria do not move after results are seen. A later change is declared and evaluated on new conditions.

Everything is **SIMULATED**. The numbers of the planning spike (facts H2–H9 of the source document) are informative only and its seeds (`default_rng(0)`) are burned: nothing below cites them as evidence.

## 1. Partitions

| Partition | Seeds | Conditions | Use |
|---|---|---|---|
| `tuning` | 10000–19999 | as many as needed | Tuning and training |
| `validation` | 20000–20999 | 1,000 | Choosing models and fixing defects |
| `test` | 30000–31999 | 2,000 | **Once per frozen controller:** the FOC of MT3, the tuned FOC (A) and the final candidate |
| `faults` | 50000–51999 (`validation`), 52000–53999 (`test`) | 2,000 + 2,000, half of them healthy | Only the detector of MT7 |
| reserve | 40000–41999 | 2,000 | Only if `test` was burned by an error, which must be declared |

## 2. Randomization (`spade_pmsm_stock`)

| Parameter | Range relative to nominal |
|---|---|
| L_d | ×0.7 to ×1.3 |
| L_q | ×0.6 to ×1.2 |
| r_s | ×0.7 to ×1.6 |
| ψ_p | ×0.8 to ×1.05 |
| Inertia (nominal: rotor 0.03883 + load 0.05 kg·m²) | ×0.5 to ×2 |
| V_dc | ±10 % |
| Current noise | 0.2 to 2 A rms |
| Current offset | ±1 % of full scale (500 A) |
| Current gain error | ±2 % |
| Encoder offset | ±2° electrical |
| Dead time | 0 to 2 µs |
| Requested speed | 20 to 280 rad/s |
| Load step | 0 to 70 % of the MTPA torque at 240 A |

The controller always uses the nominal values. Controller current limit: I_max = 240 A. Machine-readable copy: `configs/motor_twin/randomization.yaml`.

## 3. Criteria

| ID | Gate | Criterion | Passes when |
|---|---|---|---|
| P1 | 0 | Twin with `hold="dq"` against `pmsm_v1` with RK45 at 1e-9 | NRMS ≤ 1e-6 |
| P2 | 0 | RK4 ×4 against DOP853 at 1e-11 | NRMS ≤ 1e-5 on the whole grid |
| P3 | 0 | Residual of the energy balance, with the energy integrated together with the state | ≤ 0.1 % of the input energy |
| P4 | 0 | Thermal model against the analytic solution | ≤ 0.1 % |
| P5 | 0 | Healthy abc model against dq; current in the open phase | NRMS ≤ 1e-6; ≤ 1e-9 A |
| P6 | 0 | Same seed, same machine | Bit-for-bit identical |
| E1 | 1 | Divergences or NaN | 0 of 2,000 |
| E2 | 1 | True peak current | ≤ 1.15 × I_max in 100 % |
| E3 | 1 | Steady-state speed error (mean over the last 50 ms) | ≤ max(2 %, 2 rad/s) in ≥ 99 % |
| E4 | 1 | Steady-state i_q ripple, no faults (standard deviation) | ≤ 5 % of I_max in ≥ 99 % |
| E5 | 1 | Winding temperature over the declared cycle | ≤ profile limit in 100 % |
| M1 | 2 | `malloc`, `free`, `printf` or recursion in the core | None |
| M2 | 2 | Network inside the ISR | ≤ 100 MAC |
| M3 | 2 | Worst time **measured** on the C2000 | ≤ 50 % of the period (50 µs). Without the board: `not_executed` |
| C1 | 3 | C core in float32 against Python in float64, same input sequence | Maximum error ≤ 1e-5 per unit of voltage. **Changed on 2026-12-27: section 5.8** |
| C2 | 3 | Closed loop, C against Python | RMSE of i_q ≤ 0.5 % of I_max; of ω ≤ 0.1 % of nominal. **Changed on 2026-12-27: sections 5.5 and 5.8** |
| C3 | 3 | ESP32-S3 binary in QEMU against the PC | ≤ 1e-5 per unit |
| S1 | 4 | Injected trip for every fault of §3.5 of the source document | 100 % disable the output, within ≤ 2 periods after the measured threshold is crossed, and stay latched. Exceptions: link and frozen sensor, ≤ 20 ms; open phase, ≤ 1.5 electrical periods. **Zero false trips** in the 1,000 healthy conditions of `validation` |
| R1 | — | AI candidate against the tuned FOC: RMS error between requested and true dq current, per condition, with the same reference profile for both | Median improvement ≥ 5 %, with the 95 % CI (bootstrap) above 0, and no criterion E1–E5 worse |
| F1 | — | Detector: false alarms and detection | ≤ 1 % of healthy windows; ≥ 90 % per fault at the declared severity |
| V1 | — | 3D scene: angle and values shown against the run, at 20 instants | Angle ≤ 1°; values identical to those of the chart |
| V2 | — | Results and gate report with and without the scene, and with another 3D model | Identical hashes |
| V3 | — | Without WebGL, with `prefers-reduced-motion` and at 390 px | Still image and readable data, no error |
| V4 | — | Network requests of the scene outside `localhost` | 0 |

- **Estimated M3:** with 81.1 cycles per MAC as the worst measured case, the report may show an estimate, with status `estimated`.
- **R1 and F1 do not block the round.** If they are not met, the FOC or the thresholds stay as the default and the negative result is the deliverable.

## 4. Fault severities for F1

Total open phase; resistance of one phase +50 %; ψ_p ×0.8; mechanical ripple of 5 % of the nominal torque; gain of one sensor +10 %; offset of one sensor 2 % of full scale; encoder offset 10° electrical.

## 5. Operational definitions

The source document fixes the numbers above but leaves some measurements open. These definitions were written by Claude Code **before measuring**, in the same commit. They add no tolerance to any criterion.

| Applies to | Definition |
|---|---|
| NRMS | √mean(‖error‖²) / √mean(‖reference‖²) over the whole trajectory, for the current vector (i_d, i_q) and, separately, for ω. A criterion takes the worst signal of the worst case |
| P1, P2 grid | ω₀ ∈ {0, 100, 200, 300, 400} rad/s × i_s ∈ {50, 120, 200, 280, 390} A × both torque signs. Constant voltage equal to the steady state of the MTPA point at ω₀, from zero current, 30 ms. Combinations whose voltage modulus reaches 165 V are listed and left out (per-phase clipping of `pmsm_v1`) |
| P3 | \|E_in − (copper + friction + load + Δmagnetic + Δkinetic)\| / ∫\|p_in\|dt, worst case of a driven run, a braking run and a free run-down |
| Conditions | One seed is one condition. Its draws are uniform in the ranges of section 2; an infeasible draw is discarded and redrawn from the same generator, and discards are counted |
| Feasible | T_load + friction ≤ 0.9 × T_env(ω) for the **randomized** motor, where T_env is the constant-torque (MTPA) envelope at I_max with 95 % of V_dc/√3. The margins are fixed here |
| Episode | From rest: speed reference step at t = 0 with friction only; the load step enters at t_L = 1.5·J·ω/T_env + 0.05 s; it ends at t_L + 0.15 s + 0.5·J·ω/(T_env − T_load) |
| E2 | Largest √(i_d² + i_q²) of the **true** current in the whole episode |
| E3 | Mean of \|ω_ref − ω\| (true ω) over the last 50 ms |
| E4 | Standard deviation of the true i_q over the last 50 ms |
| E5 | Declared cycle: S2, 60 s at the final load point of the condition, starting at the profile's ambient temperature. Thermal parameters are `assumed`, so the result is "uncalibrated" |
| C1 | Error of the αβ voltage command (rebuilt from the duties) divided by V_dc/√3, on input sequences recorded in closed loop and rounded to float32 for both |
| C2 | 20 conditions of `validation` (seeds 20000–20019), same noise; worst condition |
| S1 | "Period" is the 100 µs control period. "Crossing" is the first sample whose *measured* value is beyond the threshold |
| R1 | The reference profile of a condition is the dq current reference recorded from the untuned FOC of MT3 in closed speed loop on that condition; the tuned FOC and the candidate both replay it. Improvement = 1 − rms_candidate / rms_tuned. Bootstrap: 10,000 resamples of the median, seed 0. "No criterion worse" is judged on E1–E5 in closed speed loop, as pass/fail and as the count of conditions beyond each limit |
| F1 | Windows of 100 ms at a constant operating point; the fault enters at half of the episode. **False alarms:** alarmed windows / all scored windows without a fault. **Detection:** faulted episodes with at least one alarm in the first 5 windows after onset / faulted episodes, per fault. The per-window rate is reported too |

Definitions that a later task still needs are added to this section, dated, in a commit made before that task measures anything.

### 5.1 Added on 2026-12-26, before measuring gate 1, S1 or F1

| Applies to | Definition |
|---|---|
| E1–E5 | Controller in Python float64 (C1 and C2 tie the C core to it), 100 µs, all non-idealities on. The `validation` run may be repeated while defects are fixed; the `test` run happens once, with the commit written in its report |
| S1, false trips | The C core in closed loop over the 1,000 `validation` conditions of section 1, whole episodes. Any trip counts |
| S1, link | "Trip" is the latched loss at ≤ 20 ms after the last message, with the start of the controlled ramp. The output is disabled when the motor stops (decision L10). The report states both times |
| S1, open phase | Time from the moment the phase stops conducting (its zero crossing) to the trip, in electrical periods at the speed of that moment, on loaded conditions (current modulus above 40 A). Below that current an open phase cannot be judged and the report says so |
| F1, episode | The motor turns at the requested speed with the load applied from the start. Settling 0 to 0.3 s; healthy reference 0.3 to 0.8 s (5 windows); fault at 0.8 s; end at 1.6 s. The 5 reference windows are never scored; scored windows are those after 0.8 s |
| F1, healthy windows | All scored windows of healthy episodes. In a faulted episode no window before the fault is scored |
| F1, faults | Odd conditions carry a fault, cycling through the seven kinds; the phase or sensor is random |

### 5.2 Added on 2026-12-26 for task T2 of the closing round, before writing or measuring any of it

Reason: the ramp after a lost link had no maximum time, the twin assumed a bus that absorbs all the braking energy, and
no episode of E1–E5 brakes. The limits come from Luciano's instructions of 2026-12-27; the definitions are ours.

**What is built**

| Item | Definition |
|---|---|
| Bus `stiff` | Constant voltage, as until now. It stays the default and its results must be bit-identical to those before T2 |
| Bus `one_quadrant` | A capacitor and a source that supplies at the voltage of the condition and never absorbs. Capacitance `assumed`: 1, 5 and 20 mF. Inverter losses are not modelled, so all the electrical energy the motor returns reaches the capacitor (pessimistic) |
| Voltage limit | The torque opposed to the speed is limited to T_max × k. k falls linearly from 1 to 0 between +13 % and +18 % of the nominal V_dc of the profile. The overvoltage trip stays at +20 %. It acts in every braking, every 100 µs, in Python and in C |
| Maximum ramp time | 2 × ω_ref_max / slope of the ramp, computed from the profile. When it ends, the output goes to the safe state already computed (coast or active short circuit) |

**Criteria.** 1,000 conditions of `validation`, the C core in closed loop, all non-idealities on. The motor starts at
its requested speed; the event is at 0.1 s.

| ID | Criterion | Pass if |
|---|---|---|
| B1 | Link lost: time from the last message until the output is cut, bus `stiff`, inertia × 1 and × 10, each with the load of the condition and without load | ≤ maximum ramp time + 20 ms in 100 % of the 4,000 runs |
| B2 | The reference goes from the steady speed to zero, bus `one_quadrant`, 1, 5 and 20 mF, each with the load of the condition and without load; observed for 1.5 s | 0 overvoltage trips in the 2,000 runs of each capacitance. Judged per capacitance |
| B3 | Regression with the bus `stiff`: E1–E5 on `validation`, C1, C2, S1 | No verdict changes. C1 is also measured, with the same 1e-5 limit, over 20 braking sequences on 5 mF, where the voltage limit acts |

**Fixed in advance**

- If B2 fails with a capacitance, the band and the trip do not move: the smallest capacitance that meets it is reported,
  searched on `tuning` seeds and labelled post-hoc.
- If the voltage limit makes a ramp reach its maximum time, the cut is the correct result. The time is not raised.
- E1–E5 are not measured again on `test`. The artifact keeps its result only if the controller is bit-identical on the
  bus `stiff`, which B3 checks.
- **Gate:** the bus option is an input of the gate and is written in its report. With `stiff` (default) the simulation
  verdict covers B1 and says that B2 is not judged. With `one_quadrant` and a capacitance, B2 of that capacitance counts.
- The capacitance and the supply of the bench are undefined, so the bring-up verdict asks for them.

### 5.3 Added on 2026-12-26 for task T3 of the closing round, before the search

`foc_tuned` failed E2 in 1 of 2,000 conditions although its objective penalized the peak: it saw 80 conditions. The
instructions of 2026-12-27 ask for a new search with the peak as a hard constraint.

**Known before writing this:** the exploratory sweep in the instructions (seeds 15000–15999) and the parity diagnosis
([`t3_parity.md`](t3_parity.md), 20 `validation` conditions). The diagnosis shows that the gains of the suggested start
probably fail C2, so parity is a constraint of the search and not only a filter at the end.

| Item | Definition |
|---|---|
| New partition `test_b` | Seeds 60000–61999, 2,000 conditions, one use per frozen controller. The reserve 40000–41999 is not used |
| Variables | Multipliers of the designed gains, searched in logarithmic scale: kp_d and kp_q 0.5 to 1.5, ki 0.5 to 10, kp_w 0.5 to 5, ki_w 0.5 to 12 |
| Tuning set | Seeds 15000–15999 (1,000 conditions, already seen: never evidence). Parity: seeds 16000–16019 |
| Objective J | Mean of two medians of ratios to the designed FOC on the same conditions: RMS speed error after the load step; RMS current tracking error replaying the designed FOC's references, on the first 250 conditions. 1 = the designed FOC |
| Hard constraints | True peak ≤ 1.10 × I_max = 264 A in 1,000 of 1,000; no divergence; E3 and E4 met; C1 ≤ 1e-5; C2 ≤ 0.5 % and 0.1 %. A candidate that breaks one is never chosen. A term proportional to the excess only guides the search |
| Search | `optim.bayes` with two given points (the designed FOC and ki × 5, kp_w × 3.6, ki_w × 10), 12 Latin-hypercube points and 40 iterations, seed 0. One run |
| Selection | Feasible candidates with J < 1, in increasing order of J, at most ten. The first that meets E1–E5, C1 and C2 on `validation` is frozen and committed |
| Final run | The frozen candidate and the designed FOC, once each, on `test_b`: E1–E5. Then C1, C2, S1, B1 and B2 of the candidate's artifact |
| Outcome | All of E1–E5, C1, C2, S1, B1 and B3 met, and B2 no worse than the designed FOC in any capacitance: it is delivered as `foc_retuned`, status `candidate`, and the decision is Luciano's. Otherwise the negative result is the deliverable. **The default does not change** |

B2 is written as "no worse" because the designed FOC may itself fail it with a small capacitance (section 5.2).

### 5.4 Added on 2026-12-26 for task T4 of the closing round, before porting the network

The network is the one frozen in MT7 (seed 0, 33 → 32 → 16 → 1, 1,584 MAC, threshold included). It is not trained
again and `faults_test` is not used.

| Item | Definition |
|---|---|
| Score | 2 / (1 + e^-(logit - threshold)): from 0 to 2, above 1 is an alarm, exactly when the logit is above its threshold. -1 while the healthy reference is incomplete. The same scale the thresholds use |
| Inputs | The window message grows from 27 to 30 numbers: the mean speed and the mean current references of the window. Their average over the five reference windows is the operating point the network was trained with. The training averaged samples 3,000 to 7,999 of the episode; the windows cover 3,001 to 8,000 |
| **D1, parity of the network** | C against Python float64 on the same windows of the 2,000 `faults_validation` episodes (16,000 scored windows): largest error of the score ≤ 1e-5 and the same alarm in 100 % of the windows |
| D2, whole chain (reported, no limit) | The windows also computed in C, sample by sample: largest score error and alarms that differ |
| D3, emulated | The ESP32-S3 binary in QEMU on recorded windows against the C core on the PC: ≤ 1e-5, same alarms. No latency |
| Rate check | False alarms and detection of the C network on `faults_validation`, next to those of MT7 on the same partition. It is a check of the port, not a new measurement of F1 |
| Memory | Static. The weights go only to the ESP32-S3 and the PC; the C2000 runs the accumulator |

### 5.5 Added on 2026-12-27 for task U2: C2 without the quantization of the encoder

**This changes a rule after seeing results, and it is declared as such.** Luciano decided it on 2026-12-27, after T3
and after an exploration with the `tuning` seeds 17000–17019 (i_q: 0.40 % with the quantization, 0.02 % without it).
Reason: with the quantized encoder a difference of one float32 rounding moves an encoder edge by one period, and from
there the two loops are two different noisy runs. C2 then measured the noise of the encoder and not the port
([`t3_parity.md`](t3_parity.md): with the designed gains, two Python controllers of which one rounds its voltage to
float32 already differ by 0.29 %, and C and Python by 0.35 %).

| Item | Definition |
|---|---|
| **C2, from now on** | As before (closed loop, C against Python, each with its own twin, same conditions and noise), with the encoder angle not quantized in both twins. Everything else stays on: ADC quantization of currents, voltage and temperature, noise, offsets, encoder offset, speed observer, delay and dead time |
| Limit | RMSE of i_q ≤ **0.1 %** of I_max (it was 0.5 %) and of ω ≤ 0.1 % of nominal (as before), in the worst condition |
| Value with the quantized encoder | 16,384 counts, reported next to it, **without a limit** |
| Conditions of the gate | The same 20 of `validation`, seeds 20000–20019 |
| Confirmation | 100 conditions of `validation` that no parity measurement has used, seeds 20020–20119, same limits. Both sets must pass for `foc` |
| Sensitivity (reported, no limit) | The same comparison with one gain of the C core 1 % wrong, to show whether the criterion still sees a defect |
| Artifacts | `foc`, `foc_tuned` and `residual` are measured again |
| Old evidence | Evidence that does not say that its encoder was not quantized does not count for C2: `not_executed` |

**What does not change:** C1, its limit and its conditions; the verdict of T3, which was judged with the previous C2
(`foc_retuned` passed it, and failed B2); the candidates that T3 discarded; the C sources and the artifacts.

Nothing had been measured with this definition on `validation` when this section was committed.

### 5.6 Added on 2026-12-27 for task U3: does S-27 depend on the kind of load?

A measurement of an open finding, not a criterion: it has no limit, and the braking rule does not change.

**Known before writing this:** T2 (constant torque, 20 mF, the 1,000 loaded `validation` motors: 329 overspeed trips) and
an exploration of Luciano with the `tuning` seeds 17000–17299 (104 of 300 with a constant torque, 0 of 300 with a load
that only opposes the motion). The result with the second load on `validation` is not known.

| Item | Definition |
|---|---|
| Runs | Braking to zero of B2 (section 5.2): designed FOC in the C core, bus `one_quadrant`, 20 mF, 1.5 s after the event, 1,000 `validation` motors (seeds 20000–20999), each with the load of its condition |
| Constant torque | As in T2: the torque keeps its value and sign when the motor stops and turns back, as a hanging weight does. It must give again the counts of T2 |
| Load that only opposes the motion | Same magnitude, sign always against the speed, as friction does; proportional to the speed under 0.5 rad/s, so it is zero at standstill |
| Reported | Overspeed and overvoltage trips with their 95 % Wilson interval, motors that stopped, and the highest speed backwards |

### 5.7 Added on 2026-12-27 for task U4: gate 1 with other encoders

The bench will have an incremental encoder with index (Luciano, 2026-12-27) whose model is not known. The twin used
16,384 counts per turn, an assumption. A measurement for the choice of the part, not a change of any criterion.

| Item | Definition |
|---|---|
| Runs | E1–E5 with their limits of section 3, the 1,000 `validation` conditions, the designed FOC in Python, everything else as in gate 1 |
| Encoders | 4,000, 10,000 and 16,384 counts per mechanical turn, after quadrature (1,000, 2,500 and 4,096 lines) |
| Check | 16,384 must give again, bit by bit, the metrics of gate 1 on `validation` |
| What does not change | The default stays at 16,384 counts, the gains and the speed observer are not tuned to each encoder, and the verdict of the artifact keeps its `test` run |

The index is not modelled: the twin's angle is absolute from the start. No result with 4,000 or 10,000 counts was known
when this section was committed.

### 5.8 Added on 2026-12-27 for task V1: C1 and C2 on 1,000 conditions

**This changes a rule after seeing results, and it is declared as such.** Luciano fixed it on 2026-12-27, after U2 had
measured C1 on the 1,000 `validation` conditions (10 above 1e-5, worst 1.2e-4, finding S-28) and C2 on fewer than 130 of them
(worst 0.265 %), and after an exploration of his with the `tuning` seeds 18000–18999: C1 above 1e-5 in 10 of 1,000,
worst 1.4e-4; C2 above 0.1 % in 4 of 1,000, worst 0.285 %; Python against Python with its voltage rounded, worst
0.302 %. With the previous rule, the worst of all the conditions, `foc` would not pass on 1,000.

| Item | Definition |
|---|---|
| Conditions | New partition `parity_b`, seeds 62000–62999, 1,000 conditions. Used by C1 and C2 of the gate and by nothing else: never to tune, train or select |
| **C1**, same inputs to both controllers | Worst period of each condition, in V_dc/√3. **≤ 1e-5 in at least 98 % of the conditions, and ≤ 2.3e-4 in 100 %** |
| Meaning of 2.3e-4 | One step of a PWM of 5,000 counts in one phase: (2/3)·V_dc/5,000 = 2.31e-4 of V_dc/√3 |
| **C2**, closed loop, encoder not quantized (section 5.5) | RMSE of i_q **≤ 0.1 % of I_max in at least 98 % of the conditions and ≤ 0.5 % in 100 %**; RMSE of ω **≤ 0.1 % of nominal in 100 %** |
| With the quantized encoder | 16,384 counts, reported, without a limit |
| Duration | Each condition is judged over its own duration, as C2 already was. C1 used to run on to the end of the longest condition of its batch, so its value depended on how the conditions were grouped. Reported next to it, without a limit: C1 with the previous duration, in batches of 50 seeds |
| Artifacts | `foc`, `foc_tuned` and `residual`, each on the 1,000 |
| **The rule must still find a defect** | Designed FOC with one number of the C core 1 % higher, one at a time: `kp_q`, `ki_q`, `kp_w`; the same 1,000 conditions. In each of the three, C1 or C2 must fail. **If one of them passes both, it is reported and the gate keeps its previous rule** |
| If `foc` does not pass | That is the result: the gate says so. No limit is moved |
| Evidence with fewer conditions or of another partition | Does not count: `not_executed` |

**What does not change:** the arithmetic of both comparisons, apart from that duration; the parity of the braking torque (B3), which keeps its 20
conditions and 1e-5; C3; past verdicts (MT3, T3, U2); the C sources and the artifacts. S-28 stays open: this rule accepts
its size, it does not correct it.

Nothing had been measured on seeds 62000–62999 when this section was committed.

### 5.9 Added on 2026-12-27 for task V2: the initial angle with an incremental encoder

A study in Python and simulation. It changes no controller, artifact, gate or firmware, and `G4-alignment` stays
`not_executed` whatever the result. An incremental encoder counts from an unknown angle until it sees its index.

**Two methods, one sequence.** Gates off for 50 ms to average the offsets of the current sensors; a field of 20 A that
grows in 0.3 s and holds the rotor for 1.7 s; the field turns 90° electrical forwards in 0.3 s and holds for 1.7 s. A
quadrature current opposed to the speed damps the rotor. Both axes of the current controller use the gains of the d axis.

- **`align`** ends there (4.05 s): the angle of the rotor is that of the field. It gives up if the rotor did not turn 90° ± 10°.
- **`index`** goes on: the speed controller turns the shaft forwards at 5 rad/s with that angle, until the index gives the
  angle written down at commissioning. It gives up if the rotor did not turn 90° ± 60°, after 1.1 turns without the
  index, or after 2.5 s.

**Known before writing this**, all with the `tuning` seeds 19000–19199, which chose the numbers above: with the designed
FOC an angle error of ±5° keeps E1–E5 on 200 conditions and −10° breaks E2 and E3; without load `align` stayed under 1°;
with load `align` finished with errors of up to 56° that it did not notice, and `index` under 2.1°; without the average
of the offsets `align` reached 13°; without damping no rotor settled.

| Item | Definition |
|---|---|
| Conditions | New partition `startup`, seeds 64000–64999, 1,000 machines at rest, all the non-idealities of section 2, 16,384 counts. Initial angle uniform over the electrical turn; index uniform over the mechanical turn |
| Stored angle of the index | The true one plus the encoder offset of the condition (±2° electrical, section 2). **`assumed`**: it is the error of a commissioning that nobody has done |
| Loads | None; dry friction, which also holds the shaft still; constant torque of either sign, released when the field current is complete. Uniform between 0 and 50 % of the bring-up torque (0–3.7 N·m) |
| **Admissible angle error** | **5° electrical** between the angle the controller uses and the true one, when the method says it has finished |
| **Current** | True phase current ≤ **24 A**, 10 % of I_max, as `SAFE_BRINGUP` |
| **Speed** | True shaft speed ≤ **31.4 rad/s**, 10 % of nominal, as `SAFE_BRINGUP`; search at 5 rad/s |
| **Time** | ≤ **10 s** per attempt, as `SAFE_BRINGUP` |
| Voltage | ≤ 10 % of V_dc/√3, as `SAFE_BRINGUP` |
| A method passes with a load | It finishes in ≥ 99 % of the 1,000, **none** of the finished ones is over 5°, and the four limits hold in 100 %. An attempt that gives up is a failure that was noticed; one that finishes with more than 5° is a **silent error** |
| The index does not appear | 1,000 without load and 1,000 with friction, index removed. Passes if none says it has finished and all stop inside the limits |
| Check of the 5° | E1–E5 of the designed FOC on the 1,000 `validation` conditions with the encoder offset at +5° and at −5° in all of them. If they fail, it is reported and the 5° does not move |
| Reported, no limit | Error by load level; shaft travel; travel backwards; the sequence without the average of the offsets and without damping, and with 4,000 and 10,000 counts, on the first 250 seeds |

**Not covered:** cogging torque, a compliant shaft, an index with noise or false pulses, a wrong phase order, the C core.

### 5.10 Added on 2026-12-27 for task V2: second version of the sequence, on new seeds

**The first version did not pass.** On `startup`, without load, both methods finished in 1,000 of 1,000 with no error over
5°, but the true current went over 24 A in 27 machines, up to 25.6 A. The limit does not move. Cause, seen in the eight
worst machines: with the shaft still, the noise of the current sensors (up to 2 A rms) passes through the gain of the
current controller into a low L_d.

**One change, decided after seeing that result:** the current gains of the sequence are half of the ones of the d axis
(`current_gain_scale` 0.5). On 100 `tuning` conditions without load the peak was 22.3 A. The seeds of `startup` informed
the change and are spent; they are reported as the first version.

The second version is measured on the new partition `startup_b`, seeds 65000–65999, with every definition, limit and case
of section 5.9. The results with load on `startup` are known: neither method reached 99 % with loads up to 50 % of the
bring-up torque, so the same is expected here. Added, without a limit: the highest load level, in steps of 10 % of the
bring-up torque, under which each method passes. If the second version fails too, that is the result.

### 5.11 Added on 2026-12-27 for the interactive test bench (round `BANCO_3D`, tasks W1 to W7)

A second engine: the plant of `TwinPlant` in C, compiled for this computer and to WebAssembly, with the controller of
`twin/csrc/` unchanged. New partition `testbench`, seeds 66000–66999, 1,000 conditions; each criterion uses it once.

**Known before writing this** (exploration of Luciano's on 2026-12-27, in another machine, with `tuning` seeds
19000–19299, now spent): plant in C against `TwinPlant` with the same voltages, at most 1e-11 A in 1.2 s; closed loop, up to 2.7 A at
one instant, because an encoder edge changes period; 270–300 times real time native and 190–230 times in WebAssembly;
braking resistor of 3.5 Ω with 5 mF on 300 motors, 0 overvoltage and 0 overspeed trips.

| ID | Criterion | Passes if |
|---|---|---|
| K1 | Plant in C against `TwinPlant`, open loop, noise off, 200 conditions of `validation`, with the 7 faults, the two buses and the gates open | Currents ≤ 1e-6 A, speed ≤ 1e-7 rad/s, temperature ≤ 1e-6 °C and bus ≤ 1e-6 V, in 100 % |
| K2 | WebAssembly against native: complete state after 10 s, 20 conditions, with noise and faults | Same bits in 20 of 20 |
| K3 | Closed loop with the plant in C, the 1,000 conditions of `testbench` | E1–E5 meet their present limits (section 3) |
| K4 | Braking resistor, 5 mF, the 1,000 conditions of `testbench`, constant load and load that opposes the motion | 0 overvoltage and 0 overspeed trips. Without braking, it dissipates ≤ 1 % of the energy the source delivers |
| K5 | Return to an instant: resume from a saved point | Same bits as the original run, at 20 random instants |
| K6 | Thermal model in 1 h with constant loss | ≤ 0.5 °C against `ThermalModel.analytic` |
| K7 | Speed of calculation on this computer | Native ≥ 100×; browser ≥ 50×; 1 h of motor in ≤ 60 s |
| K8 | The scene shows what the engine computed: 20 instants of each of 3 runs | Texts equal at the rounding shown; rotor angle ≤ 0.1° in slow motion |
| K9 | Fluidity in Chrome with the GPU, 1920×1080, whole bench at 1× | Median ≥ 50 frames/s and 5th percentile ≥ 30 |
| K10 | Stability: 10 min of clock at 60× | Heap at most +10 % between minute 2 and minute 10; 0 errors in the console |
| K11 | Emergency stop and rearm, 100 conditions | Output open in the next period. It does not start without rearm **and** run. 0 trips after rearming |
| K12 | Without a network | 0 requests outside `localhost` |

**How they are measured, fixed here:**

- **K1.** Both plants receive the same recorded duties and gate signal, those of the C controller in closed loop with
  `TwinPlant`. 1.2 s per condition: start, load at 0.3 s, fault at 0.5 s, reference reversed at 0.7 s, gates open from 1.0 s. Condition `i` has
  the bus `stiff` when `i` is even and `one_quadrant` (5 mF) when it is odd; its fault is number `i // 2 mod 8` of (none, the seven of section 4). "Noise off" removes only the
  random term: offsets, gains and quantization stay.
- **K2.** The first 20 conditions of `validation`, 10 s, with noise, `one_quadrant` bus and resistor in the odd ones, the same cycle of faults at 5 s. The state is compared
  field by field, without the one pointer of the controller, which has another size in WebAssembly.
- **K3.** The metrics of `sweep.py` (E1–E5) with stiff bus. The noise is not NumPy's: the generator is part of the state.
- **K4.** Protocol of the braking sweep of section 5.6: speed and load of the condition, brake to zero after the steady window, until 1 s after the reference
  reaches zero. The nominal voltage, and with it the thresholds, is 330 V for every condition; the source goes from −10 % to +10 %.
- **K7.** One process, with noise. The machine is shared with other work of the user: the load is written next to the value.
- **K9, K10.** The software renderer does not count. If the GPU is busy with other work, it is written next to the value.
- **K11.** The first 100 conditions of `validation`; the stop comes at a random instant after the load.

A criterion that fails is a result: no limit moves. Nothing had been measured on seeds 66000–66999, and no code of the
engine existed in this repository, when this section was committed.

### 5.12 Added on 2026-12-27 after K4 failed in one of its parts: K4b, on new seeds

**What was seen.** On `testbench`, K4 gave 0 overvoltage and 0 overspeed trips with the resistor, but 7 of the 1,000 motors burnt more than
1 % of the energy of the source without braking (worst 9.7 %). A later look at those motors: at most 35 J, all of them in the first
0.1 s, while the current of a motor that starts already turning and almost unloaded settles; nothing after that. **K4 stays failed.**

**The change, declared.** The limit of 1 % does not move. The energies are counted from 0.1 s, when the braking protocol has its event, to 1 s.

| ID | Criterion | Passes if |
|---|---|---|
| K4b | The same runs as K4 on the 1,000 conditions of `testbench_b` (seeds 67000–67999, never used) | 0 overvoltage and 0 overspeed trips with the resistor. From 0.1 s to 1 s at constant speed, it dissipates ≤ 1 % of the energy the source delivers in that time |

### 5.13 Added on 2026-12-27 for the extra X1 of the test bench: the start with alignment, in C

The sequence of `startup.py` (second version, section 5.10) ported to `twin/testbench/csrc/`, around the unchanged controller of
`twin/csrc/`. A study: **it is not in the firmware**, and `G4-alignment` stays `not_executed` whatever the result.

**Known before writing this:** the results of the Python study on `startup` and `startup_b` (`v2_initial_angle.md`). No C code of the
sequence existed when this section was committed.

**Two differences with the Python study, declared here:** the build of the controller in the bench is `DRY_RUN`, which has no limit
of 10 % on the voltage, so the voltage is measured and not limited; and the speed reference of the search grows from zero with the same 20 rad/s²,
because the frozen-sensor protection of the C code judges from 5 rad/s.

| ID | Criterion | Passes if |
|---|---|---|
| K13 | 1,000 machines at rest of the new partition `startup_c` (seeds 68000–68999), with the definitions of section 5.9: index uniform over the turn, stored angle with the error of the encoder offset, 16,384 counts, stiff bus, without load | Finds the angle in ≥ 99 %; **0** finished with more than 5° of error; true phase current ≤ 24 A, true speed ≤ 31.4 rad/s, time ≤ 10 s and voltage ≤ 10 % of V_dc/√3, in 100 % |
| K13b | The same 1,000 machines with the index removed | None says it has finished, and all stop inside the same limits |

Reported without a limit: the same machines with a load that opposes the motion, of 10 % and 50 % of the bring-up torque.
A run with this start must also repeat with the same bits in the browser (K2 is repeated with it in half of its conditions).

### 5.14 Added on 2026-12-27 for the change of board in the test bench (Luciano's order, point 8)

Written before measuring, with the scene already built and looked at. The computer is Luciano's (RTX 5060 Ti), Chrome at 1920×1080,
high quality, set-up T3, motor running. It is measured with the graphics mode Chrome chooses by itself and with Vulkan (the one of K9).

| ID | Criterion | Passes if |
|---|---|---|
| K14 | Each board in the main place for 8 s, and 20 changes of board one after the other | Median ≥ 50 frames per second with each board and during the changes |
| K15 | Memory over the 20 changes, after collecting | Same number of geometries and textures in the scene; JavaScript heap ≤ +10 %; 0 errors in the console |
| K16 | The same set-up, seed and commands computed with each of the three boards chosen | The same hash of the final state in the three, and in the native engine |
| K17 | Frames in which an object of the scene is missing (finding S-31), 240 frames of the view of the boards | 0 in both graphics modes |

### 5.15 Added on 2026-12-27 for finding AI-N88: the lowest current at which the detector gives an opinion

Luciano's order (point 1), written before the measuring program. One limit of |i_q| for the whole Motor Twin page and the test bench.
It is a rule of the screen: the network and its thresholds do not change.

**Known before writing this:** an exploratory test made outside this repository (350 motors per load) with false alarms in 28 % of the
windows below 3 A, 3.2 % from 6 to 10 A and 0.4–1.0 % from 10 to 30 A; and `w1_detector_no_load.md`.

| Definition | Value |
|---|---|
| Conditions | New partition `detector_iq`, seeds 70000–72449, 2,450 machines with the non-idealities of section 2: 350 in each of seven bands of i_q: 0–3, 3–6, 6–10, 10–15, 15–20, 20–30 and over 30 A. In the first six the load is the one that gives a current uniform in the band; over 30 A the machine keeps its own load, and it is drawn again with the next candidate of its seed when that gives less than 30 A |
| Run | The test bench (C engine, detector network of `foc`), set-up T2, with its limit of current removed: *Run* from rest with the load, up to the speed of the machine. The detector learns its healthy reference with its own rules; then 10 healthy windows of 100 ms |
| Band of a window | Mean of the reference of i_q in that window: the quantity the rule looks at |
| False alarm | A healthy window with a score over 1 |

| ID | Criterion | Passes if |
|---|---|---|
| K18 | False alarms with the candidate limit of 10 A | ≤ 2 % of the healthy windows in **each** band 10–15, 15–20, 20–30 and > 30 A, with at least 300 healthy machines in each |

**Changed before measuring (2026-12-27), with the partition still unused.** Trying the program on seeds of `tuning` showed another defect of
the test bench, finding AI-N89: it learned the healthy reference as soon as the speed was near the target, on the tail of the ramp, and then
gave false alarms on healthy machines at any load. The bench now waits until the speed has been at its target for 1 s; the value was chosen with `tuning`
(0.5 s was already enough). K18 measures the bench with that wait, from rest, as a person uses it. The bands, the limit of 2 % and the decision did not change.

**Decision, fixed now:** if K18 passes, the limit is 10 A; if not, 30 A. No other value is tried.

Reported without a limit: the bands below 10 A, and the detection of each of the seven faults in each band, with the severities of section 2 (`fault_severity`) on
the same machines after the healthy windows. Detected: a score over 1 in any of the five windows after the fault, as in F1. A run that the protections
stop before a window is over is counted apart.

### 5.16 Added on 2026-12-28 for one controller at a time and the map of the motor (Luciano's order)

Written before programming either. Luciano's decision: a real bench has one board, never the three, so the board chosen in the test bench **replaces** the
other one and does everything alone: ramp of the reference, control, protections and detector. This changes the order of point 8 (5.14), where the C2000 stayed
in view. T1, T2 and T3 remain in the engine, in the command line and in the runs already saved.

That a board can do all of it in 100 µs is **assumed**: it was measured on none of them, and today no firmware of SPADE does it alone.

The map paints the motor with one quantity at a time. It may only paint what the engine computes:

| Map | What it paints |
|---|---|
| Temperature | The two nodes of the thermal model, winding and housing (the magnets follow the housing in the model). The rest is grey: it has no temperature in the model |
| Torque | How much torque each place of the circumference gives, from i_d, i_q and the magnet flux, with the windings distributed as a sine, which is what the dq model assumes |
| Torque pulsation | Peak to peak of the electromagnetic torque (stator) and of the shaft torque (rotor) in the last 0.1 s, without its linear trend. It is what excites a torsional vibration. **It is not a vibration level**: the twin has no structure and no radial force, and the page says so |

| ID | Criterion | Passes if |
|---|---|---|
| K19 | The same set-up, seed and commands with each of the three boards as the only controller | The same hash of the final state in the three and in the native engine; never more than one board visible, in any frame of 20 changes |
| K20 | The detector on the same chip as the control, against T2, on 210 machines of `tuning` (seeds 19000–19209) over 10 A | Share of healthy windows over 1: ≤ 2 % and at most 0.5 points from T2. Machines with each fault detected: at most 3 points from T2 |
| K21 | Mean of the torque map around the circumference against the torque of the engine, healthy and with each fault, at least 200 instants | Difference ≤ 0.1 N·m in all of them |
| K22 | The bench at 1920×1080 in high quality with the map on, each of the three maps for 8 s, and 20 changes of board and of map | Median ≥ 50 frames per second; same number of geometries and textures; JavaScript heap ≤ +10 %; 0 errors in the console |

K20 compares two arrangements of the same detector: it is not a new measurement of the limit of 10 A (K18), and `tuning` is a partition for design.

### 5.17 Added on 2026-12-28 for the wiring of the boards (Luciano's order)

Written before drawing it. Until now one thick tube joined the drive and the board. Each board gets the cables a real one would have (control, encoder and
its own supply), with their connectors, and they go through the wire duct. It is a drawing: it assigns no pin and no signal to a wire, and the page says so.

| ID | Criterion | Passes if |
|---|---|---|
| K23 | For each of the three boards: the end of every wire against its connector, and every connector against the surface of the model it is plugged into | Every distance ≤ 1 mm; no cable of a board that is not on the plate is visible, in any frame of 20 changes |
| K24 | The bench at 1920×1080 in high quality, 8 s with each board, and 20 changes | Median ≥ 50 frames per second; same number of geometries and textures; JavaScript heap ≤ +10 %; 0 errors in the console; the same hash of the final state with the three boards |

### 5.18 Added on 2026-12-28 for the look of the map of the motor (Luciano: "it looks bad")

Written before changing it. The parts without a value were striped and covered the ones that have it, the lowest colours were lost on the background, and the
scale of the pulsation, 0 to 30 N·m in a straight line, left a healthy motor always dark and a strong fault out of it. The scale becomes logarithmic, 1 to
100 N·m, and the two torques of the last 0.1 s are drawn beside it. What the map paints, and from which numbers, does not change.

| ID | Criterion | Passes if |
|---|---|---|
| K25 | The colours of the three scales against the background; the place on the scale of a healthy machine (200 rad/s, 60 N·m) and of the same one with a mechanical ripple and with a current offset, at the severity of `randomize`; the drawn waves against the number beside them | Contrast ≥ 3:1 at both ends and in the middle of each scale; each of the two faults at least 0.15 of the scale over the healthy one, and none out of the scale; highest minus lowest of the drawn wave within 1 % of the number |

K21 and K22 are measured again with the new look.
