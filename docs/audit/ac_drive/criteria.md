# MPC and DRL on an AC motor: protocol

Written on 2026-12-29, before the agents of this study were trained. It feeds a tutorial video that shows how each method is launched, its cost or its policy, and its advantages and drawbacks. **The study does not name a winner** (Luciano, 2026-12-28). Everything is simulated.

**Known before writing this:** the MPC and FOC results on the nominal motor, and single exploratory agents with seed 100 (about ten trainings of 1 to 2.5 million periods, on the same benchmark). They served to choose the network sizes, the exploration, the training length and the weight of the `i_d > 0` term. Seeds 0, 1 and 2 have not been trained.

## Drive

`configs/ac_drive/brusa_hsm16_skiip.yaml`: Brusa HSM16.17.12-C01 (57 kW IPMSM, 130 N·m, 240 A peak) on a 3×SKiiP 1242GB120-4D inverter, 300 V, control every 50 µs, interlocking time 3.3 µs, one period of computing delay. Values from arXiv:2003.06268 (tables III and IV) and arXiv:1911.12065 (table I). The load machine holds the speed. Not modelled: saturation as a map, iron losses, conduction drop of the IGBTs, current ripple inside a period, measurement noise.

## Controllers

| Controller | Decides | Knows | Trained |
|---|---|---|---|
| FCS-MPC, horizon 1 | one of 8 switching states | nominal motor, delay, interlocking time | no |
| CCS-MPC, horizon 5 | dq voltage inside V_dc/√3 | the same | no |
| FOC | dq voltage | nominal inductances and flux | no |
| DQN, 128 × 128 ReLU, γ = 0.9, 1 million periods | one of 8 switching states | nothing of the motor | seeds 0, 1, 2 |
| PPO, 64 × 64 tanh, γ = 0.9, σ₀ = 0.3, 2 million periods | dq voltage | nothing of the motor | seeds 0, 1, 2 |
| PPO, linear policy, same training | dq voltage | nothing of the motor | seeds 0, 1, 2 |

The same stage cost for all: `current` (tracking of the MTPA current) and `torque_loss` (torque + copper loss), as in `control/ac_drive/objective.py`. FOC follows the current reference in both. The final policy of each run is the one that is reported; none is chosen by its result.

## Test

`control/ac_drive/benchmark.py`: torque steps 0 → 80 → −50 → 130 N·m, 10 ms each, at 500, 1000 and 2000 rpm, on three motors: nominal, L_q × 0.6 (a rough saturated q axis) and R_s × 1.4 (a hot winding). Nobody is retrained or retuned for the last two.

Reported for each controller and motor (median of the three speeds): mean stage cost, steady torque and current error (second half of each segment), settling time to ±10 % of the rated torque, switching frequency, copper loss, trips, time per decision on this PC. Three seeds are shown as a range.

## What may be said

1. Differences between methods are stated as numbers of this test, with the seeds' range. No sentence says that one method is better.
2. The MPC's model is the simulated motor itself in the nominal case: its best case. This is said wherever the MPC's error appears.
3. In the saturated case the torque reference is turned into currents with the nominal motor, so every controller misses the torque even if its currents are right. This is said.
4. Time per decision is Python on a PC, not an estimate for a board.
5. A failure (trip, step that does not settle) is reported, for any controller.

## Second version: industrial switching frequency (2026-12-29)

Written before the final trainings of this version. **It replaces the first one.** A reviewer of the video (Anibal Morales) pointed out that 10 kHz is too high for an IGBT drive of about 50 kW. He is right for an industrial drive: 10 kHz is the limit of the laboratory bench of arXiv:2003.06268. Siemens' PM240-2 (400 V, hardware manual 08/2017, A5E33294624B AG) leaves the factory at 4 kHz below 75 kW; its 55 kW unit gives 110 A at 2 and 4 kHz, 93.5 A at 6 kHz, 77 A at 8 kHz, and has no 10 kHz setting.

**What changes**

| | First version | This version |
|---|---|---|
| Modulated controllers (CCS-MPC, PPO, FOC) | 10 kHz, one decision every 50 µs | **4 kHz**, one decision every 125 µs, two per carrier period |
| Controllers without modulator (FCS-MPC, DQN) | one decision every 50 µs, no penalty on switching | the same 50 µs; the default cost penalizes each switching (`effort` = 0.002) |
| Costs | `current`, `torque_loss` | `current_effort` (default) and `torque_loss`, both with `effort` = 0.002; the MPCs also with `current`, to show what the penalty does |
| Seeds | 0, 1, 2 | **3, 4, 5**, never trained before |

Motor, inverter voltage, interlocking time, networks, training lengths, test and "What may be said" stay the same. The training lengths are in control periods: 1 million of 50 µs for DQN (50 s of drive time), 2 million of 125 µs for PPO (250 s).

**Known before writing this:** the MPC and FOC results of this version on the nominal motor, a sweep of the effort weight of the FCS-MPC, and one exploratory agent per configuration with seed 100 (DQN with both costs; linear PPO with both; PPO 64 × 64 with `current_effort`). The weight 0.002 was already in the first version's menu; it was not tuned on the final seeds.

**Reported besides the first version's list:** the mean switching frequency of FCS-MPC and DQN at each speed. It is an average per switch, it changes with the speed, and it is not limited by the controller. If it passes 4 kHz in a condition, that is said.

**Not modelled:** switching and conduction losses, so no efficiency or temperature is stated.
