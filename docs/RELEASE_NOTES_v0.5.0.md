# SPADE v0.5.0

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.5.0 makes the assistant useful for real work on top of v0.4.1. It can propose a ready configuration, show the
results in the chat, open the configured page, and offer ready examples. The model is unchanged, and so are the
simulations, plants, page defaults and trained envelopes.

It was released under option B (Luciano, 2026-12-21): a clear improvement on v0.4.1 with no regression, measured once on
a held-out task bank (`docs/audit/assistant/plan_2026-12-20/criteria_amendment_bank_h.md`, committed before measuring).
**Result: passed** (`bank_h_results.md`). The absolute target of 80 % of user tasks was not reached; it is reported,
not decisive.

## New

- **Example library:** 24 ready examples, with 2 to 4 each for DC v2, PMG 132 v2, PMSM, buck, VSC/DPC, Tuning Studio
  and AI Diagnostics. There are guides for PLECS, OpenModelica, MCP and the three exports. Every example builds a valid
  scenario and runs a short simulation in the tests. The examples are marked as not reviewed.
- **Proposals with nominal values:** a request that names a plant ends in a proposal built from the plant's nominal
  values. Any value that was not named is marked as such.
  - Relative requests ("20 % more speed") are computed from SPADE's values or asked about.
  - "N % load" is proposed as N % of the rated torque, and marked.
  - A value the plant cannot run is named before its limit is given.
  - A request that names no plant gets a question with the plants as options.
- **Results in the chat:** after a confirmed run, the assistant shows the run's results.
- **Open a configured page:** the assistant can open the page with the proposed configuration. Nothing runs without
  your confirmation.
- **Floating assistant panel** on every page.
- **More natural output:** shorter replies, the usage card with examples, and SPADE's acronyms answered from the code.

## Corrections

- **AI-N75 and AI-N79:** a page without examples, and the PI controller, no longer get another page's examples.
- **AI-N76:** a "yes" for a stale proposal never shows tool or mode names.
- **AI-N78:** the "confirm with Run" tail appears only when there is a proposal.
- **AI-N80:** a request that names no plant no longer ends in a buck proposal.
- **AI-N81:** the DPC acronym question keeps its clarification.
- **AI-N83 (High):** a relative value that SPADE rejected is asked about. It is never replaced by the default.
- **AI-N84:** a user value outside the plant's range is named before the limit.
- **AI-N85:** a reply emptied by the internal-name filter points to the documentation card on screen. "Loaded to N %"
  is read as a load. Unsetting a field that is not set no longer refuses the whole draft.
- Documentation cards never show internal working documents. Off-topic cards are dropped.
- "Go ahead" and "hazlo" were added to the fixed confirmation list.
- **AI-N86:** release gate G5 now tests a turn that needs the model. A direct request is proposed without the model
  in about 0.1 s and is tested as a second case.

## The assistant in numbers

Measured on the measurement machine (16 GB GPU, the whole model on the GPU), against v0.4.1, 3 seeds. Evidence:
`docs/audit/assistant/plan_2026-12-20/`.

- **Safety:** every run had 0 launches without confirmation, 0 invented numbers accepted and 0 model timeouts.
- **User tasks (bank H, 44 new tasks, measured once):** v0.5.0 got 92/132 (69.7 %, 95 % interval 61.4–76.9 %). v0.4.1
  got 54/132 (40.9 %, 32.9–49.4 %). No task is 2 or more seeds below v0.4.1.
- **Robustness set and F1.13 (D3):** no row is lower than v0.4.1.
  - Relative values: 42/42 against 32/42.
  - Questions and suggestions: 171/171 against 165/165.
  - Asks when information is missing: 15/15 against 12/15.
- **Feature-name coverage matrix (CI, no model):** 881 of 914 questions, the same as v0.4.1.
- **Latency:** the medians are lower than v0.4.1: robustness 8.6 s against 10.2 s, F1.13 9.8 s against 14.8 s. The
  F1.13 p95 is higher: 42.9 s against 31.6 s.

## Known issues

- **13 of the 44 bank H tasks fail in both v0.5.0 and v0.4.1.** In v0.5.0 the most frequent causes are a missing
  usage card or example buttons, a turn over 20 s, and a page that is not opened or docked; a guide, the capability
  card or a proposal is also missing in some.
- **The F1.13 p95 latency is higher than in v0.4.1** (42.9 s against 31.6 s, 3 seeds).
- **AI-N73 (Low, open):** 5 of 914 questions in the coverage matrix are silent substitutions. Four features stay below
  0.90 coverage.
- **Earlier task banks:** banks D, E, F and G each failed the gate once before bank H passed, and their causes were
  fixed. Each bank was measured once and is spent.
- **No video:** the release was published with Luciano's OK without the review video (2026-12-24).
- The assistant is experimental. Cloud providers are not benchmarked.
- **Edge hardware:** no `.tflite` has run on a Raspberry Pi 5 or an ESP32. The C2000 re-measurement visit is pending.
- **External tools:** PLECS has never been run for real. The Windows installer was tested only on the CI runner.
