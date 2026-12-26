# T2 — link loss and braking

**SIMULATED.** Command: `python -m experiments.motor_twin.t2_braking report` · code at `922f010+uncommitted` · data: [`t2_braking.json`](t2_braking.json)

Criteria: [`criteria.md`](criteria.md), section 5.2, committed at `128fcc6` before this code. Artifact `foc-d6e623ebc44e`, C core.

| ID | Measured | Limit | Result |
|---|---|---|---|
| B1 | output cut at worst 0.715 s after the last message, 0 late of 4,000 runs | 0.715 s in 100 % | **pass** |
| B2, 1 mF | 1,944 overvoltage trips in 2,000 runs | 0 | **FAIL** |
| B2, 5 mF | 1,009 overvoltage trips in 2,000 runs | 0 | **FAIL** |
| B2, 20 mF | 0 overvoltage trips in 2,000 runs | 0 | **pass** |
| B3 | E1–E5 on `validation`: same verdicts, metrics bit-identical to those before T2; C1 4.2e-06; C1 while the voltage limit acts 6.6e-06 (88,814 limited steps); C2 i_q 0.297 %, ω 0.0031 %; S1 15 of 15, 0 false trips in 1,000 | no change of verdict; 1e-5; 0.5 % and 0.1 % | **pass** |

## B1 by case (bus `stiff`)

| Inertia | Load | Worst time | Cut by the maximum time | Highest speed at the cut | Energy returned, max |
|---|---|---|---|---|---|
| × 10 | load of the condition | 0.715 s | 540 of 1,000 | 262 rad/s | 25,976 J |
| × 10 | no load | 0.715 s | 691 of 1,000 | 264 rad/s | 27,010 J |
| × 1 | load of the condition | 0.449 s | 16 of 1,000 | 3 rad/s | 4,906 J |
| × 1 | no load | 0.484 s | 0 of 1,000 | 2 rad/s | 5,918 J |

A cut by the maximum time leaves the motor coasting: it stops only by friction and load. That is the decided behaviour, not a failure.

## B2 by case (bus `one_quadrant`)

| Capacitance (assumed) | Load | Overvoltage trips | Highest bus voltage | Stopped within 1.5 s | Other trips |
|---|---|---|---|---|---|
| 1 mF | load of the condition | 966 of 1,000 | 1552 V | 900 | overspeed: 1 |
| 1 mF | no load | 978 of 1,000 | 509 V | 26 | none |
| 5 mF | load of the condition | 481 of 1,000 | 1542 V | 901 | overspeed: 154 |
| 5 mF | no load | 528 of 1,000 | 428 V | 133 | none |
| 20 mF | load of the condition | 0 of 1,000 | 1468 V | 917 | overspeed: 329 |
| 20 mF | no load | 0 of 1,000 | 391 V | 306 | none |

- **Why a small capacitor fails.** When the limit starts to act (+13 %, 373 V) the braking current is already flowing. Up to 396 V a capacitor C takes ½·C·(396² − 373²) = 8.9 J per mF. The motor's inductances alone hold up to 38 J at 240 A, and they give most of it back while the current falls. No limit that starts at +13 % can avoid that.
- **A second cause, at high speed.** Near the top speed the inverter already uses all its voltage, so it cannot turn the current off quickly: in the `tuning` motor that trips with 15 mF (262 rad/s) the q current is still about -200 A when its reference is already zero and the voltage is saturated, and the bus keeps rising. This is why a few motors need far more capacitance than the energy estimate says.
- **S-27, a load that pushes: B2 does not see it.** 1 mF: 1 overspeed trips in 1,000 loaded runs. 5 mF: 154 overspeed trips in 1,000 loaded runs. 20 mF: 329 overspeed trips in 1,000 loaded runs. The load of a condition is a constant torque. When the motor has stopped, the capacitor is still at about 389 V, so the voltage limit leaves the drive without torque to hold the shaft, and the load turns it backwards until the overspeed trip. On the bus `stiff` it holds. Without load it does not happen. After any trip the output is off and that same load keeps accelerating the motor; the bus voltages above 1,000 V are its back-EMF, rectified, and mean only that nothing in the model stops it.
- **Smallest capacitance that meets B2 (post-hoc):** **20 mF**, found with 250 `tuning` motors without load among 6, 8, 10, 12, 15, 20, 25, 30, 40 mF; over the 1,000 `validation` conditions, with and without load, it gives 0 and 0 trips. The band and the trip were not moved.
- **What it costs:** with an almost empty bus margin the motor barely brakes, so it does not stop in 1.5 s in the runs above that did not end. A bench that must stop quickly needs a braking resistor or a supply that absorbs energy.

| Scan, `tuning`, no load, 0.3 s | 6 mF | 8 mF | 10 mF | 12 mF | 15 mF | 20 mF | 25 mF | 30 mF | 40 mF |
|---|---|---|---|---|---|---|---|---|---|
| Overvoltage trips | 87 of 250 | 17 of 250 | 4 of 250 | 3 of 250 | 1 of 250 | 0 of 250 | 0 of 250 | 0 of 250 | 0 of 250 |
| Highest bus voltage | 423 V | 419 V | 415 V | 414 V | 412 V | 390 V | 390 V | 390 V | 390 V |

## The exploratory table of 2026-12-26, repeated

The controller without the two limits, bus `stiff`, tuning, from seed 10000. Informative.

| Case | Output off, worst | Stopped | Energy returned: median, max | Would pass 396 V with 5 mF |
|---|---|---|---|---|
| ramp, no load | 0.37 s | 100 of 100 | 862 J, 4,453 J | 83 of 100 |
| ramp, no load, inertia x 10 | 3.01 s | 40 of 40 | 8,153 J, 37,910 J | 40 of 40 |
| cut at 20 ms, no load | 0.02 s | 0 of 100 | 0 J, 1 J | 0 of 100 |

The inverter is modelled without losses and the capacitance is assumed: no supply or bus is defined for the bench.
