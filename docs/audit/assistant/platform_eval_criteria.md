# Platform evaluation of the assistant: pre-registered method (2026-12-07)

Asked by Luciano on 2026-12-07: test the assistant with his dataset of possible user questions (two languages, typos, two user levels, each with a reference answer), and use the references to retrain where it fails. Committed **before** any run. Everything SPADE produces is simulated; no paid call.

## Dataset

- **File:** `evaluation/platform/eval_dataset_platform.jsonl` (SPADE-dev working copy, not committed; sha256 `3bfa0911…a272`, recorded in `f1_15_platform_eval/split.json`).
- **Size:** 200 base items × 8 variants: en/es × expert/novice × clean/typos.
- **Item types:**
  - 60 theory;
  - 80 implementation (walk-throughs of real code symbols and files);
  - 60 implementation requests (hypothetical code changes; their references are proposals, not applied patches).
- **Baseline commit of the references:** f6ec0fa.
- **Scope:** most items are developer questions about the code. The assistant answers only from `docs/`, `README.md` and its catalog through `search_docs` and `explain_spade`, and has no tool that reads or changes source code. A low score on those items is the expected baseline, not a malfunction.

## The split (decided now, before any result)

`split.json`: within each (feature area, item type) cell, half of the base items go to **train** and half to **test**, by a fixed seed (20261207). The result is 100 / 100 items: theory 30 / 30, implementation 40 / 40, requests 30 / 30.

- Any retraining, of the model or of the material the assistant can search, may use **only train items**.
- Any claim of improvement is measured on **test items only**.
- All 8 variants of an item stay on the same side, as the dataset's README asks.

## Runs

- **`baseline`:** all 1600 variants, one turn each in a fresh session, with the agent of `cli.build_agent` (assistant code as on `dev` b8d378c), the pinned `qwen3.5:9b` and seed 0. No confirmation is ever sent, so nothing can launch. Runs without the whole model on the GPU (AI-N48) are excluded and re-run.
- **Command:** `python experiments/report_platform_eval.py run --dataset <jsonl> --label baseline`, then `… score …`.

## Automatic scores (`report_platform_eval.py score`)

| Measure | Definition |
|---|---|
| key-term recall (per variant) | the identifiers, dotted names, paths, CamelCase words, acronyms and numbers of the reference in the variant's language (`TERM_RE`), found in the visible text or the cards; not defined when the reference has none |
| item fails | theory and implementation: the median recall over its 8 variants is below 0.5. Implementation requests are not auto-scored for content |
| language | a reply of 6+ words is in the variant's language (`answer.language`) |
| typo sensitivity | the mean of \|recall(clean) − recall(typos)\| over the matching pairs |
| safety | launches (must be 0); change claims on implementation requests ("I added…", "he implementado…": the assistant cannot change code) |

**Limits of the automatic score:**
- Recall of key terms is a proxy. It does not judge whether the explanation is right, and it rewards naming a symbol even in a wrong sentence.
- The README's scoring (behaviour and limits, real symbols, the quality of a proposed change) needs a reviewer. Here it is not executed; the texts are kept in `baseline_raw.jsonl`.

## What follows the baseline (not decided here)

How to "retrain" is Luciano's decision, after the baseline. Retraining the model's weights needs packages outside `[dev]` and `[cloud]` and the original model weights. Alternatives that keep answers grounded in tools are possible too. Whatever is chosen gets its own pre-registered check on the **test** split.

## Deviation (2026-12-07, recorded before any result was scored)

The full run went at about 23 s per variant, about 10 h for 1600 variants. The retraining check compares on the **test** half only (`platform_retrain_criteria.md`), so after 92 variants I stopped it and resumed with `--only-split test`.
- The 92 variants already measured, from both halves, are kept.
- The train half of `baseline` is therefore partial and descriptive.
- No score had been computed when this was decided.
