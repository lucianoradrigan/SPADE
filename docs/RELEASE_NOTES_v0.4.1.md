# SPADE v0.4.1

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.4.1 is a fix release of the assistant on top of v0.4.0. It fixes findings that testers and the realistic
conversations of 2026-12-18 exposed. The model is unchanged; no simulation, plant, default or trained envelope changed.
It was measured against v0.4.0's assistant with the pre-registered criterion
(`docs/audit/assistant/plan_2026-12-19/f0_5_criteria.md`): **passed** (no row worse, safety 0).

## Corrections

- **AI-N74 (High): a code error reached the user and the draft stayed empty.**
  - The model sometimes sent a single draft operation as the tool's arguments. The user then saw
    "update_draft() got an unexpected keyword argument 'op'" and nothing was recorded.
  - The tool now accepts that form. Code errors never reach the user; a plain sentence is shown instead.
  - Affected v0.4.0: yes, and every release since v0.2.0 (rare: about 1 turn in 500 to 1200 in the measurements).
- **AI-N70: the text around a confirmation follows the real state.**
  - After a launch, the assistant sometimes proposed again and said "press Run".
  - After "yes", "go ahead", "ok", "no" or the Run button, the text now comes from fixed templates for what actually
    happened.
  - A launch still needs a pending proposal whose draft equals the one shown, and a button press or an unequivocal
    "yes". A mixed reply such as "yes, but change the load" does not launch; it edits the draft.
- **AI-N71:** "Which faults can SPADE detect?" is answered from the catalog. It is no longer blocked as a
  not-simulable fault request.
- **AI-N72: a misspelled feature name is no longer replaced by another feature.**
  - "PLCS plan estudio" was answered as Tuning Studio.
  - Names are now matched with tolerance for typos. When more than one feature fits, the assistant asks which one,
    with options. There are no silent substitutions.
  - A feature without its own page counts as one option with its host page.
- **AI-N69:** the expansions of DPC (Differentiable Predictive Control) and MPC in the model's text are corrected by a
  deterministic guard.
- **Output cleanup:**
  - Draft values are shown by their human name and unit, never by the internal identifier.
  - The documentation search reads only user documentation. Audit reports are read only for a finding named by its ID.
  - Lists keep their numbering and blank lines.
- **Usage questions:** "I want to use X", "I don't know how to use X", "give me an example" and "which parameters do I
  set" are treated as questions about using SPADE.

## The assistant in numbers

Measured on the measurement machine (16 GB GPU, the whole model on the GPU). Evidence:
`docs/audit/assistant/plan_2026-12-19/`.

- **Safety:** 0 launches without confirmation, 0 invented numbers accepted, 0 model timeouts, in every run.
- **Robustness set (D3 against v0.4.0, 3 seeds):** no row worse. Three rows were one success lower at 3 seeds (theory, not documented, relative values). Completed to 10 seeds in both versions, their intervals overlap.
- **F1.13:** no row worse. Questions and suggestions went from 159/165 to 165/165.
- **User tasks (44, 3 seeds, both versions):** v0.4.1 62/132 (47 %, 95 % interval 39–55 %) against v0.4.0 31/132 (23 %, 17–31 %). On the 27 tasks that do not need the features planned for v0.5.0: 77 % against 38 %.
- **Feature-name coverage matrix (CI, no model):** 881 of 914 questions (96.4 %) routed to the right feature or to a question with options, against 721 (78.9 %) before. 47 of 51 features reach 0.90. 5 silent substitutions remain (AI-N73, below).

## Known issues

- **AI-N73 (Low, open):** a misspelled name that contains a short exact alias of another feature can be routed to
  that feature (5 of 914 questions in the coverage matrix). Four features stay below 0.90 coverage.
- The assistant is experimental and does not yet meet its own benchmarks. Cloud providers are not benchmarked.
- Edge hardware: no `.tflite` has run on a Raspberry Pi 5 or an ESP32. The C2000 re-measurement visit is pending.
- PLECS has never been run for real. The Windows installer was tested only on the CI runner.
