# SPADE v0.6.0 — DRAFT

**DRAFT. Not released:** no version bump and no tag. Luciano decides.

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.6.0 adds the **motor twin**: a simulated PMSM drive that runs the controller's own C code before a motor exists.
The earlier simulations, plants, defaults, models and trained envelopes are unchanged.

## New

- **Motor Twin page** (Design & Control): simulate, compare, targets and gate report, with an optional 3D scene that
  replays the run. The scene works offline.
- **Test bench, the first tab of Motor Twin:** a 3D bench that you operate while it runs. It has a motor, a torque meter, a
  load, a drive with its supply and braking resistor, one control board (a selector changes it: C2000, ESP32-S3 or Raspberry Pi 5), a screen and an emergency stop. The controller
  is the C code of the boards. It has thirteen operating modes, hours of duty in seconds, faults, slow synthetic ageing, a
  timeline to go back to any instant, runs that can be saved, repeated bit by bit and reported, and a guided tour of one minute. It runs in the browser,
  offline and without a compiler. The bench is assumed and generic; no bench exists.
- **PMSM twin with non-idealities:** delay, dead time, ADC, encoder, offsets, thermal model and seven faults.
- **Controller core in C99** (float32) with latched protections, each tested by injection. `DRY_RUN` is the default and `RUN` does not
  exist.
- **Three board projects:** TI C2000 F28379D, ESP32-S3 and Raspberry Pi 5, each with a computed support level.
- **Go/no-go report.** It never allows a motor to be energized.
- **Command line:** `python -m driveflow.twin` (`docs/MOTOR_TWIN.md`).

## Fixed

- **AI-N87:** the app sends nothing outside the computer by itself. The tab icon is a local file, Streamlit's usage
  statistics are off, and the video players of the Overview load only when you turn them on.

## Results (simulated)

- **Designed FOC, the default:** meets E1–E5 in 2,000 of 2,000 unseen conditions, and the C core matches Python.
- **AI residual: did not meet its criterion.** It improves the current tracking of the tuned FOC by 2.44 % (95 %
  interval 2.34–2.53 %; 5 % was asked) and exceeds the peak-current limit more often. It is not used.
- **Tuned FOC: not used either.** It exceeds the peak-current limit in 1 of 2,000 conditions.
- **FOC tuned again, with hard limits: not delivered.** 37 % less speed error after a load step, but one more overvoltage
  trip in 2,000 brakings on a bus that absorbs nothing.
- **Fault detector:** a small network in C, with fixed thresholds as backup. Its weakest fault is detected in 92.3 % of
  the simulated cases (95 % interval 86.7 to 95.6; the limit is 90 %), with 0.7 % false alarms. It is a suggestion that
  requires verification and never trips the drive.

## Fixed

- **S-31:** in the test bench, with an NVIDIA card and Chrome's OpenGL mode, some frames lost whole objects.
- **S-32 and S-33:** a saved run could be called different on another computer: the thermal step of the set-up changed in its last bit with the processor, and the engine depended on the rounding mode that another library could leave.
- **S-26:** the reference integration with `ScipySolveIvpSolver` (`RK45`, `DOP853`) was less accurate than its tolerance
  suggests (up to 3.4e-5 NRMS). It now returns a new array from each call. GEM 3.0.3 has the same defect, so these two
  solvers no longer follow GEM bit by bit. No default uses them.

## Known issues

- **No board was connected.** Execution time on the C2000 is not measured. The ESP32-S3 binary ran only in QEMU, which
  gives no timing. The Raspberry Pi 5 code ran only on a PC.
- **S-27 (Medium, open):** on a supply that absorbs nothing, the voltage limit leaves the drive without holding torque
  while the bus capacitor is charged: a load that keeps pushing, such as a hanging weight, turns the stopped motor
  backwards. A load that only opposes the motion, such as friction, does not. With less than 20 mF some
  brakings also trip by overvoltage. The default bus of the twin absorbs all the energy and does not show either.
- **S-28 (Low, open):** the C core matches the Python controller within 1e-5 of the available voltage in 990 of 1,000
  simulated conditions; in the other 10 the difference reaches 1.2e-4. The gate accepts up to 2 % of the conditions over
  1e-5 and none over 2.3e-4, one step of the PWM.
- **S-30 (Low, open):** with the output open, the Python twin keeps 11 to 29 A in a motor with an open phase or unequal
  phase resistances. The test bench does not.
- **AI-N88 (Medium, mitigated):** at low current the fault detector gives false alarms on a healthy machine. Below 10 A of i_q
  the page and the bench say "Not evaluated: current too low". Between 10 and 30 A it can miss a resistance asymmetry (22 to
  48 % found) or a gain error of a current sensor (78 to 86 % found), and the page warns.
- **In the test bench one board does everything** (ramp, control, protections and detector). That it has time for it in 100 µs is
  assumed: it was measured on none, and no firmware of SPADE does it today.
- **The test bench does not model** vibration (its map shows the pulsation of the torque, which is not a vibration level), or the switching of the inverter. It assumes the angle of the rotor is known; its option
  to find it first is a study that the firmware does not have. Its braking
  resistor avoided every trip in 2,000 simulated brakings, but one part of its criterion failed: in 7 of 1,000 motors it
  burnt more than 1 % of the energy without braking, in the first 0.1 s.
- **On Windows, or without `gcc`, the C core does not run in Python.** Outside the test bench, the page uses the Python reference controller, without the
  protections, and says so; the board comparison and the detector are not available.
- `board_map.h` holds placeholders: no power stage is defined.
- The stock motor is a 330 V, 400 A traction motor from the literature, not a bench motor. Inertia, friction and
  thermal values are assumed; temperatures are uncalibrated.
- The assistant explains the new page but cannot drive it.
