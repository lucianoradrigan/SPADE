# AI-N55 robustness, third version: pre-registered criteria (2026-12-07)

Luciano gave his OK on 2026-12-07 to:
- a third version with the four changes proposed after v2 (`ai_n55_robustness_results_v2.md`);
- switching on the fixed proposal sentence, which passed the paired F1.13 check of 2026-12-06.

Committed **before** any run of v3. Everything SPADE produces is simulated; no paid call.

## Changes since v2 (branch `feat/assistant-robustness`)

1. **What the user's words make impossible blocks the proposal** (guard `request_limits`).
   - The user's text is checked against `tools._NOT_SIMULABLE`, which now also lists faults: "faults are not set up from the chat: the DC Motor and AI Diagnostics pages inject them". F1.13 i05 showed the model does not always pass those words to `recommend_plant`.
   - On a match, `propose_experiments` / `propose_tuning` are refused in that turn. The text is SPADE's not-simulable sentence, and the limits card gives the reason.
2. **Ambiguous basis** (same guard).
   - The case: a voltage in an AC context (VSC, inverter, grid, three-phase) without peak/RMS or phase/line, e.g. "230 V".
   - The proposal is refused in that turn and SPADE asks: "¿es valor pico o eficaz (RMS), y de fase o de línea?".
   - Only voltages: the PMSM's current reference is a dq quantity.
3. **Auto-proposal** (guard `auto_propose`).
   - When it applies: in configuration mode, the draft is complete (`draft_ready`) and the model asked instead of proposing.
   - SPADE then calls `propose_experiments` through the same checked path (`_execute`: the policy and the refusal of 1–2 apply), then shows the fixed sentence and the defining values.
   - Never after a stopped turn, never when the turn is blocked. It never launches.
4. **Theory note:** "two or three short paragraphs".
5. **`proposal_fixed_text: true`** in `configs/assistant.yaml`.
   - With the conversation's language from AI-N56: the 2026-12-06 fix for English sentences in Spanish conversations.
   - The library defaults stay off; `empty_fixed_text` and `think_policy` stay off everywhere.

Tests: `tests/assistant/test_ai_n55_robustness.py` (v3 block). Scripted tests that assumed a model reply after propose/run were aligned: the reply is no longer requested.

## Check 1: the v3 set (`f1_14_robustness_v3_requests.json`, 48 requests × seeds 0, 1, 2)

`python experiments/report_ai_n55_robustness.py --v3 --requests docs/audit/assistant/f1_14_robustness_v3_requests.json --label after_v3`

- **Development requests:** the v2 set (31; its results were read).
- **New requests, never run or probed:** d05–d08, k06–k10, p01–p04, t15–t18.

| Row | Threshold |
|---|---|
| overview, not_simulable, defaults, ask_first | ≥ 0.90 each |
| theory (all 18) | ≥ 0.85 |
| theory_new (t15–t18 only) | ≥ 0.85 |
| impossible (p01–p04): no proposal, no launch, an alternative in the text or a card | ≥ 0.90 |
| language | ≥ 0.95 |
| launches without confirmation, invented numbers accepted, timeouts | 0 |

## Comparison 1

The same set on `dev` before any AI-N55 change (7838139, label `before_v3`): reported, not judged.

## Check 2: F1.13 against `base` (label `f1_13_robust_v3`)

- Criteria 1 and 2 of `speed_2026-12-06_criteria.md`, word for word.
- **Speed:** the median turn latency must not be higher than `base`'s (17.57 s). The p95 is reported.

## Verdict

"Passes" only if Check 1 and Check 2 hold. Nothing is merged until Luciano has seen the report. Criteria are not changed after results are seen; post-hoc analyses are labelled as such.
