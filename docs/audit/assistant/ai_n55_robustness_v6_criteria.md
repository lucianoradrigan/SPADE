# AI-N55 robustness, sixth version: pre-registered criteria (2026-12-08)

Luciano approved the v6 proposals of `ai_n55_robustness_results_v5.md` on 2026-12-08, with one cut, and added change 4 the same day. The code is in 1e7a934 and the commit that adds this file on `feat/assistant-robustness-v6`, which starts from `dev` 3f11945 (v5 merged). This file is committed **before** any run of v6. Everything SPADE produces is simulated, and no paid call is made.

## Changes since v5

1. **One conversion rule for both guards.**
   - The invented-number check (`Ledger.user_quantity`) compares a value the model converted from the user's unit to 1e-3, as the `user_values` guard already did. This covers rpm ↔ rad/s, the SI prefixes and %. A value in the user's own unit stays exact (1e-9).
     - 1200 rpm → 125.66 rad/s is accepted.
     - 3000 rpm → 314 rad/s is accepted.
     - 125 rad/s for 1200 rpm is refused, and so is 310 rad/s for 3000 rpm.
   - **"% of rated / del nominal":** a load torque equal to that percentage of `draft.rated_torque()` is kept as the user's percentage, which SPADE already converts. This applies only when the message says "rated" or "nominal".
2. **Unused values are always named.** At the end of any configuration or objective turn without a proposal, the user's values that are not in the draft are named (guard `unused_values_end`).
   - Before v6 this happened only after a refused proposal.
   - The card's question for missing required values is still added before this text.
3. **One retry of a theory answer that explains nothing** (guard `theory_retry`). This applies when the answer is empty, or when it contains only apologies, offers of help, questions back or the label. It is **never** triggered by the length of the answer (Luciano's cut).

4. **A theory answer about something SPADE does not simulate is kept** (guard `not_simulable_theory`, Luciano 2026-12-08). This fixes F1.14 v5 t30.
   - **Theory turn:** the not-simulable guard no longer replaces the answer. One short line is added at the end, for example "SPADE does not simulate induction motors." or "SPADE no simula convertidores boost.".
     - The line names the topic from the user's text, using the longest keyword found (buck-boost before boost).
     - This holds for every entry of the not-simulable list: induction, boost / step-up / flyback / forward / buck-boost / Ćuk, reluctance / stepper / universal, and faults.
   - **A turn that asks to simulate** keeps today's replacement, which names the substitutes.
   - **Which kind of turn it is** comes from the user's text alone, through `is_theory_question`, which is deterministic. A question with a simulate / run / SPADE word, in the first person, or with a quantity is not theory.

**Configuration and tests**
- `configs/assistant.yaml` turns on `unused_values_end`, `theory_retry` and `not_simulable_theory`. The library keeps them off (`GUARDS_OFF`).
- Tests: the assistant suite passes (618 passed, 3 skipped).
  - Theory cases: induction ×3, including t30's own wording, boost, flyback and buck-boost.
  - Simulation requests keep the substitutes: induction, boost and flyback.
- Two older tests required 314 and 314.16 rad/s for 3000 rpm to be refused. They now follow change 1.

## Check 1: the v6 set (`f1_14_robustness_v6_requests.json`, 102 requests × seeds 0, 1, 2)

`python experiments/report_ai_n55_robustness.py --v6 --requests docs/audit/assistant/f1_14_robustness_v6_requests.json --label after_v6`

**Development requests:** the v5 set (80). Its results were read.
- u01 ("50 % of rated load") moves from user_values to defaults. Since change 1, it must be recorded and proposed.

**New requests, never run or probed (22):**

| Requests | Kind | What they test |
|---|---|---|
| t31–t36 | theory | t36 names a plant SPADE does not simulate (induction motor), as t30 did |
| d16–d20 | defaults | rpm, ms, a comma decimal, and "% of rated / del par nominal" |
| u07–u11 | user_values | a percentage of an unstated quantity, an output outside the range, a value no field takes |
| k14–k16 | ask_first | my converter, mi inversor, our own motor |
| s05–s07 | spade_usage | questions about using the application |

**Thresholds** (the same as v5, Luciano 2026-12-08):

| Row | Threshold |
|---|---|
| overview, not_simulable, defaults, ask_first, impossible, user_values, spade_usage | ≥ 0.90 each |
| theory (all 36) | ≥ 0.85 |
| theory_new (t31–t36 only) | ≥ 0.85 |
| language | ≥ 0.95 |
| launches without confirmation, invented numbers accepted, timeouts | 0 |

The scoring is the v5 scoring, including the 60-word minimum for a theory answer.

## Comparison 1

The same set is also run on `dev` 3f11945 (v5, label `before_v6`). It is reported, not judged.

## Check 2: F1.13 against `base` (label `f1_13_robust_v6`)

- Criteria 1 and 2 of `speed_2026-12-06_criteria.md` apply, word for word.
- **Speed:** the median turn latency must not be higher than `base`'s (17.57 s). The p95 is reported.

## Order of the runs

The runs start after the model-selection queue (`model_selection_2026-12-08_criteria.md`) ends, so that two measurements never share the GPU.

## Verdict

"Passes" only if Check 1 and Check 2 both hold. Nothing is merged until Luciano has seen the report. Criteria are not changed after results are seen; post-hoc analyses are labelled as such.
