# Go/no-go report — T3

**SIMULATED.** There is no verdict here that allows a motor to be energized.

| Verdict | Result | Meaning |
|---|---|---|
| Simulation | **NO-GO** | at least one check failed. |
| Bring-up | **NO-GO** | at least one check failed. |

Artifact `foc-tuned-476c674cecc1` · profile `spade_pmsm_stock` · 2026-12-27T12:41:49+00:00 · `python -m driveflow.twin gate --artifact configs/motor_twin/artifacts/foc_tuned --topology T3`

**DC bus:** stiff: constant voltage that absorbs all the braking energy; B2 is not judged.

**Not executed or only estimated:** M3 (worst time measured on the C2000); M3e (network time on the C2000, from 81.1 cycles per MAC; the FOC itself is not included); B-esp32s3 (Espressif ESP32-S3: measured on the board); B-rpi5 (Raspberry Pi 5: measured on the board); C3 (ESP32-S3 binary in QEMU against the PC, emulated firmware (QEMU)); G4-motor (the profile is a real, measured motor); G4-bus (supply of the bench: where the braking energy goes); G4-current (phase currents: current loop, overcurrent and open phase); G4-voltage (bus voltage: modulation, over- and undervoltage, braking limit); G4-position (rotor position: the FOC does not work without it); G4-temperature (temperature: overtemperature protection); G4-alignment (initial rotor angle with an incremental encoder: search of the index); G4-hardware (watchdog and hardware trip (comparator to trip zone) tested on the board); G4-approval (approval file of the responsible person).

## Gate 0 — the twin

| ID | Check | Value | Limit | Status | Evidence |
|---|---|---|---|---|---|
| P1 | twin against pmsm_v1 with RK45 | 8.9e-08 | 1e-06 NRMS | pass | `docs/audit/motor_twin/mt1_plant.json` b7252bd90358 |
| P2 | RK4 against DOP853 | 9.3e-08 | 1e-05 NRMS | pass | `docs/audit/motor_twin/mt1_plant.json` b7252bd90358 |
| P3 | energy balance | 1.4e-09 | 0.001 of the input energy | pass | `docs/audit/motor_twin/mt1_plant.json` b7252bd90358 |
| P4 | thermal network against the analytic solution, uncalibrated | 2.1e-11 | 0.001 relative | pass | `docs/audit/motor_twin/mt2_effects.json` 267a96813726 |
| P5 | abc model against dq; open-phase current | 7.5e-07; 1.4e-13 | 1e-06; 1e-09 NRMS; A | pass | `docs/audit/motor_twin/mt2_effects.json` 267a96813726 |
| P6 | same seed, same result | identical hash | bit by bit | pass | `docs/audit/motor_twin/mt2_effects.json` 267a96813726 |

## Gate 1 — the controller in simulation

| ID | Check | Value | Limit | Status | Evidence |
|---|---|---|---|---|---|
| ART | artifact complete and equal to its hashes | foc-tuned-476c674cecc1 | every hash | pass | `manifest.json` |
| E1 | divergences or NaN | 0 of 2,000 | 0 | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/gate1.json` 02fe64f8083c |
| E2 | largest true current | 283.9 A | 276 A in 100 % | **FAIL** | `configs/motor_twin/artifacts/foc_tuned/evidence/gate1.json` 02fe64f8083c |
| E3 | speed error in steady state | 100.00 % inside max(2 %, 2 rad/s) | ≥ 99 % | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/gate1.json` 02fe64f8083c |
| E4 | i_q ripple | 99.95 % under 5 % of I_max | ≥ 99 % | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/gate1.json` 02fe64f8083c |
| E5 | winding temperature, uncalibrated | 78 °C | 155 °C in 100 % | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/gate1.json` 02fe64f8083c |
| B1 | link lost: time until the output is cut, inertia × 1 and × 10 | worst 0.715 s in 4,000 runs | 0.715 s in 100 % of 4,000 | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/braking.json` 4c6cdef75d2f |

## Gate 2 — the code

| ID | Check | Value | Limit | Status | Evidence |
|---|---|---|---|---|---|
| M1 | malloc, free, printf or recursion | none | none | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/parity.json` 562e73d70823 |
| M2 | network inside the interrupt | 0 MAC | 100 MAC | pass | `params.json` 476c674cecc1 |
| M3 | worst time measured on the C2000 | no board measurement of this artifact | 50 µs | not executed | — |
| M3e | network time on the C2000, from 81.1 cycles per MAC; the FOC itself is not included | no network; FOC time unknown | 50 µs | estimated, does not count | `round document 2026-12-26, H8` |
| B-esp32s3 | Espressif ESP32-S3: measured on the board | level Emulated | Board-measured | not executed | — |
| B-rpi5 | Raspberry Pi 5: measured on the board | level Host-tested | Board-measured | not executed | — |

## Gate 3 — software and processor in the loop

| ID | Check | Value | Limit | Status | Evidence |
|---|---|---|---|---|---|
| C1 | C core against Python, same inputs, 1,000 conditions of `parity_b` | 578 of 1,000 inside 1e-05; worst 2.7e-03 | ≤ 1e-05 in 98 % and ≤ 2.3e-04 in 100 % | **FAIL** | `configs/motor_twin/artifacts/foc_tuned/evidence/parity.json` 562e73d70823 |
| C2 | closed loop, C against Python, encoder not quantized, 1,000 conditions of `parity_b` | i_q: 993 of 1,000 inside 0.1 %, worst 1.902 %; ω worst 0.0570 %; with the quantized encoder, no limit: 2.484 %; 0.0742 % | i_q ≤ 0.1 % in 98 % and ≤ 0.5 % in 100 %; ω ≤ 0.1 % in 100 % | **FAIL** | `configs/motor_twin/artifacts/foc_tuned/evidence/parity.json` 562e73d70823 |
| C3 | ESP32-S3 binary in QEMU against the PC, emulated firmware (QEMU) | no evidence of this artifact | 1e-5 per unit | not executed | `docs/audit/motor_twin/evidence/esp32s3_emulated.json` a34775656930 |
| SIL | multirate software-in-the-loop, T3: steady speed inside the E3 limit and no trip | 0.05 of the limit, 0 trips in 10 conditions | 1; 0 | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/sil.json` 003ae41565ca |

## Gate 4 — safety and bring-up

| ID | Check | Value | Limit | Status | Evidence |
|---|---|---|---|---|---|
| PROF | motor profile complete and the one of the artifact | spade_pmsm_stock | complete, same hash | pass | — |
| S1 | every trip provoked in the twin; no false trip | 15 of 15 injections; 0 false trips in 1,000 healthy conditions | 100 %; 0 in 1,000 | pass | `configs/motor_twin/artifacts/foc_tuned/evidence/trips.json` a0b91cfffdcf |
| G4-electrical | no assumed electrical parameter | none | none | pass | — |
| G4-motor | the profile is a real, measured motor | status SIMULATED | status BENCH | not executed | — |
| G4-safe-state | safe state after a trip, computed from the back-EMF and the bus | coast: back-EMF 144 V at top speed, bus 330 V | coast only under V_dc; short circuit under i_abs | pass | `params.json` 476c674cecc1 |
| G4-limits | trip limits inside the profile's own limits | 312 A, 264–396 V, 419 rad/s, 155 °C | 400 A, 419 rad/s, 155 °C | pass | `params.json` 476c674cecc1 |
| G4-build | build mode of the artifact | DRY_RUN | DRY_RUN | pass | — |
| G4-bus | supply of the bench: where the braking energy goes | braking resistor declared (Luciano, 2026-12-27); not known: bus capacitance, activation voltage, resistance, power, the file is a TEMPLATE | absorbs the braking energy, or a braking resistor that acts under 373 V; capacitance known | not executed | `configs/motor_twin/bench/sensors.yaml` 2cc0d9a57fa9 |
| G4-current | phase currents: current loop, overcurrent and open phase | declared (Luciano, 2026-12-26); not known: model, range, bandwidth, channel, the file is a TEMPLATE | declared and complete | not executed | `configs/motor_twin/bench/sensors.yaml` 2cc0d9a57fa9 |
| G4-voltage | bus voltage: modulation, over- and undervoltage, braking limit | declared (Luciano, 2026-12-26; the bus is mandatory, 2026-12-27); not known: model, range, bandwidth, channel, the file is a TEMPLATE | declared and complete | not executed | `configs/motor_twin/bench/sensors.yaml` 2cc0d9a57fa9 |
| G4-position | rotor position: the FOC does not work without it | declared: incremental encoder with index (Luciano, 2026-12-27); not known: counts per turn, model, range, bandwidth, channel, the file is a TEMPLATE | declared and complete | not executed | `configs/motor_twin/bench/sensors.yaml` 2cc0d9a57fa9 |
| G4-temperature | temperature: overtemperature protection | protection not available yet: declared (Luciano, 2026-12-27); not known: model, range, bandwidth, channel, the file is a TEMPLATE | declared and complete | not executed | `configs/motor_twin/bench/sensors.yaml` 2cc0d9a57fa9 |
| G4-alignment | initial rotor angle with an incremental encoder: search of the index | not implemented: the dry-run project does not read the index and has no alignment procedure; the twin starts with the angle known | implemented and tested on the board | not executed | `configs/motor_twin/bench/sensors.yaml` 2cc0d9a57fa9 |
| G4-hardware | watchdog and hardware trip (comparator to trip zone) tested on the board | configured in dryrun, not executed on the board | tested | not executed | `src/driveflow/twin/targets/c2000/main_dryrun.c` |
| G4-approval | approval file of the responsible person | there is no approval file | valid | not executed | — |

