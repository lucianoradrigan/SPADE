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
