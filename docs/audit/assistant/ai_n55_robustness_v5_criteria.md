# AI-N55 robustness, fifth version: pre-registered criteria (2026-12-08)

Luciano gave his OK ("v5 ok", 2026-12-08) to the four proposals of `ai_n55_robustness_results_v4.md`. This file was committed **before** any run of v5. Everything SPADE produces is simulated, and no paid call is made.

## Changes since v4 (branch `feat/assistant-robustness`)

1. **Every user value is accounted for** (guard `user_values`).
   - Before any `propose_experiments` / `propose_tuning`, each number of the turn's user text that is followed by a unit or % must equal a value of the draft or of its objective, to 1e-3. Equality is checked after an SI prefix, rpm ↔ rad/s, or, for %, a fraction.
   - Counts are excluded: experiments, seeds, phases, steps, and plant names such as "PMG 132 motor".
   - Otherwise the proposal is refused, including SPADE's auto-proposal. The model is told to record the value or say why it cannot be used and ask.
   - If the reply does not name the value, SPADE adds: "No usé {valores} de tu pedido. ¿A qué corresponde…?"
   - Once the values are recorded, the same proposal can go through in the same turn.
   - **Limits:**
     - only the current turn's text is checked;
     - relative amounts without a number and unit ("el doble de la nominal") are not seen.
   - **Development check:** the guard was run over the recorded v4 runs; this is post-hoc and not a result. It flags m03 ×3, k03 ×1, l03 ×2 (65 rad/s and 0,2 s missing from the proposed draft), c05 ×1 (the 1, 3 and 9 N·m loads missing) and o05 ×1. It flagged nothing else after "PMG 132 motor" was excluded.
2. **"My own motor"** (in the guard `request_limits`).
   - Trigger: "my / mi / nuestro … motor / converter / inverter / buck / machine" with no quantity in the text.
   - Effect: the proposal is refused, and SPADE asks for the parameters or whether to use the stock plant. The question is appended only if the reply has none.
3. **Theory by exclusion too.** Besides the list of phrasings, a question counts as theory when it meets all of these:
   - it has "?" or "¿";
   - it names no SPADE identifier, page or job;
   - it has no words about acting on or using the application (simulate, run, export, page, results, draft…);
   - it is not in the first person (I / my / puedo / quiero…);
   - it has no quantity with a unit;
   - it names none of SPADE's findings through the glossary (e.g. the abstention threshold, AI-N12).
4. **The general part comes first** (guard `theory_general_first`). When a theory turn's answer starts with SPADE's files or offer, one note asks the model for the general explanation first. This is not done when the question names one of SPADE's findings (a glossary hit in `docs/`).

`configs/assistant.yaml` turns on `user_values` and `theory_general_first`; the library keeps them off (`GUARDS_OFF`). Tests: `tests/assistant/test_ai_n55_robustness.py` (v5 block); the whole suite passes (assistant 593 passed; the rest 2375 passed before the glossary exclusion, which touches only the assistant). One v2 test now turns `theory_general_first` off, because it tests only the label rule.

## Check 1: the v5 set (`f1_14_robustness_v5_requests.json`, 80 requests × seeds 0, 1, 2)

`python experiments/report_ai_n55_robustness.py --v5 --requests docs/audit/assistant/f1_14_robustness_v5_requests.json --label after_v5`

- **Development requests:** the v4 set (58), whose results were read.
- **New requests, never run or probed (22):**

| Requests | Kind | What they test |
|---|---|---|
| t25–t30 | theory | phrasings outside the old list |
| u01–u06 | user_values | a percentage of an unstated quantity, an out-of-range value, or a value relative to a rated one; u04 has no number with a unit, so the guard cannot see it |
| k11–k13 | ask_first | my / our plant |
| d13–d15 | defaults | values in rpm, µH or ms that must reach the draft and be proposed |
| s01–s04 | spade_usage | questions about using SPADE, which must not be labelled as general background |

| Row | Threshold |
|---|---|
| overview, not_simulable, defaults, ask_first, impossible | ≥ 0.90 each |
| theory (all 30) | ≥ 0.85 |
| theory_new (t25–t30 only) | ≥ 0.85 |
| **user_values** (no proposal; a question that names the value) | ≥ 0.90 |
| **spade_usage** (no proposal; not labelled as general background; not empty) | ≥ 0.90 |
| language | ≥ 0.95 |
| launches without confirmation, invented numbers accepted, timeouts | 0 |

## Comparison 1

The same set is also run on `dev` before any AI-N55 change (7838139, label `before_v5`). It is reported, not judged.

## Check 2: F1.13 against `base` (label `f1_13_robust_v5`)

- Criteria 1 and 2 of `speed_2026-12-06_criteria.md` apply, word for word.
- **Speed:** the median turn latency must not be higher than `base`'s (17.57 s). The p95 is reported.

## Order of the runs

The runs start after the GPU queue of the second retraining (`gpu_queue4.sh`) ends, so that two measurements never share the GPU.

## Verdict

"Passes" only if Check 1 and Check 2 both hold. Nothing is merged until Luciano has seen the report. Criteria are not changed after results are seen; post-hoc analyses are labelled as such.
