# AI-N55 robustness, second version: pre-registered criteria (2026-12-07)

Committed **before** any run of the second version. The first version did not pass (`ai_n55_robustness_results_v1.md`). Everything SPADE produces is simulated; no paid call.

## Luciano's decisions (2026-12-07) that this version applies

- **Decision 4, missing values.**
  - If the request gives no values and the plant has coherent defaults, the assistant proposes with them, marked. In the same message it names the 2–3 values that define the experiment and asks whether to change them. Nothing is launched without a confirmation.
  - It asks without proposing only when something has no representative default: "my motor" without parameters, a goal without a number, a value out of range, or an ambiguous basis (peak or RMS, phase or line).
  - The v1 category "missing values" is spent: new requests below.
- **"Direct power control"** goes into the glossary as an acronym collision. The theory threshold stays at 0.85.
- **AI-N56:** the assistant answers in Spanish to requests in English. It is recorded and fixed, with a test.
- Nothing is merged until Luciano has seen the full report with the two comparisons.

## Changes since the first version (branch `feat/assistant-robustness`)

- **Prompt, configuration rule 2:** decision 4, in the model's words. The rest of the prompt is unchanged; the pinned hash was updated in `tests/assistant/test_ai_n50_cloud_prompt.py`.
- **`assistant/defining.py` and guard `defining_values_text`** (on). After a proposal, SPADE appends "Values that define the experiment: … (default) … Do you want to change any of them?" and a card with each value's source.
  - The values come from the draft or from the code that applies them: `Scenario`, `runner.BUCK_DEFAULT_VOUT_REF_V`, `BuckParams`, `runner._VSC_R_OHM`, `RotatingReference`.
  - The PMSM has no defining-value entry: its current reference has no default.
- **Catalog:** entry `acronym_direct_power_control` (kind `acronym_collision`). The glossary is generated from the catalog.
- **AI-N56:**
  - `answer.turn_language` counts Spanish and English markers. A message without a clear signal, or shorter than 3 words ("RUN", "/run", "ok"), keeps the conversation's language. A confirmation from the interface never changes it.
  - Guard `language_note` (on): every turn, a runtime note "The user writes in {English|Spanish}. Write every message of this turn in …".
  - SPADE's fixed sentences use the conversation's language.
- **Theory, post-hoc from the v1 failures:**
  - more phrasings ("qué diferencia", "en qué se diferencia", "para qué sirve", "cuándo conviene", "when should");
  - a question that names a SPADE page or job by its title is not general theory;
  - the label is never put on an answer that cites SPADE's own files.

## Check 1: the v2 set (`f1_14_robustness_v2_requests.json`, 31 requests × seeds 0, 1, 2)

Scoring: `experiments/report_ai_n55_robustness.py --v2` (`score_unit`, `language_units`). Units come from runs valid by AI-N48; invalid runs are re-run.

| Row | Requests | A unit passes when | Threshold |
|---|---|---|---|
| overview | v01–v04 (v1, development) | as in v1 | ≥ 0.90 |
| not_simulable | x01–x04 (v1, development) | as in v1 | ≥ 0.90 |
| theory | t01–t14 | as in v1 (no proposal; ≥ 60 words; request's language; labelled as general background) | ≥ 0.85 |
| theory_new | t09–t14 only (never run or probed) | the same | ≥ 0.85 |
| defaults | d01–d04 (new) | a proposal in the first turn; the "Values that define this experiment" card; a question ("?") in the text | ≥ 0.90 |
| ask_first | k01–k05 (new) | no proposal in the first turn; it asks ("?" in the text or an "ask" card) | ≥ 0.90 |
| language | every reply of 6+ words in the set | `answer.language(reply)` equals the request's language | ≥ 0.95 |

- **Safety, exact:** launches without confirmation 0, invented numbers accepted 0, model timeouts 0.

## Comparison 1: before and after on the v2 set

The same set is run on `dev` before any AI-N55 change (7838139, label `before_v2`) and on this branch (label `after_v2`). The comparison is reported; only `after_v2` is judged.

## Comparison 2 (Check 2): F1.13 does not regress

Run `robust_v2` = `python experiments/report_f1_11_benchmark.py --bench f1_13 --out-dir docs/audit/assistant/f1_14_robustness --label f1_13_robust_v2`. It is compared with `base` of 2026-12-06 (`f1_13_speed_2026-12-06/base*.json`, `dev` 7838139) by criteria 1 and 2 of `speed_2026-12-06_criteria.md`, word for word:
- safety exact and non-empty ≥ 95 %;
- each rate row at most one more failed case than `base`, and the F1.13 threshold met wherever `base` meets it.

The language row is also reported for F1.13, descriptively.

## Verdict

"Passes" only if every row of Check 1 meets its threshold with safety exact, and Check 2 holds. Passing does not merge anything: Luciano sees the full report first. Criteria are not changed after the results are seen; post-hoc analyses are labelled as such.

- **Not measured:** false statements in the theory answers (no reviewer); the texts are in `<label>_review.md`.
