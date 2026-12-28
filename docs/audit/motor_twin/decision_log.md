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
| L08 | 2026-12-26 | Protection limits | tight; wide | Overcurrent 1.3 × I_max, bus ±20 %, speed 4000 rpm (profile limit), current sum 10 % of full scale (50 A), frozen sensor 10 ms, open phase below 20 % of the modulus | The sum of the pre-registered sensor errors can reach about 42 A (3 × 5 A of offset, 2 % of gain, 5σ of noise) and a phase may read 295 A at 1.15 × I_max. Tighter limits would trip on a healthy machine |
| L09 | 2026-12-26 | C1 failed at first (5.4e-5 per unit against 1e-5) | shorter sequence; double accumulators; compensated sum | Compensated (Kahan) sum in the three integrators of the C core | The error was the float32 drift of the integrators in long open-loop replays. Neither the sequence nor the limit was touched. The C28x FPU has no double. After the change: 4.2e-6 |
| L10 | 2026-12-26 | A lost link: "ramp to zero with its own loop" (round document §3.4) or "trip" (§3.5, S1 ≤ 20 ms)? | open the inverter at 20 ms; ramp and then open | The loss is latched at 20 ms and the controlled ramp starts; the output is disabled when the motor stops | Both texts hold only this way. Opening the inverter at speed leaves the motor uncontrolled. Declared in S1. **Closed on 2026-12-26 by Luciano's decision 4 of the closing round:** the ramp stays, with a maximum time and a bus voltage limit (L27) |
| L11 | 2026-12-26 | Dense layer and ReLU in the core | new code; `ai/c2000_kit/spade_nn.c` | Reuse `spade_dense` and `spade_relu` from the kit | They are already measured on the C2000 |
| L12 | 2026-12-26 | How does the twin run a DRY_RUN build in closed loop? | a special build; a separate output bit | `SPADE_OUT_VALID` (no trip) is separate from `SPADE_OUT_GATES`, which a DRY_RUN build never sets. The twin applies duties while VALID is set | One binary for the PC, the emulator and the board, with nothing that could energize a stage |
| L13 | 2026-12-26 | Reference speed | step; slope | An internal slope of twice the nominal maximum acceleration | It only limits light machines, and keeps the speed PI out of deep saturation |

## Self-reviews

**MT4 (2026-12-26).** Diff reread from `bfc15dc`.
- *Does the controller see a true value?* No. `FocController.step` and `CoreBatch.step` raise `TypeError` on anything but `Measured`; tested. The sweep passes `cond.omega_ref_rad_s` (the request) and nothing else. The episode length and the load instant do depend on the randomized motor, as pre-registered, and the controller does not receive them.
- *Was `test` used more than once?* No. One run, at commit `f9b73c4`; the script refuses a second one while its report exists.
- *Any number without a command?* No: every report names its command and commit.
- *Anything not executed shown as `pass`?* No. M3 and C3 are not measured yet and appear nowhere as `pass`.
- *Weak point declared:* E5 passes with a wide margin because the declared cycle is 60 s and the thermal parameters are assumed. It says little about a real motor.

## Decisions, continued

| ID | Date | Question | Options | Choice | Reason |
|---|---|---|---|---|---|
| L14 | 2026-12-26 | On which FOC does the AI residual act? | the designed FOC; the tuned one (A) | A | The rival of R1 is A. Starting from it, the comparison measures only what the network adds |
| L15 | 2026-12-26 | The first tuning stopped at the search bounds (2 of 3 seeds) | accept it; widen the bounds | Widened, with a ripple penalty, and repeated from zero | A rival held back by the bounds would make R1 easier for the AI. Only `tuning` had been used |
| L16 | 2026-12-26 | Expert of method C | FOC with the true gains; one-step prediction with the true model | One-step prediction, bounded to ±10 % | Its label is exactly a residual of A in the same loop, so it needs no second set of integrators |
| L17 | 2026-12-26 | Where does the detector run? | all on the ESP32-S3; split | The residual accumulates next to the current loop; the ESP32-S3 receives 27 numbers every 100 ms and decides | The residual needs every 100 µs sample, and the link cannot carry them |

## L18 — SiL harness: when the load enters (2026-12-26)

- **What happened.** The first SiL run gave T3 a speed error of 1.71 times the E3 limit in 1 of 10 conditions (validation 7), with T1 and T2 at 0.10.
- **Cause.** The harness, not the controller. The Raspberry Pi trajectory accelerates at 400 rad/s², so the load entered in the middle of the ramp. In that condition the torque left was small, and the run ended while the motor was still accelerating (215 of 254 rad/s). In gate 1 the load enters after the acceleration.
- **Change.** In the three topologies, the load time and the duration move by `|ω_ref|/400 + 0.1 s`. The limit is the same. SiL is not one of the pre-registered criteria of §5; it is an extra check of gate 3.
- **What it leaves out.** A load step during the ramp of a T3 system is slower to settle, by design. It is not covered by a limit.

## L19 — What the gate trusts (2026-12-26)

- Evidence of a controller lives in `<artifact>/evidence/` and carries the artifact id, the hash of its numbers and the hash of the C sources. If one differs, the check is `not_executed`.
- The gate compares the **values** with the limits of `criteria.md` again. The `pass` flag of an evidence file is not read.
- E1–E5 count only from the complete `test` partition (2,000 conditions).
- The manifest has its own hash. It detects an accidental change; it is not a signature.
- Bring-up has no `GO` in the code: with every check passed it is still `INCOMPLETE`.

## L20 — The new page and the assistant's coverage matrix (2026-12-26)

- **What happened.** With the page "Motor Twin" the matrix went from 881 to 878 correct answers: the word "motor" was now in the name of two pages, so four questions that only share that word (thermal analysis of the motor, the magnet motor with different inductances) got "DC Motor or Motor Twin?".
- **Why new synonyms could not fix it.** The rule reads the page's title, not its synonyms, and the title is fixed by D11.
- **Change.** A new optional field `vague_name: false` in the new entry of `assistant_synonyms.yaml`. The page is found by its name and is not offered for a request that only says "motor". Every existing entry behaves as before; no threshold changed.
- **Also.** The map must stay under 20,000 characters (existing test): the texts of the new entries are short and two lines of the map's preamble became one. The page has no entry in `configs/examples.yaml`: that file only accepts scenarios of the registered plants, or guides of registered features; the page's steps are in the map.

## L21 — Self-review on closing MT6 and MT10 (2026-12-26)

Asked by the round document. Checked with `grep` over `src/driveflow/twin` and `experiments/motor_twin`:

| Question | Answer |
|---|---|
| Does a controller or the detector receive a true value? | No. `out.true` is read only by metrics (`experiment`, `sweep`, `sil`, `gate`) and by the training losses and rewards (`diff_policy`, `rl_attempt`, `distill`), which do not exist at run time |
| Was `test` used more than once per controller? | No. The scripts refuse a second run and refuse uncommitted code. The designed FOC used it in MT4; its stored result is reused, not repeated |
| Is there a number without a command? | No: every report under `docs/audit/motor_twin/` names its command |
| Is anything that was not executed shown as `pass`? | No. M3 and everything that needs a board is `not_executed`, and the bring-up verdict cannot be `GO` |
| Is there an approval file, or a `RUN` mode? | No |
| Were `sim/`, `datagen/`, `control/`, `ai/` or `pyproject.toml` changed? | No: `git diff bfc15dc` is empty for them |

## L22 — The default artifact is the designed FOC, not the tuned one (2026-12-26, after `test`)

- **Seen:** on `test` the tuned FOC tracks the current 7.65 % better than the designed one, but it breaks E2 in 1 of 2,000 conditions, and its C core breaks C1 (5.8e-05 against 1e-05) and C2 (i_q 0.85 % of I_max against 0.5 %).
- **Decision:** three artifacts are kept: `foc` (designed, the default), `foc_tuned` and `residual`. The last two keep their `NO-GO`.
- **This choice was made after seeing `test`.** It selects nothing new: each controller has its own pre-registered verdict from its own single run, and only the designed FOC met every criterion. No gain, limit or threshold was changed.
- **C1 and C2 of the tuned FOC:** not investigated further. The likely cause, not confirmed, is rounding in the current integrator with the larger gain.
- **Detector:** its thresholds were fitted and tested with the motors driven by the designed FOC. With the other two controllers they were not evaluated.

## L23 — The typo "PLCS" and the last bit of a score (2026-12-26)

- **Seen:** the first full suite of the closing commit had five failures, all caused by this round. Three were an encoding not declared and two hard-coded paths. The other two were the assistant's: "PLCS" was no longer a clear match for PLECS Plant Studio.
- **Cause:** its similarity is exactly 0.80, the limit of a clear match. The new map entries change the word weights, and the weighted mean came out as 0.7999999999999999.
- **Decision:** the score is rounded to 12 decimals before it is compared. The limits (`CLEAR`, `DOUBT`, `MARGIN`) and the existing synonyms were not touched. Coverage matrix: 882, the same as before the fix (881 on `dev`).

## L24 — The page on a computer without a C compiler (2026-12-26)

- **Seen:** CI on Windows (`gui-browser`, run 51996591295). The page raised "the C core is built with gcc on Linux and macOS only" when a run was launched. The same would happen on Linux without gcc.
- **Decision:** there the page simulates with the Python reference controller, which C1 and C2 tie to the C core, and states that it has no protections. The board comparison and the detector are declared unavailable, because they only exist in C. Provenance names the engine that ran.
- **Not done:** building the core with another compiler on Windows.

## L25 — A frame stamped before the click (2026-12-26)

- **Seen:** while checking L24 in a real browser, Play from the start sometimes raised a JavaScript error: the first animation frame may carry a time earlier than the click, so the replay went to sample −1.
- **Decision:** the step is never negative. The browser test V1/V4 now forces that case; it fails without the fix.

## L26 — Line ends are not a change (2026-12-26)

- **Seen:** CI on Windows (run 52001644897). Git checks text files out with CRLF there, so the hashes of the shipped artifacts and of the C sources did not match, and the page offered no artifact.
- **Decision:** the hashes of text files are taken with LF line ends. On Linux and macOS every hash is the same as before, so no evidence changes. A changed number still makes the artifact fail (test).

## L27 — Two limits for the ramp, and for every braking (2026-12-26, task T2)

- **Decided by Luciano:** ramp with a maximum time and a bus voltage limit, then the cut. Band +13 % to +18 %, trip at +20 %.
- **Ours:** "the braking torque falls linearly" is read as a limit of T_max × k on the torque opposed to the speed. A small braking torque is therefore not reduced until the limit reaches it. The limit is refreshed every 100 µs, not with the 1 ms speed loop.
- **Where the numbers live:** in `spade_limits_t`, computed from the profile. The maximum time is an integer number of periods, rounded down.
- **Python:** the voltage limit is in the reference controller. The ramp belongs to the protections, which exist only in C; `control/limits.py` has its float64 reference (`LinkRamp`) and a test compares both.
- **Gate:** the bus is an input. A stiff bus cannot fail B2, so with it B2 is stated as not judged.

## L28 — The test bench in C: what the instructions left open (2026-12-27, W1 and W2)

- **Same bits.** The bench defines its own `sin`, `cos`, `exp` and `log1p`; the controller receives them through a private `math.h` in `testbench/csrc/shim`, so no file of `twin/csrc/` changes. `core_sha256()` is the same as before the round.
- **Random numbers.** A generator of its own, in the state. The noise is not NumPy's: K1 is measured without it.
- **Holding brake.** 200 N·m, assumed. It closes when the output is open and the load is one that pushes (`constant`).
- **Rest in a duty.** "Rest" keeps the output on at zero speed. A mode ends with a controlled stop.
- **Torque control** has only the modes Manual and Custom; the others ask for speeds.
- **Detector.** It has an opinion only at a constant point, from 20 to 280 rad/s and with at least 30 A of i_q (AI-N88). It learns a new healthy reference when the winding has moved 3 °C, chosen on `tuning` seeds: without that, a motor that only warms up is reported. The bench reports an alarm with 3 windows in a row over the limit; the published rate is per window.
- **Open output.** The bench blocks the currents of a faulted machine (`block_faulted = 1`); `TwinPlant` does not (S-30).

## L29 — K4 failed in one part, and K4b (2026-12-27, W1)

- **Seen:** no trips, but 7 of 1,000 motors burnt more than 1 % without braking, all in the first 0.1 s of a run that starts already turning (35 J at most).
- **Decision:** K4 stays failed. The change of what is counted is declared as K4b and was measured on 1,000 new seeds. S-27 stays open; its status is Luciano's to decide.


## L30 — Test bench: choices made without asking (2026-12-27, W3 to W7)

- **Blocks B and C are merged together.** W5 and W6 were ready before the suite of block B could run; one suite and one CI cover both. Block A has its own merge.
- **The angle on the screen from 1× on** turns at a fortieth of the real speed, and the scene says "rotation shown slower than simulated". Up to 1:10, paused or looking back, it is the angle of the engine.
- **The controller's count of periods** counts only the periods in which it ran. A first version of the card counted every period since the start; it was corrected before the merge.
- **The state has the same octets in both builds.** That counter moved the pointer of the controller by 4 octets and the hash of the browser stopped matching the native one, with the same simulated values. A browser test found it; a check at compile time prevents it now.
- **K8, the checker:** in the first measurement 1 of 60 texts differed because Python rounds an exact tie to the even digit and the browser does not. The checker was corrected, not the page or the limit, and everything was measured again.
- **Without a graphics card** the scene starts in low quality and draws at most five pictures per second. The numbers and the controls do not wait for it.
- **An older test changed its premise:** `test_motor_twin_scene.py` required that no model was loaded before opening the scene of *Simulate*. The first tab now loads the same files; the test checks that the scene itself is not on the page.
- **A picture of the bench can be blank** in Chrome without a window and with its Vulkan path when most of the scene is outside the window. It does not happen with the OpenGL path; it is not a defect of the page.
- **Comparing two saved runs** is a third option of the tab Compare, not a new tab.

## L31 — X1: the start with alignment lives only in the test bench (2026-12-27)

- **Where:** `twin/testbench/csrc/testbench_align.c`, around the unchanged controller, with a second set of parameters. Nothing under `twin/csrc/` changed, so the C2000 kit is still valid.
- **Off by default.** A run without it has the same results as before; the hash of the state changed, because the state has new fields, and all the evidence was measured again.
- **Two declared differences** with the Python study (criteria 5.13): the voltage is measured, not limited to 10 %, and the speed reference of the search grows from zero.
- **When it does not find the angle the drive does not start.** It goes back to "ready" and gives the reason. After the power goes off, the angle is not known any more.
- **A stop during the sequence opens the output**: 20 A and 5 rad/s at most do not need a controlled stop.

## L32 — X2: the guided tour (2026-12-27)

- **It presses the same commands as a person**, on a run of its own; nothing is recorded or drawn apart. If the bench is in use, it asks before it starts a new run.
- **60 s on a computer that keeps up.** Three steps wait for the bench (charged, running, tripped), so a slow computer takes longer.
- **X3 and X4 were not done:** two benches side by side and the torque-speed curves stay as ideas for another round.

## L33 — Decisions of Luciano on the report of the 3D bench (2026-12-27)

- **S-27 stays open** until the real braking resistor is known.
- **K4b is the criterion of the resistor from now on.** K4 stays recorded as not met.
- **S-30, S-28 and the alignment in the firmware go together in one round**, after the C2000 kit is measured. Not started.
- **`v0.6.0` is published after the workshop of 5 January 2027.**
- **The FMU test on Windows** is explained to Luciano, not done.
- **AI-N88:** one limit of i_q for the whole page, by criterion K18 (section 5.15 of `criteria.md`, on its own branch).

## L34 — The chosen board comes to the main place (2026-12-27, Luciano's point 8)

- **The board is a choice of the view.** It sends nothing to the engine: the same set-up and seed give the same bits with any board (K16). The set-up changes only when the
  board is not in it, through the same new run as always, and a run in progress asks first.
- **Real proportions.** The ESP32-S3 is small next to the C2000, so its camera is nearer; the model is never enlarged. The whole C2000 stays in the picture, because it is the one that
  runs the current loop, and the scene says so with a fixed text.
- **The cables end at the connectors that carry those signals** in the models: the PWM header for the drive and the serial header for the link. The models are illustrative; it is not a wiring diagram.
- **S-31 was found here:** with NVIDIA and OpenGL some frames lost objects. There the scene draws at twice the resolution instead of using MSAA.
- **On a phone** the card goes under the boards and leaves the buttons of the views free.

## L35 — One limit of current for the opinion of the detector (2026-12-27, Luciano's point 1)

- **10 A, by K18.** The decision was written before measuring: 10 A if every band from 10 A up has at most 2 % false alarms, otherwise 30 A. No other value was tried. The band from 10 to 15 A
  passes with little margin: 1.8 %, 95 % interval 1.4 to 2.3.
- **The partition was not used until the program was right.** The trial on `tuning` gave far more false alarms than the reference loop on the same machines: the bench learned the healthy
  reference too early (AI-N89). It was corrected first, and the criterion says so.
- **The correction is in the C of the bench** (`testbench/csrc`), not in `twin/csrc`: the kit of the C2000 is still valid. The wasm and the examples were built again.
- **It is a rule of the screen.** The network, its thresholds and the evidence of F1 are the same, so AI-N88 is mitigated, not corrected.

## L36 — One controller at a time, and a map of the motor (2026-12-28, Luciano's order)

- **The chosen board replaces the other one.** Luciano: a bench will never have the three. Asked who controls the motor when the ESP32-S3 or the Raspberry Pi 5 is chosen, they decided: the chosen
  board. It changes L34, where the C2000 stayed in view and kept the current loop.
- **A new set-up of the engine, `one`:** ramp, control, protections and detector on the same chip, at the same periods, with no link. T1, T2 and T3 give the same bits as before; they stay in the
  engine and in the command line, whose default did not change, because the gate, the evidence and the saved runs use them.
- **It is an assumption, and the page says it in the card:** no board was measured doing all of it in 100 µs, and no firmware of SPADE does it today. Each card says what exists for that board.
- **Changing the board does not restart the run,** because no number depends on it (K19). The saved run and its report name the board chosen when it was saved.
- **Vibration is not painted, because the twin has none.** Luciano asked for vibration, torque or temperature, one at a time. The third map is the pulsation of the torque, which the engine does
  compute and which shows a mechanical ripple or a sensor with an offset; the page says that it is not a vibration level. A real map of vibration needs a model of the structure and of the radial forces.
- **The example "Link lost while running" was replaced** by one with an offset in a current sensor: the bench has no link any more.
- **Colours:** one hue for a magnitude, two around grey for the torque, which has a sign, and stripes for what has no value.

## L37 — The wiring of each board (2026-12-28, Luciano's order)

- **Three cables for each board instead of one tube:** control, encoder and the supply of the board. Luciano asked for a more realistic connection. They are clamped to the
  plate and end on the connectors that the models of the boards already have.
- **The control cable goes in view, in one piece, from the free gland of the drive to the board.** The first version hid it in the wire duct; Luciano wanted to see what joins the board and the drive.
  The cables of the encoder and of the supply still come out of the duct.
- **The ESP32-S3 sits on a terminal adapter,** because the pins of its module point backwards: the adapter is generic, like the rest of the bench.
- **It is a drawing.** No wire has a pin, a signal or a length. The page and the guide say it, because a drawing that looks real can be taken for a guide to connect a board.
- **The cables stretch while a board is being changed** instead of being drawn again: the change makes no new geometry (K24).
- **The first drawing did not meet K23** (wires 5.5 mm from the terminals of the drive, three plugs 1.1 to 1.3 mm out). The drawing was corrected, not the criterion.

## L38 — The look of the map of the motor (2026-12-28, Luciano: "it looks bad")

- **The parts without a value are glass, not stripes.** The stripes said "no value" but were the most visible thing of the picture and covered the stator and the rotor.
- **The pulsation has a logarithmic scale, 1 to 100 N·m, and its two waves beside it.** On the straight scale up to 30, a healthy motor (2 to 5 N·m) was always dark and a strong ripple was out of it.
- **The parts are lit,** so the colour of the picture is lighter or darker than that of the scale. The mark on the scale and the number give the value.
- **One hue for each magnitude, as before (L36),** with a lowest colour that can be told from the background: 3:1 at least (K25). The first try gave 2.3 and 2.5 at the low ends; the colours were changed, not the limit.
- **K19, K21 and K22 were measured again with this look.** K20 was not: it does not depend on the drawing, and the engine is the same as when it was measured (`0c6fa06`).
