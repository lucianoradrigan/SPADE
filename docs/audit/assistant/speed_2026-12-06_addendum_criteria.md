# Speed guards: addendum to the paired F1.13 check (2026-12-06)

Written and committed **after** the runs `base`, `fixed` and `all` of `speed_2026-12-06_criteria.md` and **before** the two runs it adds. It does not change those criteria, nor the verdicts they give for `fixed` and `all`. Everything SPADE produces is simulated; no paid call.

## Why the addendum

1. **A measurement defect in `fixed` and `all`.**
   - The three runs wrote their outputs to `docs/audit/assistant/speed_2026-12-06/`. `search_docs` reads `docs/`, and its exclusion (`catalog.EXCLUDED_DOCS`, F1.1 round 3 and AI-N30) only skips the names `f1_1*` and `ai_n30_*`.
   - So, from `fixed` onward, the assistant found `base_review.md` and cited it as SPADE's documentation. In the 4 "not documented" requests (12 units), the cards point to `…/speed_2026-12-06/base_review.md`.
   - `base` ran before any of those files existed.
   - This is a fault of my harness (the folder name I chose), not of SPADE. The folder is now `docs/audit/assistant/f1_13_speed_2026-12-06/`, which the existing exclusion covers. No code changed.
2. **A real loss, independent of the defect.**
   - In i03, `empty_fixed_text` replaced the final answer that offered the alternative: impossible rejected with alternative fell from 15/15 to 12/15 (0.80 < 0.85).
   - So `fixed` and `all` fail criterion 2 whatever the "not documented" row says.
   - Since that loss comes from `empty_fixed_text`, the two new runs leave that guard off.

## The two added runs

Same Ollama session, pinned model, 42 conversations, seeds 0–2, and F1.13 scoring. The comparison is still against `base`, unchanged. The outputs go to the excluded folder.

| Run | Guards | Options of `latency_2026-12-06.md` §6 |
|---|---|---|
| `proposal` | `proposal_fixed_text=true` | 2 |
| `proposal_think` | `proposal_fixed_text=true`, `think_policy="selective"` | 2 and 4 |

**Criteria:** criteria 1–4 of `speed_2026-12-06_criteria.md`, word for word, each candidate against `base`. Passing still does not switch anything on.

```bash
B="python experiments/report_f1_11_benchmark.py --bench f1_13 --out-dir docs/audit/assistant/f1_13_speed_2026-12-06"
$B --label proposal       --guard proposal_fixed_text=true
$B --label proposal_think --guard proposal_fixed_text=true --guard 'think_policy="selective"'
```
