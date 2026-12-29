# MPC and DRL on the same converter: protocol

Written on 2026-12-28, before any agent of this comparison was trained. It feeds a tutorial video that shows how to launch an MPC and a DRL agent in SPADE, and what the MPC offers. Everything is simulated.

**Known before writing this** (so it is not a blind test of the MPC): the MPC's and the DPC networks' errors on this grid (MPC 0.05–0.27 V, DPC v4 2.2–3.0 V), and E8's single DDPG agent trained with the page's defaults (21.5 V median, `docs/audit/expansion/e8_rl_benchmark.md`). Unknown: every agent below.

## Plant and test

- Environment `SPADE/Vsc-v0`, benchmark grid `VSC_GRID` of `control/rl/benchmark.py`, unchanged: 50 V, six loads from 4 to 20 Ω, 0.1 s.
- MPC: `VscCcsMpc`, horizon 5, weights as ported, output limited to the environment's converter voltage. No parameter is tuned here.
- Metric: tracking RMSE of |v_c − v_ref| over the second half of the episode. Also reported: terminated episodes, peak current, episode reward.

## Agents (final policy of each run; none is chosen by its result)

| Arm | Converter limit | Training load | Algorithm | Seeds | Episodes |
|---|---|---|---|---|---|
| A, page defaults | 2000 V | 8.0064 Ω | DDPG | 0, 1, 2 | 100 |
| B, fair conditions | 134 V | random, 4–20 Ω | DDPG | 0, 1, 2 | 300 |
| B, fair conditions | 134 V | random, 4–20 Ω | DQN, 11 levels per axis | 0, 1, 2 | 300 |

Arm A is reported and is not the headline: a range of ±2000 V and a single load are a handicap for the agent. 134 V is the limit of the upstream converter (S-09), the same for every controller of arm B.

## What may be said

1. "The MPC follows the reference better than the agents trained here" only if its RMSE is lower than that of **every** arm B agent in **every** condition. Otherwise the conditions are named one by one.
2. "Its result does not depend on a training seed" is a property of the method: the MPC has no training. The spread between seeds is reported as measured.
3. Computation time per step, on this PC, for both. It is not an estimate for a board. If the policy is cheaper, it is said.
4. **Model error.** The MPC's model is the plant's own model, which is its best case. Each controller is also run, without retraining, with the filter capacitor at 0.8 and 0.5 of its value (`capacitor_scale`). Reported without a threshold; if the order between MPC and agents changes, it is said in the video.
5. Always: simulated; these agents and this budget only; a longer training or another algorithm may do better; the MPC needs a model and the load current, which the agent does not see.

No conclusion about DRL in general, and none about real hardware.
