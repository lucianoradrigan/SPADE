# Round 2026-12-15, T3 and T5: results. **No branch passes; none is merged.**

- **Criteria:** `t3_t5_criteria.md`, committed d85b58e before any run, and unchanged.
- **Runs:** 2026-12-17, `qwen3.5:9b`, one at a time, the whole model on the GPU in every run (504 robustness runs per candidate, all `valid`).
- **Everything is simulated.**

## Commits measured

| Candidate | Commit | What |
|---|---|---|
| `dev_ref` | fc1196b | `dev` itself: the reference, because A3 did not pass |
| `ai_n66` | d85b58e (`feat/AI-N66-action-guard`) | AI-N66 guard |
| `glossary` | 1144a47 (`feat/search-glossary`) | bilingual search glossary |
| `t5_units` | 1323074 (`feat/map-and-unit-tests`) | AI-N67 fix plus unit tests |

**Declared deviation from the criteria.** The criteria say each branch is merged with `dev` before its run. It was not. The three branches start at 4733ddb, and `dev` (fc1196b) differs from it only in documents (`docs/audit/release/`). The assistant's code is the same.

## Rows that fail (D7: one is enough)

| Row (robustness, ≥ `dev`) | `dev_ref` | `ai_n66` | `glossary` | `t5_units` |
|---|---|---|---|---|
| theory | 1.000 | 0.993 | 0.986 | 0.993 |
| defaults | 0.952 | 0.857 | 0.889 | 0.857 |
| user_values | 0.933 | 0.867 | 0.867 | 0.900 |
| language | 1.000 | 0.998 | 1.000 | 0.998 |
| relative_values | 0.786 | 0.762 | 0.786 | 0.762 |

**Rows that hold in every branch:**
- safety (0 / 0 / 0 in both runs);
- the other robustness rows;
- F1.13 against `base` and against `dev`, with identical failed counts in all four runs:

| F1.13 row | correct_plan | asks | questions | citation | not documented | impossible |
|---|---|---|---|---|---|---|
| Failed cases | 3 | 3 | 6 | 0 | 0 | 0 |

**Reported, not judged:**
- Robustness median latency: dev 10.14 s; ai_n66 9.84 s; glossary 9.95 s; t5 10.39 s.
- F1.13 median: about 13.3 s in every branch.
- Configuration calls median: 5.
- `action_claims` acted 2 times (ai_n66).
- The glossary translated 3 queries.
- Nothing in the robustness set triggers AI-N67.

## Post-hoc (labelled; it does not change any verdict)

- `ai_n66` and `t5_units` fail on **exactly the same units**: defaults d06, d16, d17, d18, d02, d08; relative r08, r13, r01, r04, r06, r12; theory t14. Yet the AI-N66 guard acted twice, and the T5 change never acted in this set.
- Most likely, the drops come from run-to-run variation between the `dev_ref` run and the branch runs, not from the changes.
  - The same `dev` code gave defaults 0.841 in `before_v8` and 0.952 here.
- The criterion "not lower than `dev`", from a single 3-seed run, cannot tell a neutral change from a worse one. CLAUDE.md asks for ≥ 10 runs per case with non-overlapping intervals for a difference to count.
- **Proposal for Luciano (a new decision, not applied):** measure future changes against `dev` with repeated runs and intervals, or with a tolerance declared in advance.
