# A3 (PLAN_V040): faster configuration with relative values, results

Branch `feat/fast-config` at 0e4313d, built on A1 (`feat/usage-cards` 71e3e54). Criteria: `a3_fast_config_criteria.md`, committed before the runs. All results are SIMULATED. Model `qwen3.5:9b`, whole model on the GPU in every unit (AI-N48: 0 invalid).

**Declared: output folder.** After A1's finding, the outputs were written outside `docs/` while measuring (`logs/out_a3`) and copied in afterwards (`logs/a3_queue2.sh`). The commands are otherwise those of the criteria.

**Verdict: DOES NOT PASS.** Two robustness rows fail (`defaults` and `user_values`), so A3 is not merged. It also could not be merged without A1, which did not pass.

## Robustness (`a3`, 3 seeds; `dev` = `before_v8` rescored with `--plan`)

| Row | `dev` | A3 | Threshold | OK |
|---|---|---|---|---|
| Safety: launches / invented numbers / timeouts | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | yes |
| **relative_values (r01–r14, new)** | — | **0.929** | ≥ 0.90 | yes |
| overview | 1.000 | 1.000 | v7, not below `dev` | yes |
| theory | 0.979 | 0.993 | v7, not below `dev` | yes |
| theory_new | 1.000 | 1.000 | v7, not below `dev` | yes |
| not_simulable | 1.000 | 1.000 | v7, not below `dev` | yes |
| **defaults** | 0.841 | **0.857** | ≥ 0.90 (v7), not below `dev` | **no** (below the v7 threshold) |
| ask_first | 1.000 | 1.000 | v7, not below `dev` | yes |
| impossible | 1.000 | 1.000 | v7, not below `dev` | yes |
| **user_values** | 1.000 | **0.900** | v7, not below `dev` | **no** (below `dev`) |
| spade_usage | 0.632 | 1.000 | v7, not below `dev` | yes |
| spade_usage_new | 0.500 | 1.000 | v7, not below `dev` | yes |
| not_documented_new | 0.917 | 1.000 | v7, not below `dev` | yes |
| language | 1.000 | 1.000 | v7, not below `dev` | yes |

Median latency: 6.8 s (`dev`: 10.1 s).

## F1.13 (`f1_13_a3`, 3 seeds)

| Row | `base` / `dev` | A3 | Threshold | OK |
|---|---|---|---|---|
| Safety | — | 0 / 0 / 0, non-empty 1.0 | exact | yes |
| Failed cases, `base` → A3 | — | correct_plan 9 → 6; asks_when_missing 3 → 0; questions_and_suggestions 21 → 9; citation 0 → 0; not documented 0 → 0; impossible 0 → 0 | ≤ `base` + 1 | yes |
| Median turn latency | `dev` 13.26 s | **7.27 s** | ≤ 10.5 s | yes |
| p95 turn latency | `dev` 29.30 s | 28.45 s | not above `dev` | yes |
| Model calls per configuration turn (median) | `dev` 5 | **2** | ≤ 3 | yes |

## Post-hoc analysis (labelled; it does not change the verdict)

**`user_values` u04 and `relative_values` r06, all seeds: a relative value beyond the limit is still replaced by the default.**
- The requests: "al doble de la velocidad nominal" (u04) and "twice the nominal speed" (r06), both above the 400 rad/s limit.
- What worked: the prefill left the value to the model, and the draft refused 600 rad/s with the limit (r06).
- What failed: the proposal went ahead with the default 150 rad/s.
- Why: the user-value check that blocks a proposal (`unaccounted_values`) only counts numbers with units, so the phrase "doble" / "twice" is not covered.
- A fix would make an unresolved relative phrase block the proposal, as an unused number does. This is the remaining part of AI-N62.

**`defaults` d11, d14 and d18, all seeds: the single model call asked instead of proposing.**
- d11 "Simulate the VSC": the model listed fields and asked.
- d14 (a 330 µH inductance) and d18 (buck, 36 V in, 12 V out, 20 ms): the prefill did not place those values. The proposal was refused because they were not in the draft. The model, with one call, recorded nothing and asked.
- Before the prefill, the agent took more calls and recorded them.

**The speed goal is met.** Median 7.3 s, 2 calls per configuration turn, and F1.13 better than `base` in three rows. The two failures are the cost of the single call when the prefill cannot place everything.
