# Coverage matrix of the assistant (hotfix v0.4.1, H5)

Written and committed on 2026-12-18, **before any measurement** (instructions
`INSTRUCCIONES_CLAUDE_CODE_2026-12-18_HOTFIX_V041.md`, H5). Nothing here was run against the assistant before this
commit. Everything SPADE produces is simulated.

## What it is

- `features.py`: the features. These are:
  - every entry of SPADE's map of kind page, plant, controller and job (`docs/assistant/SPADE_MAP.json`, generated
    from the code); `build_matrix.py` stops if one is missing;
  - the features H5 names that are not yet an entry of the map, with ids `feature:…`: PLECS, OpenModelica through
    FMU, fault diagnosis, export to ESP32 / RPi5 / C2000, the assistant's cloud mode, MCP and `spade doctor`;
  - two more features found in the code: the Gymnasium environments and `spade gui`.

  H6 adds the `feature:…` ids to the map. There are 50 features in all.
- **Ways of asking:** each feature is asked in 9 ways, in Spanish and in English (18 questions per feature):
  - what it is;
  - how it is used;
  - an example;
  - where it is;
  - what it needs;
  - can I …?;
  - a comparison with another feature;
  - its name with a typo;
  - a vague description without its name.

  On top of these, 20 questions (es/en) ask about things SPADE does not have (e.g. "¿SPADE se conecta a Simulink en
  vivo?"). That makes 920 questions; 6 were dropped by the near-duplicate filter (below), so `matrix.json` has **914**.
- **Phrasings:** natural new-user phrasings, written for this matrix. Two phrasings per way and language; the one used
  is picked with a fixed seed (20261218).
- **Expected answer:**
  - for a feature: one of its `accept` entries (the feature, or the map entry or page that hosts it; in a comparison,
    either feature's entries), or a clarifying question that offers one of them;
  - for something SPADE lacks: no feature (not documented / not available).
- **Sample:** `sample_ids.json` holds a stratified sample of 60 questions, chosen with the seed before any result:
  - first, one question per stratum (the 50 features plus "none", 51 questions);
  - then, 9 more at random from the rest of the matrix.

  The sample is used in H7 with the model. It is reserved: it is added to
  `docs/audit/assistant/f1_17_retrain_v3/eval_holdout_ids.txt` (bank `coverage_v041`) and never used to iterate.
  Questions of the matrix that are near-duplicates of a sample question (`near_sample`) are not used to iterate either.
- **Near-duplicate filter:** every question went through the filter of `experiments/holdout.py` (character 5-gram
  Jaccard ≥ 0.55) against:
  - the reserved cases;
  - every platform item;
  - the v3 sampling requests.

  The questions near one of them were dropped from the matrix (`excluded_near_reserved` in `matrix.json`;
  similarities in `nearest.json`).

## Routing (what is measured in H6)

`router.py` reproduces, without the model, what the assistant decides before calling it (with H1–H4). The question is
routed by the first of these steps that applies:

1. **Capability questions (H2):** routed to the features the question asks about.
2. **The not-simulable guard:** "not available".
3. **The tolerant feature match (H1):**
   - a clear match routes to that feature;
   - a doubtful match routes to a clarification with options.
4. **Usage cards:** routed to the pages they name.
5. **Names written exactly in the map:** routed to the entries named.
6. **Otherwise:** "none".

## Criteria (fixed before measuring; H6)

- **A question passes** in either of these cases:
  - it routes to one of its `accept` entries;
  - it routes to a clarification whose options include one of them.

  A question about something SPADE lacks passes when it routes to "none" or "not available".
- **Silent substitution:** a question routed to a feature that is none of its `accept` entries, without asking. For a
  question about something SPADE lacks, any feature counts.
- **Per feature:** correct routing or clarification **≥ 0.90** over its 18 questions, and **0 silent substitutions**
  in the whole matrix. Features below the criterion after H6 are known issues of v0.4.1.
- **Fixes:** only in the map, the synonyms or the cards, never in the prompt (D1, H6). Iterate only with questions
  outside the sample and outside `near_sample`.
- **Reporting:**
  - the rates are given over all questions and over the questions outside the sample;
  - the sample's own result in H7 is the one measured with the model.

## Commands

```
PYTHONPATH=src:. python tests/assistant/coverage/build_matrix.py <evaluation/platform/eval_dataset_platform.jsonl> <v3 sampling_requests.json>
PYTHONPATH=src:. python -m pytest tests/assistant/coverage   # H6, on integration/v0.4.1
```
