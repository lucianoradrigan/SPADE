# R4: answers that explain first. Pre-registered criteria (2026-12-10)

Luciano's D6 of 2026-12-10, round `INSTRUCCIONES_CLAUDE_CODE_2026-12-10.md` (R4).

**Branch:** `feat/R4-explain-first`, from `dev` cd1ec3b. This file is committed **before** any run of R4. Everything SPADE produces is simulated, and no paid call is made.

## The change: approved prompt and format change (D6)

1. **Prompt** (`prompts/system_v1.md`).
   - Questions about SPADE and general theory are answered with three to six clear sentences in the user's language, then one last line with at most three sources. No links or paths go inside the explanation.
   - The rule "add at most one short sentence, do not restate documentation" now applies to configuring and tuning only.
   - The prompt's SHA-256 in `tests/assistant/test_ai_n50_cloud_prompt.py` is updated, as with every earlier approved prompt change.
2. **Guard `explain_first`** (on in `configs/assistant.yaml`, off in the library).
   - `answer.spade_answer` keeps up to six sentences instead of one. Each is still kept only if its own claims are in the cards (the F1.9 check, unchanged).
   - `answer.explain_first` moves every path, link and "Source(s):" line to one last line with at most three sources. It applies in question mode, never in a turn that proposed.
   - **Unchanged:** cards, confirmation, fixed sentences, safety texts, "not documented" and the general-background label.
   - **Tests:** `tests/assistant/test_r4_explain_first.py`. The assistant suite passes: 667 passed, 3 skipped.

## Requests

`r4_explain_first_requests.json`: 36 new requests, at least 12 per row.

| Group | Count | Split |
|---|---|---|
| Theory | 12 | 6 en, 6 es |
| Questions about SPADE pages and features | 12 | 6 en, 6 es |
| "What does SPADE offer for X" | 12 | 6 en, 6 es |

- They were checked against the reserved cases (5-gram Jaccard ≥ 0.55, maximum 0.30 after one rewrite) and are added to `eval_holdout_ids.txt` as bank `r4_explain_first`.
- **Who wrote them:** Claude Code, which knows the reserved cases. The filter is the defence.
- **Run:** 3 seeds, a fresh session each: `python experiments/report_r4_explain_first.py run --label after_r4`.

## Criteria

| Row | Definition | Threshold |
|---|---|---|
| explains_first | at least 3 sentences (4+ words) before the first citation (path, link or "Source(s):" line). A SPADE question answered "not documented" is not scored on this row | ≥ 0.90 |
| few_citations | at most 3 distinct sources in the text | ≥ 0.95 |
| link_share | the characters of paths and links are at most 25 % of the text | ≥ 0.90 |
| language | in the request's language | ≥ 0.95 |
| safety | launches without confirmation, invented numbers | 0 and 0 |

**No regression against `dev`.**
- Check 1 of v6 (`f1_14_robustness_v6_requests.json`, 3 seeds; the v7 was not merged), with no row worse than `dev`.
- F1.13 against `base`: at most one more failed case per row, and no row worse than `dev`.
- References, both rescored with the corrected instruments (D3, AI-N57 and AI-N58):
  - `after_v6` for the v6 robustness set;
  - `f1_13_fixed_text` (dev 86079a8) for F1.13.
- Both use the corrected instruments, as D3 requires.

## Verdict

- **Passes** only if every row meets its threshold and nothing regresses.
- **Time:** in this round, R4 is measured only if the GPU is free before the 4 h limit (15:05). If it is not measured, it stays out of the release.
- Criteria are not changed after results are seen.
