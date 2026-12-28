# Motor twin

**Status: in development (round 2026-12-26, branch `round/v060-motor-twin`). Everything here is SIMULATED.** No board has been flashed and no motor has been energized. The pre-registered criteria are in [`audit/motor_twin/criteria.md`](audit/motor_twin/criteria.md) and the technical decisions in [`audit/motor_twin/decision_log.md`](audit/motor_twin/decision_log.md).

The motor twin simulates a PMSM drive with its non-idealities, tunes or trains a controller on it, exports the controller to portable C for three boards and writes a go/no-go report **before** a real motor is touched.

## 1. Architecture

```
profile ──> plant (PMSM, inverter, sensors, thermal, faults) ──measured──> controller (Python float64 | C float32)
                │                                                              │
                └──true──> metrics only                                        └──> duties, enable
randomization ──> gate 1 (envelope)    C core ──> gate 2 (code) ──> gate 3 (parity) ──> targets/ ──> gate 4 (commissioning)
```

| Piece | Path | What it does |
|---|---|---|
| Profile | `twin/profile.py`, `configs/motor_twin/profiles/` | Motor parameters with unit, convention and source |
| Plant | `twin/plant/` | One right-hand side `f(x, u, p, xp)` for NumPy and TensorFlow; RK4; batched |
| Control | `twin/control/` | FOC reference (speed PI, MTPA, current PI) and the bounded residual policy |
| C core | `twin/csrc/`, `twin/cbridge.py` | The same controller in C99 float32, called from Python through `ctypes` |
| Training | `twin/train/` | Classical tuning, differentiable twin, distillation, bounded RL attempt, fault detector |
| Targets | `twin/targets/`, `configs/motor_twin/targets/` | Adapters for the C2000, the ESP32-S3 and the Raspberry Pi 5: I/O, timing and safety only |
| Gate | `twin/gate/` | Checks, report and the two verdicts |

**Contract.** `TwinPlant.step(u_ab_v, dt_s)` returns a `TwinOutput` with two separate parts: `measured` (what a firmware sees) and `true` (metrics only). The controller only receives `measured`.

## 2. How it fits in SPADE

| SPADE module | Use |
|---|---|
| `control/classical/pmsm_foc.py`, `sim/` | Source of the stock parameters and of the reference `pmsm_v1`. **Not modified** |
| `optim/` | PSO and Bayesian optimisation for the classical tuning |
| `ai/c2000_kit/` | Board bring-up, linker map and Makefile style |
| `integrations/plecs/manifest.py` | Validates the exported PLECS template (**not executed in PLECS**) |
| `jobs/`, `runs/`, `viz/components/` | Long sweeps and the "Motor Twin" page |

## 3. Differences from `pmsm_v1`

`pmsm_v1` is a current-step bench: fixed inertia of 5 kg·m², voltage held in the **rotor** frame, no delay, no sensor model, no thermal model and no faults. The twin holds the voltage in the **stator** frame, as an inverter does; `hold="dq"` exists only to compare both.

## 4. Ideas taken from FirmLab

FirmLab (`10fefa5`, MIT) was read as a reference; no code is copied or imported.

| Idea | Here |
|---|---|
| The support level is computed, never declared (`levelOf()`) | `Described` → `Host-tested` → `Cross-compiled` → `Emulated` → `Board-measured`, each with its evidence file |
| Declarative board file | `configs/motor_twin/targets/*.yaml`; every fact carries its source or `not documented` |
| State per peripheral, only what was actually tried | `ok`, `partial`, `missing` |

## 5. Commands

Run from the repository with the environment active (`uv pip install -e ".[dev,viz]"`). They write under `workspace/`, which is not committed.

```bash
# 1. Run the twin with the controller's C core (needs gcc)
python -m driveflow.twin run --engine c --speed 200 --load 60 --duration 0.6

# 2. A small training example: tune the FOC, then train the bounded residual on it
python -m driveflow.twin tune --quick --out workspace/motor_twin/tuning.json
python -m driveflow.twin train --quick --tuning workspace/motor_twin/tuning.json --out workspace/motor_twin/residual_example

# 3. Export a controller to the three boards
python -m driveflow.twin export --target all --out workspace/motor_twin/export

# 4. Go/no-go report of that controller
python -m driveflow.twin gate --artifact workspace/motor_twin/export/artifact --topology T1

# 5. One hour of duty S5 on the simulated test bench, in about 20 s (needs gcc)
python -m driveflow.twin testbench --mode S5 --hours 1
python -m driveflow.twin testbench --list

# 6. The page
streamlit run src/driveflow/viz/app.py    # Design & Control -> Motor Twin
```

- **Without `gcc` (Windows, for example)** the C core does not run. The page then uses the Python reference controller, which is the same control law **without the protections**, and says so. The board comparison and the detector are not available there.
- `--quick` is a small example, not a real tuning or training.
- `gate --measure` first runs the parity, the static review, every trip and the software in the loop (a few minutes). Without it, a new artifact is `INCOMPLETE`: nothing was measured on it.
- Sweeps of up to 1,000 simulated motors run as a job from the page (tab **Gate report**). The partition `test` belongs to the experiment scripts and is used once per controller.
- Long runs of this round: `experiments/motor_twin/` (each script states its command).

## 6. Controllers

| | What it is | Where |
|---|---|---|
| FOC | Speed PI (1 ms), MTPA table, current PI with feed-forward and circular voltage limit (100 µs) | `twin/control/foc.py` |
| FOC, tuned | The same with multipliers found by Bayesian optimization on `tuning` | `twin/train/tune.py` |
| FOC + residual | A network of at most 100 MAC adds at most ±10 % of the voltage limit. With zero weights it is the FOC | `twin/control/residual.py` |

**The designed FOC is the default** (`configs/motor_twin/artifacts/foc`): it is the only one that met every simulation criterion. The other two are kept as measured, with the gate verdict `NO-GO`:

- **`foc_tuned`** follows the current 7.65 % better than the designed FOC, but one of 2,000 conditions exceeds the peak-current limit (E2) and its C core exceeds the parity limit C1 (it also exceeded C2 as it was defined until 2026-12-26).
- **`residual`** (the AI) improves the tuned FOC by 2.44 %, below the 5 % asked, and exceeds the peak-current limit in 60 of 2,000 conditions and the same parity limit. **The AI did not earn its place** ([`mt6_r1.md`](audit/motor_twin/mt6_r1.md)).

**A second tuning, with the peak and the parity as hard constraints, was not delivered either** (T3, [`t3_verdict.md`](audit/motor_twin/t3_verdict.md)). It lowers the speed error after a load step by 37 % on 2,000 new conditions and meets E1–E5, C1, C2, S1 and B1. It does not meet B2: on a one-quadrant bus of 20 mF it gives 1 overvoltage trip in 2,000 brakings, and the designed FOC none. The faster candidates failed the parity criterion C2 of that round, because high speed gains amplify the quantization of the encoder ([`t3_parity.md`](audit/motor_twin/t3_parity.md)).

An artifact is a folder with the numbers, the generated C tables, the profile and their hashes; nothing is registered in `ai/registry.py`.

**Protections** (`csrc/spade_safety.c`): overcurrent, bus over- and undervoltage, overspeed, overtemperature, NaN, current sum, frozen encoder, frozen current, open phase, link loss, period overrun and watchdog. A trip latches: only a reset clears it.

**Braking and a lost link** (T2, [`t2_braking.md`](audit/motor_twin/t2_braking.md)):

- **Voltage limit.** Above +13 % of the nominal bus voltage the torque opposed to the speed is limited; at +18 % it is zero; the trip is at +20 %. It acts in every braking, in Python and in C. Below +13 % the controller is bit-identical to the one without it.
- **Lost link.** 20 ms after the last message the speed is ramped to zero. The output is cut when the motor stops or after the maximum time, twice what the ramp needs from the highest reference (0.695 s with the stock profile). A heavy motor is therefore cut while it still turns.
- **Bus option of the twin.** `stiff` (default) absorbs any energy. `one_quadrant` is a capacitor and a source that absorbs nothing; its capacitance is assumed. The page, the command line (`--bus`, `--bus-mf`, `--brake`) and the gate say which one was used.
- **With `one_quadrant` the limit is enough only with a large capacitor:** 20 mF gives no overvoltage trip in 2,000 brakings; 5 mF trips in half of them.
- **Known hazard, S-27:** with the capacitor charged, the limit leaves no holding torque, and a load that keeps pushing turns the stopped motor backwards. **It depends on the load** ([`u3_s27.md`](audit/motor_twin/u3_s27.md)): on 20 mF, 329 of 1,000 motors reach the overspeed trip with a constant torque (a hanging weight), and none with a load that only opposes the motion (friction). A real bench needs a braking resistor or a supply that absorbs energy.

**Residual detector.** It compares the machine with its own healthy reference at a constant point, in windows of 100 ms. Its output is an *AI SUGGESTION — REQUIRES VERIFICATION* and never trips the drive. Without a healthy reference it says nothing. Results on 2,000 simulated episodes: [`mt7_f1.md`](audit/motor_twin/mt7_f1.md).

- **What answers is a small network (1,584 MAC, float32 C)**, on the ESP32-S3 every 100 ms and on the PC. The C2000 runs only the accumulator. On the same windows C and Python differ by at most 1.9e-06 in the score and never in the alarm ([`t4_detector_net.md`](audit/motor_twin/t4_detector_net.md)).
- **It meets F1 by a small margin.** Its weakest fault is the resistance asymmetry (+50 % in one phase): 92.3 % detected, with a 95 % interval of 86.7 to 95.6 %. The limit is 90 %, so the lower end is below it. It is an average over all loads.
- **It gives an opinion only from 10 A of i_q and from 20 to 280 rad/s** (AI-N88, [`detector_limits.yaml`](../configs/motor_twin/detector_limits.yaml)). Below that the page says *Not evaluated: current too low*. Between 10 and 30 A it warns that a resistance asymmetry or a gain error can be missed. By i_q ([`w9_detector_current.md`](audit/motor_twin/w9_detector_current.md)):

  | % on simulated machines | 0–3 A | 3–6 A | 6–10 A | 10–15 A | 15–20 A | 20–30 A | > 30 A |
  |---|---|---|---|---|---|---|---|
  | False alarms, healthy windows | 26.3 | 12.6 | 4.7 | 1.8 | 0.8 | 0.3 | 0.0 |
  | Open phase | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
  | Phase resistance asymmetry (+50 %) | 44 | 25 | 16 | 22 | 29 | 48 | 94 |
  | Demagnetization (to 80 %) | 100 | 100 | 100 | 100 | 100 | 100 | 99 |
  | Mechanical ripple | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
  | Current sensor gain (+10 %) | 48 | 56 | 65 | 78 | 81 | 86 | 99 |
  | Current sensor offset | 100 | 100 | 100 | 100 | 100 | 99 | 99 |
  | Encoder offset (10°) | 100 | 100 | 100 | 100 | 100 | 100 | 99 |

- **The fixed thresholds are the backup.** They answer when the artifact has no network or when it gives no finite number. They do not meet F1: they find 50.7 % of those asymmetries.
- Both were measured with the designed FOC and at a constant operating point.

## 7. Boards

| Board | Loop | Topologies |
|---|---|---|
| TI C2000 F28379D | Current and speed, protections, 100 µs | T1, T2, T3 |
| ESP32-S3 | Speed reference 1 ms, detector 100 ms | T2, T3 |
| Raspberry Pi 5 | Supervision 10 ms | T3 |

- The level each board has reached is computed from evidence files: [`mt8_targets.md`](audit/motor_twin/mt8_targets.md) and the tab **Targets**.
- **C2000:** `replay` repeats stored vectors and counts cycles; it does not configure PWM. `dryrun` configures ePWM, ADC, the comparator trip and the interrupt with the gates forced off and the pins never connected. **Neither has been executed on a board.**
- **Channels, scales and dead time in `board_map.h` are placeholders.** No power stage is defined.
- `python -m driveflow.twin kit --target c2000 --artifact <folder> --out <folder>` prepares the measurement: binary, vectors, expected values and an empty sheet. No SPADE command loads a board.

## 8. The go/no-go report

Four gates and two verdicts. A check is `pass` only with evidence of that same artifact and of the present C sources. `estimated` and `not executed` never count as `pass`.

| Verdict | Covers | Can be |
|---|---|---|
| Simulation | Gates 0 and 1, code, parity and trips | `GO — SIMULATION ONLY`, `INCOMPLETE`, `NO-GO` |
| Bring-up | Everything | `INCOMPLETE`, `NO-GO`. There is no `GO` for a real motor |

## 9. Before energizing a motor

**SPADE has no path to do it today.** `RUN` does not exist in the code. `SAFE_BRINGUP` does not compile without an approval file, which no part of SPADE writes. These are the conditions that must be met first, by people present at the bench:

1. The motor is defined: a profile with status `BENCH`, measured parameters and no `assumed` electrical value.
2. The sensors are defined in [`sensors.yaml`](../configs/motor_twin/bench/sensors.yaml), which is a template today:
   - phase current, bus voltage, a triaxial accelerometer, an incremental encoder with index and a temperature sensor are declared (Luciano, 2026-12-26 and 2026-12-27), **without model, range, bandwidth or channel**;
   - **the encoder's counts per turn are not known**: 10,000 or more are preferred, and 4,000 are acceptable with the designed FOC (Luciano, 2026-12-27). Besides, an incremental encoder does not know the angle until it sees its index. The dry-run project does not read the index and has no alignment procedure (check `G4-alignment`, pending). A simulated study recommends aligning and then searching the index with the shaft free, and lists what the firmware needs: [`motor_twin_initial_angle.md`](motor_twin_initial_angle.md). SPADE has no sensorless estimator;
   - **the temperature sensor will measure the winding** (Luciano, 2026-12-27). A housing sensor would not complete the check, because the trip limit is the one of the winding. Until the sensor is defined the overtemperature protection is not available: the core is told so with a flag, and no constant takes its place;
   - the phase voltages will not be measured. The controller does not need them.
3. The power stage is defined, and `board_map.h` was reviewed against its real schematic.
4. The worst time of the control step was measured on the board (criterion M3).
5. The hardware trip (comparator to trip zone) was tested with the motor disconnected. The software protections are not enough.
6. The supply is defined, with its bus capacitance. **The bench will have a braking resistor** (Luciano, 2026-12-27) that must act before the bus is 13 % above its nominal value (373 V with the stock profile), where the controller starts to limit the braking torque (S-27). Its resistance, power and activation voltage are not defined, and the twin does not simulate it.
7. The safe state after a trip was checked for that motor. Coasting is safe only if the back-EMF at top speed stays under the bus voltage; the active short circuit has its own current.
8. There is a limited supply, an emergency stop within reach and a guard on the shaft.
9. The approval file was written by the responsible person, by hand, for that artifact and that profile.

## 10. Limits

- **The encoder is assumed:** 16,384 counts per turn. The designed FOC also meets E1–E5 with 4,000 and 10,000 on 1,000 simulated conditions ([`u4_encoder.md`](audit/motor_twin/u4_encoder.md)). `python -m driveflow.twin run --encoder-counts 4000` simulates another one. The index is not modelled.
- **Parity of the C core (S-28).** Since 2026-12-27 the gate judges C1 and C2 on 1,000 conditions that nothing else uses, with a rule fixed after seeing earlier results and declared as such (criteria 5.8). C1: ≤ 1e-5 in 98 % and ≤ 2.3e-4, one PWM step, in all. C2, without the quantization of the encoder: i_q ≤ 0.1 % in 98 % and ≤ 0.5 % in all, ω ≤ 0.1 % in all. The designed FOC passes: 997 of 1,000 inside the first limit of each, worst 4.7e-5 and 0.300 % ([`v1_parity.md`](audit/motor_twin/v1_parity.md)). **The rule accepts S-28, it does not correct it:** over the 1,000 `validation` conditions, 10 exceed 1e-5, up to 1.2e-4 (0.023 V of 191 V).
- Everything is simulated. No parameter was identified on a real machine.
- The stock profile is a 330 V, 400 A traction motor from the literature, **not a desktop bench**. The load inertia and the friction are assumed.
- The thermal model is uncalibrated.
- Demagnetization and mechanical ripple have synthetic-only, uncalibrated amplitudes.
- The bus capacitance is assumed and the inverter has no losses.
- The delays and losses of the links between boards are assumed: no wiring exists.
- QEMU runs the real ESP32-S3 binary, but it does not reproduce the chip's timing: no latency comes from it.
- The exported PLECS template was not executed in PLECS.
- Vibration is not modelled. [`motor_twin_vibration_plan.md`](motor_twin_vibration_plan.md) is a design, not a detector.
- The 3D scene replays a stored run with generic models; it defines no parameter.

## 11. The simulated test bench

`driveflow.twin.testbench` is a second engine: the plant of the twin in C, with the controller, the protections, the detector and the links of `twin/csrc/`, unchanged. It runs some 180 times faster than the motor would, so hours of duty are possible. **No bench exists**: every value around the motor is assumed ([`rig.yaml`](../configs/motor_twin/testbench/rig.yaml)).

- **What it adds to `TwinPlant`:** a load that opposes the motion, quadratic or from a table; a one-quadrant bus with a braking resistor; the torque of the shaft (rigid shaft, derived); energies; an assumed holding brake; precharge, controlled stop, emergency stop and rearm.
- **Operating modes** ([`modes.yaml`](../configs/motor_twin/testbench/modes.yaml)): thirteen, inspired by the duty types of IEC 60034-1. Nothing is certified.
- **Slow ageing** ramps one parameter over hours. It is synthetic, not a life prediction.
- **Record:** up to 4,000 stretches with the lowest, mean and highest value of each signal, the events with their hour, and saved states to return to any instant with the same bits.
- **A run is repeatable:** its setup, seed and commands give the same final state, bit by bit.
- **In the page (tab Test bench, the first one):** the same C files run in the browser as WebAssembly, in a Web Worker, with the bytes of the configuration that Python prepares. Nothing is sent to Python until a run is saved. It needs no compiler, so it also works on Windows, and it asks nothing from another computer.
  - **Operate it:** power on, run, stop, emergency stop, rearm, setpoint, load, faults. The red button and the keypad of the drive answer to a click; clicking a piece opens its card.
  - **Time:** 1:1000 to 60×, or as fast as the computer can; pause and single steps of 100 µs. Up to 1:10 the rotation is the simulated one; from 1× on it is shown slower and the scene says so.
  - **Timeline:** drag it to see any past instant; *Zoom here in slow motion* repeats the 0.2 s before it.
  - **One board at a time:** the selector *Board* changes the controller of the bench: TI C2000, ESP32-S3 or Raspberry Pi 5. The new one takes the place of the other on the panel, with its own cables, camera and card, and does everything alone: ramp, control, protections and detector. The three run the same C, so the run goes on and the numbers are the same. **That a board has time for all of it in 100 µs is assumed**; it was measured on none, and each card says what the firmware of SPADE does today on that board. The set-ups T1, T2 and T3 remain in the command line (`--topology`), and a saved run that used them opens as it was. Each board has three cables with their connectors (control, encoder and its supply). The blue one, of control, goes in view from the drive to the board; the other two come out of the wire duct. **They are a drawing:** no wire has a pin or a signal, and it is not a guide to connect a real board.
  - **Map of the motor**, under the scene: the motor cut open and painted with one quantity at a time; the parts without a value are drawn as glass. *Temperature*: winding and housing, uncalibrated. *Torque*: how much each place around the rotor gives, from the currents and the magnet flux, with sinusoidal windings. *Torque pulsation*: peak to peak in the last 0.1 s, on a logarithmic scale and with the two waves drawn beside it; it is what excites a torsional vibration, **not a vibration level**, because vibration is not modelled.
  - **Saved runs:** repeat them in Python and compare the final state, open them again, download the report, or compare two in the tab Compare. Three examples come with SPADE.
  - **Without WebGL** there is a still image and everything else works. Without a graphics card the picture is light and slow; the numbers are not.
- **Guided tour (60 s):** a button presses the same controls a person has, on a new run: start, 60×, the change of controller, a fault and the return to the trip. It can be paused or left at any moment.
- **Start by finding the angle** (set-up of the run): the bench aligns the rotor with two fields 90° apart and searches the index of the encoder before it runs, the sequence of [the study of the initial angle](motor_twin_initial_angle.md). **A study: the firmware does not have it.** On 1,000 simulated machines without load it found the angle in all, wrong by 2.04° at most, and without an index it always gave up and said so ([`x1_alignment.md`](audit/motor_twin/x1_alignment.md)). Without this option the absolute angle is assumed known.
- **After changing any C file of the engine or of `twin/csrc/`:** `python scripts/build_testbench_wasm.py --compiler "<python with ziglang> -m ziglang cc"` and then `python scripts/build_testbench_examples.py`. Two tests fail until both are done.
- **The detector** has an opinion only where it was measured: a constant point, 20 to 280 rad/s and at least 10 A of i_q (AI-N88). It learns the healthy reference after 1 s at the target speed (AI-N89).
- **Evidence:** criteria K1–K12 in [`criteria.md`](audit/motor_twin/criteria.md), section 5.11, K14–K17 (change of board) in 5.14, K19–K22 (one controller and the map) in 5.16, and the table of [`VALIDATION_SUMMARY.md`](VALIDATION_SUMMARY.md), section 18.1.
