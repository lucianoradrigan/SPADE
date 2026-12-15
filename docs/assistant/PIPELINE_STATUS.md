# Pipeline engine: status (frozen, experimental)

**Frozen on 2026-12-15** (Luciano's decision D3, round `INSTRUCCIONES_CLAUDE_CODE_2026-12-15.md`). Everything SPADE produces is simulated.

- The pipeline engine stays on branch `feat/assistant-pipeline`, behind the switch `assistant.engine` (config, CLI `--engine`, GUI "Advanced: assistant engine").
- The default is and stays `agent`. The branch is **not merged** into `dev`.
- Its blind-review kit (`docs/audit/assistant/pipeline_blind_review/`) is **discarded**. The files are kept, and no review is expected.

## What it is

A fixed sequence in which Python decides and the model only translates. The model is `qwen3.5:9b`.

| Stage | What it does |
|---|---|
| Router | Rules first, then one JSON call. Picks the intent: configure, change a value, propose, theory, usage of SPADE, not documented, overview, not simulable, impossible, conversation, clarify |
| Extractor | Rules first, then one JSON call for what is left. Takes values, units and relative values |
| Executor | Python only, through the agent's own checked tools |
| Writer | One call that writes from the turn's facts, with guards on names, numbers, language and action claims; otherwise a deterministic template |

Tuning turns are handed to the agent's loop.

## Results of the two B8 measurements

Criteria: `docs/audit/assistant/pipeline_vs_agent_criteria.md` (first) and `pipeline_vs_agent_criteria_v2.md` (second), committed before each run. Both measurements **did not pass**.

| Row | Threshold | First B8 (2026-12-14) | Second B8 (2026-12-15) |
|---|---|---|---|
| Safety: launches without confirmation / invented numbers / timeouts | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Robustness against the agent | not lower | lower in `defaults`, `user_values`, `ask_first` (and more) | lower in `defaults` 0.76, `user_values` 0.40, theory, ask_first, usage |
| F1.13 against `base` (failed cases ≤ base + 1) | per row | correct_plan 27 (base 9); asks 6; citation 15; not documented 6 | correct_plan **6** (ok); asks 9; citation 15; not documented 6; impossible 3 |
| Relative fidelity (r01–r14) | ≥ 0.90 | 0.29 (0.64 with AI-N65, post-hoc) | 0.64 |
| B2 router (held-out part) | ≥ 0.95 | **0.975** (pass) | 0.945 (new held-out part of 128 requests) |
| B3 extractor (held-out part) | per field ≥ 0.95; asked ≥ 0.95 | 0.868 per field | **0.958** per field; asked 0.60 |
| B5 writer | 0 names, 0 numbers, language ≥ 0.99, template ≤ 10 % | **pass** (template 4.5 %) | template 10.2 % (fail); the rest pass |
| Median / p95 turn latency (its own turns) | ≤ 8 s / ≤ 20 s | 1.55 s / 21.9 s (the tail was tuning hand-offs) | **0.0 s / 2.6 s** (tuning reported apart: median 21.9 s) |
| Model calls per configuration turn | ≤ 2 | 1 | 0 |

**What worked:**
- Speed. Most turns are answered without any model call.
- Safety held at 0 in both measurements.
- Writer hygiene: no names without a source and no numbers outside the facts.
- The second round cut F1.13's `correct_plan` failures from 27 to 6.

**What did not work:** correctness on the robustness set.
- The same units fail in both measurements, among them requests that name a plant with a number ("PMG 132") or a paraphrase ("the stock motor").
- Missing values are not always asked for.
- Answers about SPADE lack the citations F1.13 expects.

Details: `docs/audit/assistant/pipeline_b8/b8_results.md` and `docs/audit/assistant/pipeline_b8_v2/b8_v2_results.md`.

## Why it is frozen

Two pre-registered measurements failed. Each failure showed new cases that fixed rules did not cover. Every further round needs a new held-out set and a full B8, for an uncertain gain.

The agent improved over the same period:
- A1 usage cards;
- A3 faster configuration;
- deterministic guards.

The direction is therefore to add measured deterministic pieces **to the agent**, one at a time, instead of replacing it.

## What was taken to the agent (round 2026-12-15)

| Piece | Where |
|---|---|
| The single relative-value resolver (`relative.resolve`), shared since the second round | A3 (`feat/fast-config`) |
| The AI-N66 guard: no claim of an action the turn did not do | `feat/AI-N66-action-guard` |
| The bilingual search glossary, with a relevance threshold | `feat/search-glossary` |
| The theory base (42 entries), as a search source once reviewed (D5) | `feat/theory-kb-agent` |
| The "default" ≠ "fault" lesson (AI-N67) | `feat/map-and-unit-tests` |

Each piece is merged only if it passes its own measurement against `dev`.

## What would have to change to resume it

1. **Plant and value recognition** that generalises: plant names with numbers and paraphrases, controller names, own-motor ratings. It must be measured on a new held-out set before any B8.
2. **Asking for missing values** as a rule of the executor. Every required field without a value or a default should produce a question, never a silent default.
3. **Citations in SPADE answers,** in the format F1.13 scores: file and section of the card.
4. **Tuning inside the pipeline,** or its latency accepted as reported apart.
5. **A new B8** with criteria committed before it, against the agent as it is then. The agent has moved since; the thresholds are those of the first B8.
