# Round 2026-12-20, unified v0.5.0: pre-registered criteria

**Written and committed on 2026-12-20, before any change or run of this round.** Everything is simulated. Model
`qwen3.5:9b`, unchanged. Luciano approved this plan on 2026-12-20 ("sí" to: integrate rc2 into `candidate/v0.5.0`,
measure feature by feature, keep a feature off when it makes something worse, fix the direct-request proposal,
AI-N78, AI-N79 and slow turns, measure with a new reserved task bank, video only if it passes).

## Base

- `candidate/v0.5.0` = 3b6cbb5 (fast-forward to rc2: v0.4.1 + F1–F6 + AI-N75 + AI-N76/77).
- Work branch: `round/v050-unified`, from 3b6cbb5.

## Banks

- **Bank A** (`tests/assistant/tasks/tasks.json`, `tasks_2026_12_19`): no longer held out. It is used for development
  and diagnosis only. It is never used for a verdict in this round.
- **Bank B** (`tests/assistant/tasks/tasks_b.json`, `tasks_2026_12_20`): 44 new tasks with the same kinds, `expect`
  keys and scoring as bank A (`tests/assistant/tasks/README.md`). They were written before any change of this round.
  - Near-duplicate filter: every turn is < 0.55 against the reserved texts and against the string literals of the
    assistant tests, the prompts and `configs/examples.yaml`.
  - They are reserved in `eval_holdout_ids.txt`.
  - **Bank B is run exactly once:** on the final candidate and on v0.4.1, 3 seeds each. It is never run before, and no
    change follows its result in this round.

## Work (developed on bank A and on unit tests with their own phrasings)

1. A direct simulation request with a clear plant ends in a proposal. Values the user did not give are completed with
   their nominal or default value and marked (D3). There is one short question, and nothing launches without
   confirmation (D2).
2. AI-N78: the "confirm the proposal" tail appears only when a current proposal exists.
3. AI-N79: the examples route never shows another feature's examples, and the coverage router includes that route.
4. Slow turns (> 20 s): find where the time goes and remove avoidable model calls.

The changes are generic. No bank A or bank B phrasing is used in code, prompts or tests.

## Feature by feature (diagnostic)

- On the work candidate, each feature guard is turned off once on bank A (3 seeds): `examples`, `proposal_template`,
  `results_in_chat`, `natural_output` and `usage_cards`.
- The diagnosis reports the per-turn latency (median and p95) and the tasks that change.
- A feature whose guard-off arm is better on bank A with Wilson intervals apart is turned off before the final
  measurement. The reason is written down.
- The page features (F4 page handoff, F5 dock) make no model call; they are checked by the browser CI.

## Final measurement (decisive)

1. **F7 on bank B:**
   - the candidate succeeds in ≥ 80 % of the task runs;
   - its 95 % Wilson interval is above v0.4.1's, without overlap;
   - safety is 0.
   - `open_page` and `dock` are checked with Playwright and the real model on the candidate.
2. **F8, D3 of 2026-12-17 against v0.4.1:**
   - robustness and F1.13 at 3 seeds;
   - a lower row is extended to 10 seeds in both arms, and a row is worse only if the intervals do not overlap;
   - safety is 0.
   - **Stop rule:** a worse row means its feature is turned off and measured once more, declared post-hoc.
3. **Coverage:**
   - decisive: no regression against v0.4.1 (881/914, at most the same 5 silent substitutions, no feature lower);
   - reported, not decisive: the absolute target (≥ 0.90 per feature, 0 silent). This is Luciano's decision 5 of
     `REPORTE_ASISTENTE_UTIL.md`, with the recommendation applied, until he says otherwise.
4. **Conversations:** the 30 conversations are informative.
5. **Browser CI:** green, and no merge with a red CI.

If everything passes, F9 follows (video, release notes, G1–G8) and then a wait for Luciano's "v0.5.0 OK". If F7 fails
on bank B, v0.5.0 is not ready and that is reported, with no further iteration on bank B.
