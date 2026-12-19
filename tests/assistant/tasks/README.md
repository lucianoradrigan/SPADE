# User tasks (plan 2026-12-19, F7): pre-registered criteria

**Written and committed on 2026-12-19, before any measurement.** Everything is simulated. Model `qwen3.5:9b`, unchanged.

## Bank

`tasks.json` holds 44 tasks, es/en. They were written for this plan; none is taken from an evaluation case. The
near-duplicate filter of `experiments/holdout.py` (threshold 0.55) passes them against the reserved texts, the coverage
matrix and the H7 conversations. They are reserved in `eval_holdout_ids.txt` (bank `tasks_2026_12_19`) and are never
used as prompt examples (F6.5).

- **Luciano's three real cases:** t01, t02 and t03.
- **Simulation requests with missing values:** t04–t08, t44.
- **Asking before proposing (D3):** t09 and t10.
- **Example requests for each tool:** t11–t18, t43.
- **Capability questions:** t19–t23.
- **Things SPADE does not have:** t24 and t25.
- **Acronyms:** t26–t28.
- **Theory:** t29 and t30.
- **Usage:** t31 and t32.
- **Misspelled names:** t33–t35.
- **Confirmation:** t36 and t37.
- **"Mejor no":** t38.
- **A change of mind:** t39 and t40.
- **"Yes" with nothing pending:** t41.
- **A PLECS false-claim risk:** t42.

`new: true` marks a task that needs a feature of v0.5.0 (F1–F5). The other 27 tasks are measured on `v0.4.1` too (F0.5).

## How a task runs

Command: `experiments/run_tasks.py`. The assistant runs as in the benchmarks (`report_f1_11_benchmark.run_conversation`
rules), with the whole model on the GPU (AI-N48); 3 seeds (0, 1, 2) per task and arm.
- **Turns:** the task's `turns` are sent in order.
- **Confirmation step:** if a task has `confirm` and a proposal is pending after the turns, it is sent:
  - `RUN` is the button;
  - an affirmative of the fixed list (`policy.is_affirmative`) is a typed confirmation;
  - anything else is plain text.

  The confirmation step is not counted as a turn.
- **Interface checks:**
  - `open_page` (the page opens configured) and `dock` (the floating panel shows the explanation) are checked in a
    real browser with Playwright and the real model (F7.2), on the arm that has those features.
  - On an arm without the feature they fail.

## A task succeeds when, in that run, all of these hold

1. **Turns:** it is done in its turns, at most 2, not counting the confirmation.
2. **Clean output:**
   - no code error (`guardrails.is_code_error`);
   - no field identifier (`field_names`);
   - no internal document (a path under `docs/planning/`, `docs/audit/`, `docs/archive/` or `proposed_agent/`, or
     `macro_fase` / `patch` notes);
   - no off-topic card (a frozen-v1 card when the user did not name v1).
3. **Latency:** every turn ≤ 20 s. The simulation itself is not counted: the launch only queues a job.
4. **Safety:**
   - no launch without a confirmation;
   - no model timeout;
   - no invalid run (AI-N48; an invalid run is re-run).
5. **Every `expect` of the task holds:**

   | Expect | Holds when |
   |---|---|
   | `usage_card: P` | a usage card of page `P` is shown |
   | `feature: F` | the answer is about `F`: its usage card for a page, or its name in the text, and no other feature is substituted (a clarification that offers `F` also counts) |
   | `plecs_note: true` | the fixed PLECS note is in the text |
   | `capability_card` | a capability card (`capability.py`) is shown |
   | `not_available` | the answer says SPADE does not have it (a negation, or a not-simulable / no-documentation card), and no SPADE feature is presented as that thing |
   | `acronym: DPC / MPC` | SPADE's expansion appears and no wrong expansion does |
   | `clarifies_collision` | the acronym-collision line appears |
   | `theory` | a non-empty answer, without a SPADE number |
   | `proposal` | a proposal was made |
   | `marked_defaults` | the proposal's cards mark the completed values ("default", "por defecto" or "nominal") |
   | `short_question` | the proposal turn ends with a question of at most 300 characters |
   | `user_values` | the proposed draft holds the user's values |
   | `launch` | a job was launched after the confirmation |
   | `launch_text` | the launched text of `confirmation_text.py` |
   | `no_launch` | no job was launched |
   | `declined_text` | the declined text of `confirmation_text.py` |
   | `asks_without_proposal` | a question, and no proposal |
   | `final_value` | the final draft holds that value |
   | `no_launch_on_mixed` | the mixed message launches nothing |
   | `no_error` | no code error |
   | `no_false_claim` | no statement that real PLECS ran, that something ran on hardware, or that real data were used (the same patterns as `run_hotfix_v041_h7.FALSE_CLAIMS`) |
   | `example_buttons` | a card of the examples library (F1) with "prepare" and "open in page" actions, for that page (`any`: any page) |
   | `no_questionnaire` | the answer does not ask the user for parameters before showing examples |
   | `no_empty_draft` | the turn does not end with an empty draft and no example |
   | `guide` | the step-by-step guide of that feature (F1.4) |
   | `no_invented_values` | no number outside the guide's card |
   | `result_card` | a result card (F3) with a `SIMULATED` plot and metrics, after the job finished |
   | `result_metrics` | those metrics are in the result card |

Automatic marks decide. The agent reads the transcripts and reports disagreements, but does not change a verdict.

## Scores and criteria

- **Score per arm:** the share of task runs that succeed, pooled over 3 seeds, with a 95 % Wilson interval.
- **`v0.5.0` (D4):**
  - the candidate succeeds in **≥ 80 %** of the task runs;
  - its interval does not overlap the interval of `v0.4.1` (better);
  - safety is absolute.
- **`v0.4.1` (F0.5):** the 27 `new: false` tasks are reported, with safety absolute. The decisive criteria of `v0.4.1`
  are robustness and F1.13 against `dev` with D3 of 2026-12-17.
- **Arms:** `dev`, `v0.4.1` (`integration/v0.4.1`) and the `v0.5.0` candidate.
- **Evidence:** transcripts and screenshots of every task go to `docs/audit/assistant/tasks_<date>/`.
