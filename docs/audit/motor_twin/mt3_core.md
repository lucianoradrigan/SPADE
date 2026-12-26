# MT3 — C core against the Python FOC

**SIMULATED.** Command: `python -m experiments.motor_twin.mt3_core` · code at `29027c5+uncommitted` · data: [`mt3_core.json`](mt3_core.json)

| ID | Measured | Limit | Result |
|---|---|---|---|
| C1, FOC | 4.2e-06 per unit of V_dc/√3, worst of 281,760 control steps (20 `validation` conditions) | 1e-5 | **pass** |
| C1, FOC + residual | 9.9e-07, random 64-MAC network (it only exercises the code) | 1e-5 | **pass** |
| C2 | i_q RMSE 0.2973 % of I_max; ω RMSE 0.00308 % of nominal; worst of 20 conditions | 0.5 %; 0.1 % | **pass** |
| M1 | forbidden symbols: none; recursion: none | none | **pass** |
| M2 | 64 MAC for the 6 → 8 → 2 network; `spade_params_t` cannot hold more than 100 weights | 100 | **pass** |

Built with `gcc -std=c99 -Wall -Wextra -Wconversion -Werror`: no warning. The C core ran as a DRY_RUN build; the twin applied its duties while the core reported no trip.

| Object (x86-64, `-O2`) | .text | .data | .bss | largest stack frame | undefined symbols |
|---|---|---|---|---|---|
| `spade_ctrl.c` | 3179 B | 0 B | 0 B | 320 B | __stack_chk_fail, memcpy, sincosf, spade_dense, spade_relu, spade_safety_enable, spade_safety_init, spade_safety_step |
| `spade_safety.c` | 2082 B | 0 B | 0 B | 8 B | — |
| `spade_nn.c` | 4738 B | 0 B | 0 B | 112 B | expf, powf, sqrt |

Sizes are those of the PC build; the C2000 and ESP32-S3 ones are in MT8. No control object has mutable globals (`.data` and `.bss` are 0).
