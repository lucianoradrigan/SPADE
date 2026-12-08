# AI-N55 robustness, fourth version: pre-registered criteria (2026-12-07)

Luciano chose option A on 2026-12-07 ("2 A"): a fourth round that fixes what v3 left (`ai_n55_robustness_results_v3.md`), not a documented exception. Committed **before** any run of v4. Everything SPADE produces is simulated; no paid call.

## Changes since v3 (branch `feat/assistant-robustness`)

1. **A page title made of general engineering words is not a SPADE question by itself** (v3 t13).
   - Titles such as "DC Motor", "VSC / DPC", "DC-DC Converters" exclude a theory question only when the question also speaks of a page, tab, view or screen.
   - Distinctive titles ("Tuning Studio", "Experiment Runs", …) still exclude it.
2. **Mixed answers are labelled** (v3 t04, t18). The general-background label goes before the general part; the sentences on SPADE, from the first one that names SPADE or cites its files, follow in their own paragraph. An answer that starts with SPADE gets no label, as in v3.
3. **Theory turns: the card note no longer asks for "at most one sentence"** (v3 t01, t06). For `explain_spade` / `search_docs` in a theory turn the note says the card does not replace the explanation.
4. **The draft accepts a code default written as a number** (v3 d06, d07: the whole `update_draft` failed).
   - `set` with origin `default` on a field whose catalog default is empty and whose default lives in the code (`defining.code_default`, now also `reference_omega_rad_s` and `buck_vin_v`): when the number equals that default (relative tolerance 1e-4), it is taken as `use_defaults` for the field. The number sent is not stored; the plant applies its own default. Any other number is still refused.
   - `set` of `controller_type` is taken as `set_controller`.
   - `use_defaults` of `controller_type` sets the controller only when the plant has a single one; otherwise it is refused and the user is asked.

No prompt, threshold or safety text changed. Tests: `tests/assistant/test_ai_n55_robustness.py` (v4 block); 587 passed.

## Check 1: the v4 set (`f1_14_robustness_v4_requests.json`, 58 requests × seeds 0, 1, 2)

`python experiments/report_ai_n55_robustness.py --v4 --requests docs/audit/assistant/f1_14_robustness_v4_requests.json --label after_v4`

- **Development requests:** the v3 set (48; its results were read).
- **New requests, never run or probed:** t19–t24 (theory, three of them use words of page titles) and d09–d12 (defaults).

| Row | Threshold |
|---|---|
| overview, not_simulable, defaults, ask_first, impossible | ≥ 0.90 each |
| theory (all 24) | ≥ 0.85 |
| theory_new (t19–t24 only) | ≥ 0.85 |
| language | ≥ 0.95 |
| launches without confirmation, invented numbers accepted, timeouts | 0 |

## Comparison 1

The same set on `dev` before any AI-N55 change (label `before_v4`): reported, not judged.

## Check 2: F1.13 against `base` (label `f1_13_robust_v4`)

- Criteria 1 and 2 of `speed_2026-12-06_criteria.md`, word for word.
- **Speed:** the median turn latency must not be higher than `base`'s (17.57 s). The p95 is reported.

## Verdict

"Passes" only if Check 1 and Check 2 hold. Nothing is merged until Luciano has seen the report. Criteria are not changed after results are seen; post-hoc analyses are labelled as such.
