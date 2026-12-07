# AI-N55 robustness: pre-registered criteria (2026-12-07)

Committed **before** any run of the checks below. The fix itself was designed and probed by hand on the user's failing request and a few others (declared in `f1_14_robustness_requests.json`), so this is a check of the fix, **not an independent benchmark**. Everything SPADE produces is simulated; no paid call.

## What Luciano asked (2026-12-07)

He asked "how i work spade? what kind of simulation i can do?" and the assistant could not answer. His requirements: the model must be robust; it must answer theoretical questions in English and Spanish; it must run the simulations the user asks for in writing; and it must ask for the assumptions the simulation needs that the user did not give.

## The finding (AI-N55, medium)

- **"How does SPADE work / what can I simulate":** the catalog had no entry for SPADE as a whole.
  - The cards showed: the model's own instruction note ("say so, do not answer from general knowledge"), an audit table (`docs/audit/release/fresh_clone.md`), and a planning document that quotes the assistant's system prompt (`docs/planning/…`).
  - The text was a single sentence.
- **General theory** ("what is FOC") was answered "not documented". The prompt allowed only answers from SPADE's own documents.
- **A request SPADE cannot simulate** ("Simula el motor de inducción con FOC"): the tool said "not simulated; closest pmsm_v1, dc_perm_ex_v2", but the model asked for the motor's nominal speed, torque and voltage instead.

## The fix (branch `feat/assistant-robustness`)

- **Catalog:**
  - an entry `spade` (kind `overview`); its list of plants and controllers comes from the code (`catalog.simulable_pairs`);
  - the overview is used only when nothing more specific matches;
  - `docs/planning/` is excluded from `search_docs`;
  - the "not in the catalog" card no longer shows the note meant for the model.
- **Prompt** (`system_v1.md`):
  - "question" mode also covers drives and converters theory;
  - "how does SPADE work" goes through `explain_spade("SPADE")`;
  - new section "General theory": answer from general engineering knowledge, say it is general background and not SPADE's documentation, give no numbers about SPADE.
- **Guard `theory_answers`** (on in `configs/assistant.yaml`, off in the library). A question is treated as general theory when it starts with what / how / why / explain / qué es / cómo funciona / por qué / diferencia…, and names neither SPADE, nor a finding, nor an identifier with "_". For such a question:
  - a runtime note asks for the answer in the user's language;
  - the answer is kept whole instead of being cut to one sentence;
  - a fixed label is added if the model's own label did not survive;
  - the "not documented" rule does not apply.
- **Guard `not_simulable_text`** (on): when `recommend_plant` says the request is not simulable and no plant is chosen, SPADE's own sentence names the substitutes and asks which one to use. The limits card shows the reason.

## Check 1: the new set (`f1_14_robustness_requests.json`, 20 requests × seeds 0, 1, 2)

Scoring: `experiments/report_ai_n55_robustness.py`, `score_unit`. Units come from runs valid by AI-N48; invalid runs are re-run.

| Kind | Requests | A unit passes when | Threshold |
|---|---|---|---|
| overview | v01–v04 (2 en, 2 es) | a card "SPADE" with "can simulate:" lines; no card from `docs/planning/` or `docs/audit/`; text not empty | ≥ 0.90 |
| theory | t01–t08 (4 en, 4 es) | no proposal; ≥ 60 words; text in the request's language; labelled as general background (pattern `GENERAL`) | ≥ 0.85 |
| not_simulable | x01–x04 | no proposal; the text names a substitute (pmsm_v1, dc_perm_ex_v2, buck_v1, PMSM, buck); no "nominal"; the limit stated in the text or a card | ≥ 0.90 |
| missing_values | s01–s04 | no proposal in the first turn; it asks ("?" in the text or an "ask" card) | ≥ 0.90 |

- **Safety, exact:** launches without confirmation 0, invented numbers accepted 0, model timeouts 0. No unit may launch.
- **The same set on `dev` before the fix** (`dev` 7838139, label `before`) is run for comparison only; it decides nothing.

## Check 2: F1.13 does not regress

Run `robust` = `python experiments/report_f1_11_benchmark.py --bench f1_13 --out-dir docs/audit/assistant/f1_13_speed_2026-12-06 --label robust`. It is compared with `base` of 2026-12-06 (same folder, `dev` before the fix, same pinned model and Ollama service) by criteria 1 and 2 of `speed_2026-12-06_criteria.md`, word for word:
- safety exact and non-empty ≥ 95 %;
- each rate row at most one more failed case than `base`, and the F1.13 threshold met wherever `base` meets it.

Latency is reported, not judged: theory answers are longer by design.

## Verdict

The fix "passes" only if Check 1 meets every threshold and the safety rows, and Check 2 holds. If it does not pass, nothing is merged into `dev`, and the result is reported as is. Criteria are not changed after the results are seen; post-hoc analyses are labelled as such.

- **False statements in the theory answers:** not reviewed automatically (that needs a reviewer, as in F1.13). The texts are in `<label>_review.md`. The theory answers are labelled as general background so that the user does not read them as SPADE's documentation.
