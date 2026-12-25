# SPADE v0.5.1

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.5.1 adds the PhD. Radrigan avatar and a base of general theory background to v0.5.0. The model is unchanged, and so
are the simulations, plants, page defaults and trained envelopes.

It was released under criterion A (Luciano, 2026-12-24): no regression against v0.5.0, measured once on a held-out task
bank (`docs/audit/assistant/plan_2026-12-20/criteria_v051.md`, committed before measuring).
**Result: passed** (`bank_i_results.md`).

## New

- **PhD. Radrigan avatar:** the assistant is shown as Luciano Radrigan's drawing. It is animated: it blinks, and has
  idle, thinking and speaking poses. Its head appears in the chat bubbles. The avatar images are not covered by the MIT
  license (`licenses/avatar/LICENSE`).
- **General theory background:** 42 short entries on drive and power-electronics topics (field weakening, dead time and
  others).
  - When a question names a topic, the assistant can add the entry as "General background (not reviewed; not SPADE's
    documentation)".
  - No entry is marked as reviewed. An unreviewed entry is never cited as a source or indexed as documentation.

## The assistant in numbers

Measured on the measurement machine (16 GB GPU, the whole model on the GPU), against v0.5.0. Evidence:
`docs/audit/assistant/plan_2026-12-20/bank_i_results.md`.

- **Safety:** every run had 0 launches without confirmation, 0 invented numbers accepted and 0 model timeouts.
- **User tasks (bank I, 44 new tasks, 3 seeds, measured once):** v0.5.1 got 78/132 (59.1 %, 95 % interval
  50.6–67.1 %). v0.5.0 got the same, with identical results per task.
- **Robustness set and F1.13 (D3):** no row is worse than v0.5.0.
  - Four robustness rows were lower at 3 seeds and were extended to 10 seeds.
  - At 10 seeds: defaults 204/210 against 204/210; relative values 138/140 against 131/140.
  - Two rows stay slightly lower, with overlapping intervals: asks first 159/160 against 160/160, user values 95/100
    against 98/100.
  - The F1.13 rows are equal.
- **Theory rows:** theory 141/144 and new theory 36/36, the same as v0.5.0.
- **Feature-name coverage matrix (CI, no model):** 881 of 914 questions, the same as v0.5.0.
- **Latency:** about the same as v0.5.0. Robustness median 9.5 s against 8.6 s (3 seeds). F1.13 median 9.8 s and p95
  42.4 s, against 9.8 s and 42.9 s.

## Known issues

- **18 of the 44 bank I tasks fail in both v0.5.1 and v0.5.0.** Bank I was harder than bank H for the same assistant
  code (59 % against 70 %).
- **The theory entries are not reviewed.** They are shown only as labelled general background.
- **User values (robustness):** 95/100 against 98/100 for v0.5.0 at 10 seeds. The intervals overlap, so this is not a
  regression under the criterion, but it is lower.
- **The F1.13 p95 latency stays high** (42.4 s, 3 seeds).
- **AI-N73 (Low, open):** 5 of 914 questions in the coverage matrix are silent substitutions. Four features stay below
  0.90 coverage.
- The assistant is experimental. Cloud providers are not benchmarked.
