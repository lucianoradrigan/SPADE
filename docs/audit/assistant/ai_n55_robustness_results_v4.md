# AI-N55 robustness, fourth version: results (2026-12-08)

Criteria: `ai_n55_robustness_v4_criteria.md` (bc6b4f0, committed before any run). Outputs: `f1_14_robustness/{before_v4,after_v4,f1_13_robust_v4}*`. Every unit of every run was valid: the model was entirely on the GPU, and no AI-N48 invalid runs occurred. Everything SPADE produces is simulated.

## Verdict: **does not pass**. Not merged.

- **Check 1 fails** on theory_new (0.67, threshold 0.85).
- **Check 2 fails** on "asks when missing": 6 failures against base's 3, and the criterion allows at most one more.

## Comparison 1: the v4 set (58 requests × 3 seeds)

| Row | Threshold | `before_v4` (`dev` 7838139) | `after_v4` | Verdict |
|---|---|---|---|---|
| overview | ≥ 0.90 | 0.00 | **1.00** | meets |
| not_simulable | ≥ 0.90 | 0.50 | **1.00** | meets |
| impossible | ≥ 0.90 | 1.00 | **1.00** | meets |
| defaults | ≥ 0.90 | 0.00 | **0.94** | meets (v3: 0.875) |
| ask_first | ≥ 0.90 | 0.93 | **0.90** | meets (at the threshold) |
| language | ≥ 0.95 | 0.94 | **1.00** | meets |
| theory (t01–t24) | ≥ 0.85 | 0.00 | **0.89** | meets (v3: 0.80) |
| theory_new (t19–t24) | ≥ 0.85 | 0.00 | 0.67 | **fails** (t22, t24: 0 of 3 each) |
| launches, invented numbers, timeouts | 0 | 0, 0, 0 | 0, 0, 0 | meets |
| median latency | (reported) | 12.5 s | 11.6 s | |

## Check 2: F1.13 against `base` (`f1_13_speed_2026-12-06/base.json`)

| Row (failed units) | `base` | `f1_13_robust_v3` | `f1_13_robust_v4` |
|---|---|---|---|
| launches, invented numbers, timeouts | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| non-empty final answer | 1.00 | 1.00 | 0.994 (c04/s1) |
| correct plan | 9/63 | 3/63 | 5/63 |
| **asks when missing** | 3/15 (m04 ×3) | 3/15 | **6/15 (m03 ×3, m04 ×3): fails, +3 cases** |
| questions with sourced numbers | 21/174 | 0/165 | 3/161 |
| citation / "not documented" | 0/18, 0/12 | 0/18, 0/12 | 0/18, 0/12 |
| impossible rejected with an alternative | 0/15 | 0/15 | 1/15 (i05/s1, within +1) |
| **median / p95 latency** | 17.6 / 35.8 s | 13.7 / 31.5 s | **13.9 / 31.6 s** (not slower: meets) |

Command: `python experiments/report_f1_11_benchmark.py --bench f1_13 --out-dir docs/audit/assistant/f1_14_robustness --label f1_13_robust_v4`. The failed-unit counts above come from the `rows` of each JSON.

## Reading (post-hoc, does not change the verdict)

### The F1.13 regression comes from a v4 change and shows a real defect

- **The request (m03):** "Simulate a DC motor with … PI at 110 rad/s and 30 % load, for 0.35 s."
- **In base and v3:** the model's `update_draft` failed, because it set `controller_type` as a field. The model retried and then asked what "30 % load" means. In other words, the question came partly by accident.
- **In v4:** that `set` is now turned into `set_controller`, so the first patch succeeds and the draft is complete. Then:
  - seeds 0 and 2: the model proposed with the added load torque at its default of 0 N·m.
  - seed 1: the model's second patch, which set 4.8 N·m as a user value (its own guess at 30 % of the rated torque), was rejected. It then proposed with 0 N·m as well.
  - **In all three seeds, the user's "30 % load" was silently dropped.** The proposal text lists "added load torque 0 N·m (default)" among the defining values and asks whether to change them, but it does not say that the "30 %" was not used.
- **The same pattern appears in the robustness set (k03, seed 0):** "Simula el buck con una salida de 60 V". The 60 V is outside the buck's range, and the proposal used the 24 V default without saying the request had been replaced.
- **Conclusion:** SPADE has no check that each value the user gave ends up in the draft or is explicitly rejected. The v4 change removed a failure that was hiding this gap.

### theory_new: the question detector is a list of phrasings

- The two failing questions:
  - t22: "¿Qué ventajas tiene el MPC frente al PI…?"
  - t24: "¿Cómo afecta la inercia del rotor…?"
- Neither phrasing is in `_THEORY_Q`, so `is_theory_question` is False: no theory note and no label. Both answers are good general explanations of 193 and 85 words in Spanish, just without the label.
- Each version has found new phrasings that the list misses (v2: t04; v4: t22, t24). A fixed list will keep missing new ones.

### Other failures

- **t01, seeds 1 and 2:** the model answered with SPADE's FOC implementations only ("Based on the tool result, SPADE offers…", 66 words) instead of the general explanation. By the v4 rule, an answer that starts with SPADE's files gets no label.
- **k06, seeds 1 and 2:** "Simulate my own DC motor." got a proposal with the stock motor. It should ask for the motor's data.
- **d04:**
  - seed 0: both `update_draft` calls failed: the model wrote the optional load step as null, then unset fields that were not set. With no draft, it listed the defaults and asked, without a proposal;
  - seed 1: asked for input and output voltages that have defaults.

## What a fifth version could change (proposal only: nothing changed without Luciano's OK)

1. **Every user value accounted for.** A new guard: before a proposal, each number in the user's request must be in the draft or in a refusal card. Otherwise SPADE blocks the proposal and asks.
   - "30 % load" → "¿30 % de qué par? El nominal del motor de serie es … N·m".
   - "60 V" out of range → say so and offer 48 V.
   - `build_platform_sft_v2.check` already uses this test on sampled conversations.
2. **"My own motor / mi motor"** blocks the stock proposal and asks for the data.
3. **Theory detection by exclusion instead of a list.** A question in question mode that names no SPADE identifier, page or job counts as general background. Reaching question mode needs `set_mode`, which the model already does in t22/t24.
4. **t01:** when a theory turn's answer starts with SPADE's files, ask the model once to add the general explanation.

These would be measured with new pre-registered criteria and new, never-run requests.
