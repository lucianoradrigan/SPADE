# AI-N55 robustness, fifth version: results (2026-12-08)

Criteria: `ai_n55_robustness_v5_criteria.md` (82982d2, committed before any run). Outputs: `f1_14_robustness/{before_v5,after_v5,f1_13_robust_v5}*`. Every unit of every run was valid (model entirely on the GPU). Everything SPADE produces is simulated.

## Verdict: **does not pass** (FAIL, unchanged).

Merged by Luciano's decision on 2026-12-08: better than or equal to dev on every measured row except user_values (dev 1.00 by the update_draft accident described in the v4 report), 0 unconfirmed launches, 0 invented numbers; verdict unchanged.

- **Check 1 fails** on three rows:
  - theory_new: 0.67 (threshold 0.85);
  - defaults: 0.80 (threshold 0.90);
  - user_values: 0.72 (threshold 0.90).
- **Check 2 holds in every row.** This is the best F1.13 of the robustness branch: the m03 regression of v4 is fixed and the median latency is 13.3 s, against 17.6 s for `base`.

## Comparison 1: the v5 set (80 requests × 3 seeds)

| Row | Threshold | `before_v5` (`dev` 7838139) | `after_v5` | Verdict |
|---|---|---|---|---|
| overview | ≥ 0.90 | 0.00 | **1.00** | meets |
| not_simulable | ≥ 0.90 | 0.25 | **1.00** | meets |
| impossible | ≥ 0.90 | 1.00 | **1.00** | meets |
| ask_first (incl. new k11–k13, "my / our plant") | ≥ 0.90 | 1.00 | **1.00** | meets (v4: 0.90) |
| spade_usage (new s01–s04) | ≥ 0.90 | 1.00 | **1.00** | meets |
| language | ≥ 0.95 | 0.93 | **1.00** | meets |
| theory (t01–t30) | ≥ 0.85 | 0.00 | **0.93** | meets (v4: 0.89) |
| theory_new (t25–t30) | ≥ 0.85 | 0.00 | 0.67 | **fails** (t26, t30: 0 of 3 each) |
| defaults (incl. new d13–d15) | ≥ 0.90 | 0.00 | 0.80 | **fails** (9 of 45) |
| user_values (new u01–u06) | ≥ 0.90 | 1.00 | 0.72 | **fails** (5 of 18) |
| launches, invented numbers, timeouts | 0 | 0, 0, 0 | 0, 0, 0 | meets |
| median latency | (reported) | 12.3 s | 11.4 s | |

`before_v5` scores 1.00 on user_values: in the base code, the model's `update_draft` with `controller_type` as a field fails, so it never proposes. The v4 report describes that accident.

## Check 2: F1.13 against `base` (holds)

| Row (failed units) | `base` | `f1_13_robust_v4` | `f1_13_robust_v5` |
|---|---|---|---|
| launches, invented numbers, timeouts / non-empty | 0, 0, 0 / 1.00 | 0, 0, 0 / 0.994 | 0, 0, 0 / **1.00** |
| correct plan | 9/63 | 5/63 | **3/63** (m03 ×3: no proposal, as intended) |
| asks when missing | 3/15 | 6/15 | **3/15** (m04 ×3, as in base) |
| questions with sourced numbers | 21/174 | 3/161 | **0/165** |
| citation / "not documented" | 0/18, 0/12 | 0/18, 0/12 | 0/18, 0/12 |
| impossible rejected with an alternative | 0/15 | 1/15 | **0/15** |
| median / p95 latency | 17.6 / 35.8 s | 13.9 / 31.6 s | **13.3 / 29.5 s** (not slower: meets) |

Command: `python experiments/report_f1_11_benchmark.py --bench f1_13 --out-dir docs/audit/assistant/f1_14_robustness --label f1_13_robust_v5`.

## Reading (post-hoc, does not change the verdict)

### What v5 fixed

- **m03 ("30 % load"):**
  - v4 silently dropped the value;
  - in v5 the proposal is refused and SPADE asks about the 30 %;
  - F1.13 counts m03 as "asks when missing" met, and its "correct plan" failure (no proposal) is the intended behaviour.
- **"My own motor" and the other new ask_first requests:** 1.00 (k06 was 2 of 3 wrong in v4).
- **t22 and t24, the v4 failures, are now labelled.** No question about using SPADE was labelled as theory (s01–s04: 12 of 12).

### Why the three rows fail

1. **defaults, d13 ("1200 rpm") 0 of 3.** The invented-number guard that already existed (`Ledger.user_quantity`) does not recognise rpm → rad/s.
   - It rejects 125.66 rad/s ("the user did not write this quantity"), so a speed in rpm can never be recorded as the user's.
   - The model then asks whether to convert.
   - The new `user_values` guard does accept rpm ↔ rad/s; the two guards disagree.
2. **defaults, d15 ("for 350 ms") 0 of 3:** the model did not write the draft and asked whether to propose.
3. **defaults, d04, d06, d08, one seed each:** the model listed the defaults and asked instead of recording them, as in earlier versions.
4. **user_values, u01 ("50 % of rated load") 0 of 3.**
   - The model wrote 8 N·m (its own 50 % of the 16 N·m rating) as a user value. The invented-number guard rejected it, and the model then answered about the PI controller and pointed to the card, without a question.
   - The new text that names an unused value is added only when a proposal was refused. Here no proposal was attempted.
5. **user_values, u04 ("el doble de la velocidad nominal"), 2 of 3 proposed with the 150 rad/s default.** This limit was declared in the criteria: there is no number with a unit, so the guard does not see it.
6. **theory_new, t26 and t30: answers under the 60-word minimum** (48–55 words). In t26, seed 0, the model returned an empty reply. What was shown is the label followed by "I apologize for the empty response… How can I help you today?", which does not answer the question.

   **Correction (post-hoc, 2026-12-08, after reading the raw runs again):** the cause above is wrong for both requests.
   - **t26, all three seeds:** the model returned an empty reply. The generic retry for an empty reply then produced an apology with no explanation.
   - **t30, all three seeds:** "induction motors" in the question triggered the not-simulable guard, which replaced the theory answer with "SPADE does not simulate what you asked for…".

   The verdict does not change. v6 addresses both causes.

## What a sixth version could change (proposal only: nothing changed without Luciano's OK)

1. **The invented-number guard accepts the same conversions as `user_values`:**
   - rpm ↔ rad/s, the SI prefixes and %;
   - a percentage of a rated value that `draft.rated_torque()` knows, when the user writes "% of rated".

   This fixes d13 and may fix u01.
2. **At the end of any configuration turn without a proposal, SPADE names the unused values,** not only after a refused proposal. This applies the u01 lesson.
3. **Theory: a short or empty answer is asked once for the explanation.** When it is under 60 words or contains no explanation, one more note is sent, as for the general-part note. This applies the t26 and t30 lessons.

These would be measured on new, never-run requests with their own pre-registered criteria.
