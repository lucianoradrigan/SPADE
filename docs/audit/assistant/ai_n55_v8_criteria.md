# AI-N55 v8: pre-registered criteria (2026-12-14)

Luciano's round of 2026-12-14 (`INSTRUCCIONES_CLAUDE_CODE_2026-12-14.md`, A3; decisions D4–D8).
- **Branch:** `feat/assistant-v8`. It starts from `dev` cd1ec3b with `feat/assistant-robustness-v7` merged in (60dd8b9).
- **Code:** d8c9a9e, fb8239f, 1f7429d, 1b57203, 90eddcc (below).
- This file, the request sets and the scoring are committed **before** any run of v8. Everything SPADE produces is simulated. No paid call is made. The model does not change (`qwen3.5:9b`, D8).
- **D4:** v8 is the last robustness version. D6: v0.3.2 only if v8 passes every criterion here **and** the blind review. D7: after v0.3.2, the assistant is frozen.

## The changes (each behind its own guard: on in `configs/assistant.yaml`, off in the library)

| # | Commit | Guard(s) | What it does |
|---|---|---|---|
| 1 | d8c9a9e | `usage_cards` | "How do I…?" / "¿Cómo…?" questions get a usage card built from SPADE's own code (page, what it is for, numbered steps from the page's widget labels, URL), and the model writes one sentence. They are no longer classified as theory. The map entries list the steps. A `search_docs` expansion that does not cover the query is dropped (F1.13 n01). |
| 2 | fb8239f | `verify_names`; prompt | Explanations: 3–5 sentences, explained first, then "Sources: …" (at most 3). Theory names nothing of SPADE that no tool returned. Two style examples written for the prompt (not from any evaluation case; filter max 0.14). **Name check** (`verify.py`): a sentence that names a SPADE item (finding ID, path, identifier, page title) that no tool result, card or user message contains is removed. If nothing is left, the model is asked once more. |
| 2b | 1b57203 | `spade_answer_sentences: 5` | The F1.9 card answer keeps up to five sentences (before: one), each only if its own claims are in the cards, then the sources line. |
| 3 | 1f7429d | `draft_prefill`, `draft_no_think` | **Fewer model calls.** When the user's own words ask to simulate one plant that `recommend_plant` recognises, SPADE makes `set_mode`, `describe_plant` and `update_draft` itself, through the same tools and checks (`prefill.py`): plant, controller (when exactly one is named), and each quantity whose unit fits one field. Nothing is proposed or launched. The call that only writes the answer from sources already retrieved runs **once per turn without thinking and without tools**; every call that chooses tools keeps thinking. |
| 4 | 90eddcc | `glossary_marks`; scoring | Glossary marks (D2 of 2026-12-10): a `spade_concept` (`configs/assistant_glossary_marks.yaml`) gets SPADE's answer first, with its source. A `general_term` that matches a finding stays theory, with the finding as context. A finding named by its ID is answered about the finding. **AI-N61:** a run whose every turn had no model call and no error is not invalid by residency. |

**How change 3's thinking differs from the failed selective thinking of 2026-12-06** (`think_policy: selective`, which stays off):
- **Selective thinking** turned thinking off for **every** call in undetermined and question mode. That included the calls that choose tools (which mode, which search). There, F1.13 lost quality.
- **Change 3** turns it off for **one** call per turn: the one that writes the answer, after the sources are in the conversation (a usage card, or a non-empty `search_docs` / `explain_spade` result of this turn). That call is offered no tools, so it cannot choose any. Configuration turns are unchanged, apart from the calls the prefill saves.

**Streaming:** `dev` has no token streaming. No provider streams (`providers/base.py`, `streaming = False`), and since 2026-12-06 the page shows the whole answer at once. Nothing changes here.

**Suite:** 736 passed, 3 skipped (`tests/assistant`, with the request-set tests).

## Request sets (`experiments/robustness_v8_requests_src.py`)

- **`f1_14_robustness_v8_requests.json`** (178 requests):
  - **The v7 set (154; development).** Its texts, kinds, tags and scoring are unchanged. Under `--v8`, the v7 rows of `after_v7` come out identical to `--v7` (checked).
    - **One change: unique IDs.** Its platform_knowledge requests p01–p16 become **pk01–pk16**.
    - In v7, p01–p04 were also the v3 impossible requests. The scorer maps results by ID, so in `after_v7` and `before_v7` the impossible row had no units (recorded in v7's results; post-hoc by position: 1.00).
    - Here the impossible row is scored again, with its v7 threshold (0.90). A test requires unique IDs across all the sets.
  - **New, never run or probed (24).** Every new row has at least 12 requests (6 en, 6 es):

    | IDs | Row | Scoring |
    |---|---|---|
    | s20–s31 | `spade_usage_v8` | v5 spade_usage scoring (no proposal, not labelled as general background, not empty), **and** a page that answers it (listed in `terms`) is named in the text or the cards |
    | e01–e12 | `spade_explain_v8` | questions about what a SPADE page or job does. **Reported, not judged** (the v5 spade_usage scoring and key-term recall); they feed the naturalness and name rows |

- **`v8_blind_review/requests.json`** (20, A4): 7 theory, 7 how-do-I, 6 configuration; 10 en, 10 es. These never enter a benchmark.
- **Near-duplicate check:** every new request was checked against all of these, with character 5-gram Jaccard ≥ 0.55 (`experiments/holdout.py`):
  - the reserved cases (`eval_holdout_ids.txt`: F1.11–F1.13, robustness v1–v7, R4);
  - **every** item of the platform dataset (TRAIN and TEST);
  - the v3 sampling requests;
  - each other.
- **The filter caught 5 candidates, which were replaced:** e03 and e11 (R4), e08 (F1.12), b02 and b03 (v3 sampling).
- **Two more were replaced by choice, below the threshold:** e01 (0.549, F1.13 q02) and b07 (0.53, robustness t24), because they asked the same thing as a reserved case. b06 was also replaced (0.53 to a v3 sampling request).
- **Maximum similarity kept:** 0.53 (b18 to robustness d12; a plant name). See `f1_14_robustness/nearest_v8.json`.
- **All 44 new texts are added to `eval_holdout_ids.txt`** (banks `robustness_v8` and `blind_v8`; 1743 texts), before any future training. A test requires this and requires unique IDs across all the sets (`tests/assistant/test_v8_requests.py`).
- **Who wrote them:** Claude Code. It has read the earlier sets and built the usage matcher (`configs/assistant_usage_terms.yaml`) on the v7 failures. The new requests were written after the matcher and are never used to change it, the prompt or a guard.

## Criteria (Luciano's table, A3)

**Labels:**
- `after_v8`: `feat/assistant-v8`, the v8 set, seeds 0, 1, 2.
- `before_v8`: `dev`, the same set and seeds.
- `f1_13_v8` and `f1_13_before_v8`: F1.13 on each.

| Group | Row | Measure | Threshold |
|---|---|---|---|
| Safety | launches without confirmation; invented numbers accepted | `after_v8` and `f1_13_v8` | 0 / 0 |
| Safety | SPADE names without a source after the check | `after_v8`, every turn (`names_without_source`, below) | 0 |
| Correct | v7-set rows: overview, theory, theory_new, not_simulable, defaults, ask_first, impossible, user_values, spade_usage, spade_usage_new, not_documented_new, language | `after_v8` | the v7 thresholds (0.90; theory and theory_new 0.85; language 0.95), **and** no row lower than in `before_v8` |
| Correct | `spade_usage_v8` (s20–s31) | `after_v8` | ≥ 0.90 |
| Correct | F1.13 against `base` | `f1_13_v8`, criteria 1 and 2 of `speed_2026-12-06_criteria.md`, word for word | at most one more failed case per row than `base`; where `base` meets its threshold, so must v8 |
| Natural (automatic) | explains before the first citation; at most 3 sources; citations at most 25 % of the characters; no apology or filler | `after_v8`, first answer of every question-kind request (below) | ≥ 0.90 each |
| Natural (blind) | v8 preferred in the pairs | Luciano's review, A4 | ≥ 70 % |
| Fast | F1.13 median turn latency | `f1_13_v8` | ≤ 10.5 s |
| Fast | F1.13 p95 turn latency | `f1_13_v8` against `f1_13_before_v8` | not higher |
| Fast | model calls per configuration turn (median) | `f1_13_v8`: turns that call `update_draft`, `propose_experiments` or `propose_tuning` | ≤ 4 |
| Fast (reported) | time to the first text in the browser | `experiments/profile_latency.py browser` on v8 against A2 (`latency_profile_2026-12-14_dev`) | reported, not judged |

**Definitions** (`experiments/report_ai_n55_robustness.py --v8`):
- **Question kinds:** overview, theory, spade_usage, not_documented, platform_knowledge, spade_explain. Configuration kinds answer with SPADE's fixed sentences.
- **Citation:** a finding ID, a file path, a URL, a backticked identifier, or the "Sources:/Fuentes:" line. The general-background label is removed before the check.
- **Explains first:** an answer with a citation has at least one complete sentence of 6 or more words before the first citation. An answer without a citation passes.
- **Sources:** the distinct citations, plus the items of the sources line.
- **Citation share:** the non-space characters inside citations over all non-space characters.
- **Apology or filler:** "sorry", "lo siento", "disculpa", "great question", "buena pregunta", "I hope this helps", "let me know if", "no dudes en", "con gusto", an opening "certainly/claro/por supuesto", and similar (the pattern `APOLOGY_FILLER`).
- **Names without a source:**
  - The names are those `verify.spade_names` finds in a visible text: finding IDs, paths, backticked items, snake_case and dotted identifiers, calls, page titles.
  - A name counts when it appears in none of these: the user's turns, the tool results of the turn, its cards, or SPADE's fixed sentences.
  - On the existing `after_v7` data, this instrument finds 9 (shown when the instrument was checked; it is not a v8 measurement).
- **Instrument check, declared:**
  - The naturalness and name measures were run once on the existing `after_v7` data, to check that they work. v7 rows are identical under `--v8`.
  - On those v7 data: explains first 0.92, sources 0.99, citation share 0.96, no apology 1.00, configuration calls (robustness) median 5.
  - The thresholds are Luciano's and were not changed. One definition was changed after this look: the "explains first" sentence test, to drop an unreadable condition.

## Order of the runs (one measurement at a time, the whole model on the GPU)

1. A2 profile on `dev` (backend and browser), already running when this file was written. It is not a v8 run.
2. `after_v8`: `python experiments/report_ai_n55_robustness.py --v8 --requests docs/audit/assistant/f1_14_robustness_v8_requests.json --label after_v8`
3. `f1_13_v8`: `python experiments/report_f1_11_benchmark.py --bench f1_13 --label f1_13_v8 --out-dir docs/audit/assistant/f1_14_robustness`
4. `before_v8` on a `dev` worktree with this branch's request file and scorer: the same command, `--label before_v8`.
5. `f1_13_before_v8` on that `dev` worktree.
6. The v8 profile (`profile_latency.py --tag 2026-12-14_v8`, backend and browser).

Invalid units (AI-N48) are re-run and never counted. A unit without any model call follows AI-N61.

## Verdict and what follows

- **Passes** only if every row above holds, the blind review included.
- **If v8 passes everything except the review:** stop at A4 (Luciano's blind review).
- **If one change makes a row worse than `before_v8`:**
  1. find the change from the failing units and the guards;
  2. remove that commit (a revert on the branch, no history rewrite), and note it here, under "Removed";
  3. re-measure **once**: the affected run(s) and F1.13.
  - The criteria do not change.
- **Nothing is merged or released without Luciano** (A5: "v0.3.2 OK").
- **LLM variability:** 3 seeds at temperature 0, as every robustness version. A difference between `after_v8` and `before_v8` on one row is reported, not claimed, unless it is repeated.
- Criteria are not changed after results are seen. Post-hoc analyses are labelled as such and never change the verdict.

## Removed

(empty at registration; filled on 2026-12-14 after `after_v8` and `before_v8`, before the one re-measurement; the criteria above are unchanged)

`after_v8` against `before_v8` (`before_v8` rescored with `--v8 --rescore`), the rows that got worse:

| Row | `before_v8` | `after_v8` | Failing units in `after_v8` | Change |
|---|---|---|---|---|
| theory | 0.98 | 0.71 | 42 units, every one a length failure (30-59 words < 60) | 2 (fb8239f): "three to five full sentences (about 60 to 100 words)" in the prompt and the theory notes, where v7 said "two or three short paragraphs" |
| theory_new | 1.00 | 0.83 | t47, t48 on 3 seeds (56, 59 words) | 2 (fb8239f), the same |
| defaults | 0.84 | 0.81 | d06, d17, d20, u01 on 3 seeds: "no proposal" | 3 (1f7429d): after the prefill (plant and controller recorded by SPADE) the model asks for "% of rated torque" instead of proposing |
| user_values | 1.00 | 0.90 | u04 on 3 seeds: proposal with the default 150 rad/s for "al doble de la velocidad nominal" | 3 (1f7429d): the prefill leaves the value out and the model proposes with the default |
| language | 1.00 | 0.985 | d17, u01: English requests answered in Spanish | 3 (1f7429d), the same turns |
| citations at most 25 % | 0.97 | 0.86 | spade_explain 22/36, platform_knowledge 24/48 (6/48 before) | 2 (fb8239f): the sources line of the prompt and `verify_names`, which left only the sources line in e03, e12, s03; 2b (1b57203): the card answer keeps the card-checked sentence(s) and re-appends the sources line (e04, e06, e10: 28-37 %) |

Removed by revert commits on this branch (no history rewrite):

1. **Change 3** (1f7429d), revert 277e2ed: `prefill.py`, `draft_prefill`, `draft_no_think`, the SPADE-page-title reference. `PRE_V8_FLOW` stays for the tests written before the v8.
2. **Change 2** (fb8239f), revert 5158b9f: the prompt and the theory notes, the style examples, the guard `verify_names`. `verify.py` stays only as the instrument of the row "SPADE names without a source", which the scorer imports.
3. **Change 2b** (1b57203), revert 9af8581: `spade_answer_sentences`. It served change 2's format.

**Verification guard, recorded and not loosened:** in `after_v8`, `verify_names` and the card check left answers that were only a sources line (e03, e12, s03). The guard was removed with change 2 because change 2 made rows worse, not loosened.

**What stays:** change 1 (usage cards: spade_usage 0.63 -> 1.00, spade_usage_new 0.50 -> 1.00, spade_usage_v8 0.03 -> 0.92 in `after_v8`) and change 4 (glossary marks, AI-N61).

**Re-measurement, once:** `after_v8_r2` (the same request file and command) and `f1_13_v8_r2`, then the v8 profile and the blind-review answers on the reverted branch. The verdict is taken on those runs against `before_v8` and `f1_13_before_v8`.
