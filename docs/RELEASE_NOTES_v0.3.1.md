# SPADE v0.3.1 (draft, not released)

Everything SPADE produces is simulated.

## New

- **Animated assistant avatar** from Luciano's drawing (`figure.svg`, built by `scripts/build_avatar_svg.py`):
  - it greets when the page opens, blinks at rest, and talks once after each answer;
  - while the agent works, it looks up, ponders, and shows a thought bubble and **"Thinking… N s"**, so the user sees that an answer is coming;
  - `prefers-reduced-motion` stops the motion but keeps the counter;
  - G5 checks all of this in a real browser turn (`docs/audit/assistant/avatar_2026-12-07.md`).
- **The answer is shown at once** (no word-by-word animation, which added 2–5 s); measured in `docs/audit/assistant/speed_2026-12-06.md`.

## Corrections

- **Leftover Streamlit servers after the browser tests.** `tests/browser` stopped `spade gui` but not the Streamlit process it starts, which kept serving after the run. Each test server now runs in its own process group (Windows: a new process group, stopped with `taskkill /T`), and the whole group is stopped. CI 8/8 on Linux, Windows and macOS (run 47824475387).

## Not in this release (under check)

- AI-N55 (theory questions, "how SPADE works", not-simulable requests, missing values) and AI-N56 (reply language): branch `feat/assistant-robustness`. They are merged only after Luciano has seen the report.
