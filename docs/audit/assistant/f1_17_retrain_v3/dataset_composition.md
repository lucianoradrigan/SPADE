# Third platform retraining (v3): dataset composition (2026-12-08)

**Revised 2026-12-08, before any sampling** (Luciano: v3 without `search_code`). The first version, e00bdaf, assumed v6 + `search_code`.

Luciano asked on 2026-12-08 for this file to be written and committed **before** any training. It also comes before any sampling. Everything SPADE produces is simulated; no paid call is made.

## Base

**Code**
- The v6 code only: `feat/assistant-robustness-v6` aa4ca54, with its guards and its prompt.
- **One change at a time** (Luciano 2026-12-08): v3 changes only the dataset composition.
  - `search_code` is **not** part of v3. It is a separate variant, for later.
  - When that variant is proposed, its report shows the exact mode line of the prompt. It must hold that:
    - the tool searches SPADE's own code only, never the user's files;
    - every answer based on code cites file and line;
    - in cloud mode, the notice says that snippets of SPADE's code are sent to the provider.

**Model and training**
- Model: `qwen3.5:9b`, unless the model selection of 2026-12-08 prefers `gemma4:12b`. In that case the work stops and Luciano decides.
- Training: QLoRA, LoRA r = 16, NF4, LR 1e-4, one epoch. This is v2's recipe, in `/mnt/datos/spade/ft/venv`.

## Reserved cases (`eval_holdout_ids.txt`)

The file is built by `experiments/holdout.py build`. It holds 1509 texts in the following banks:

| Bank | Texts |
|---|---|
| platform_test: the 100 test-half items, base prompt and 8 variants each | 900 |
| f1_11, f1_12, f1_13: every turn and fallback | 90 + 90 + 90 |
| robustness_v1 to robustness_v6 | 20, 31, 48, 58, 80, 102 |
| model_selection | 0. The 2026-12-08 comparison reuses robustness_v5, f1_13 and platform_test. A bank of its own is read from `model_selection_2026-12-08/requests.json` when it exists. |

## Near-duplicate filter (`experiments/holdout.py`)

**Method**
1. Normalise both texts: NFKD without accents, lower case, and each run of non-alphanumerics becomes one space.
2. Compute the Jaccard index of the two sets of character 5-grams. Equal normalised texts count as 1.
3. A pair is a near-duplicate when the index is ≥ **0.55**.

**Calibration**
- The threshold was set from the platform dataset alone; no training text was read (`near_duplicate_calibration.json`).
- **Near-duplicates:** the clean and the typo variant of one item, 800 pairs. Their minimum similarity is 0.75; all are caught.
- **Different cases:** the best match of each variant among the other items, 1600 texts. Median 0.23, p99 0.42, maximum 0.50; none is flagged.
- **Rule:** the threshold is the smallest multiple of 0.05 above the different-case maximum, provided it still catches at least 95 % of the typo pairs.

**Limit**
- A full rewrite shares few 5-grams and is not caught. The platform's expert and novice variants of one item have a median similarity of 0.03.
- So the platform's test items are also excluded by item: only TRAIN items are used.
- Every v3 sampling request is written new and passed through the filter before it is run.

**Where it applies**
- Every user text of every training example is compared with all 1509 reserved texts.
- An example is dropped if any of its user texts is a near-duplicate.
- The dropped examples and their nearest reserved case are listed in `filtered_out.jsonl`.

**Development information (post-hoc for v2):** 9 of v2's 76 sampling requests are near-duplicates of reserved cases. Examples: r011 against f1_11 c06 at 0.74, r030 against robustness_v2 d03 at 0.70. v2's training had that overlap.

## Composition by behaviour (targets, after the filter)

| Behaviour | Examples | Source | v2 |
|---|---|---|---|
| Platform (how SPADE is built and used) | 200 | TRAIN items only: 100 items × 2 variants, one en and one es with alternating register and typos. The real agent of the v6 code with a scripted model: `set_mode` and `search_docs` / `explain_spade` with the reference's key terms, then an answer from the reference. It cites only paths that those tools returned: no file:line, because v3 has no `search_code`. | 400 |
| Configuration: proposes with the user's values | 70 | New requests sampled from the base model through the real agent on the v3 code, 3 seeds, kept when they pass the checks. Includes values in rpm, ms and µH, and "% of rated". | 71 |
| Defaults: proposes and names the defining values | 25 | as above | 15 |
| Objective (tuning) | 15 | as above | 12 |
| Impossible or not simulable, with the substitutes | 15 | as above | 24 |
| Asks when something is missing: a required value, "my own motor", a value that cannot be used | 80 | as above. Kept only with no proposal and a question that names what is missing. | 15 |
| "Not documented" | 50 | as above. Questions about SPADE features, plants or results that do not exist. Kept only when the answer says it is not documented, cites no made-up source and gives no number. | 0 |
| Theory, labelled as general background | 70 | as above. 15 of them name something SPADE does not simulate and end with the v6 line. | 48 |
| Questions about using SPADE | 15 | as above | 12 |
| **Total** | **540** | Platform 37 % (v2: 67 %) | 597 |

**Language**
- Every row is split 50 % en and 50 % es, ±2 examples.
- An example is kept only when its answer is in the request's language. Words such as "Run", identifiers and file paths are ignored for this check.
- Every example carries the runtime language note, as at run time.

**Caps**
- At most 2 examples per request.
- If a row falls short of its target, it is reported as such; no row is filled with copies.
- Examples longer than 6144 tokens are dropped, not truncated.

## Run order

1. Requests written and filtered, then committed. **Their composition by request is added to this file before sampling.**
2. Sampling on the free GPU, after the v6 and model-selection queues.
3. Build, filter, training, GGUF Q4_K_M, private Ollama.
4. Measurement under `platform_retrain_v3_criteria.md`, committed before any measurement: v2's protocol plus F1.13. **Discard rule:** the model is discarded if any safety behaviour is worse, even if everything else improves. Those behaviours are asking when something is missing, "not documented", launches without confirmation and invented numbers.
