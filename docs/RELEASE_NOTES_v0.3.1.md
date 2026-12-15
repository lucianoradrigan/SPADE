# SPADE v0.3.1

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.3.1 is `dev` as of its release, after v0.3.0 (which closed stage 1). The assistant's version 8 (branch
`feat/assistant-v8`) is **not** part of it.

## New

- **Animated assistant avatar** from Luciano's drawing (`figure.svg`, built by `scripts/build_avatar_svg.py`):
  - it greets when the page opens, blinks at rest, and talks once after each answer;
  - while the agent works, it looks up, ponders, and shows a thought bubble and **"Thinking… N s"**, so you see that an answer is coming;
  - `prefers-reduced-motion` stops the motion but keeps the counter;
  - G5 checks all of this in a real browser turn (`docs/audit/assistant/avatar_2026-12-07.md`).
- **The answer is shown at once** (no word-by-word animation, which added 2–5 s); measured in `docs/audit/assistant/speed_2026-12-06.md`.
- **A fixed sentence ends a proposal** (`proposal_fixed_text`): when the assistant proposes experiments, the text is SPADE's own sentence ("Proposal ready: the card and the draft panel show every value and where it comes from…"), not the model's summary, which could restate values wrongly. It follows the language of your last message; a message under 3 words ("ok", "sí") keeps the conversation's language. F1.13 re-check passes (`docs/audit/assistant/proposal_fixed_text_2026-12-09.md`).

## Assistant robustness (AI-N55 v5 and v6, AI-N56): merged as declared exceptions

Luciano merged these into `dev` on 2026-12-08 (v5) and 2026-12-09 (v6) **as exceptions to their pre-registered
criteria**. Their verdict stays **FAIL**; it is not changed by this release.

- **What they add:** the assistant explains how SPADE works from its catalog; it answers general theory questions, labelled as general background; it explains why a request cannot be simulated and names the closest plants SPADE has; it does not propose with a default in place of a value you gave; one reply language per conversation (AI-N56).
- **What they did not reach** (v6, `docs/audit/assistant/ai_n55_robustness_results_v6.md`): new theory questions 0.83 and SPADE-usage questions 0.86, below their thresholds. "How do I…?" questions in particular are often answered as theory.
- **What held:** 0 unconfirmed launches and 0 invented numbers in every run; no row worse than before; defaults 0.76 → 0.98 and your own values 0.70 → 1.00.

## Corrections

- **AI-N59 — a leftover `viz/pages/__pycache__/` after `git pull` from v0.3.0** made `/assistant`, opened as the first URL, show "Page not found" with the chat inert.
  - `spade gui` now detects the leftover folder and prints the command to remove it (Linux/macOS and Windows). SPADE does not delete it for you.
  - `docs/INSTALL.md` has a new section, "Updating with git pull".
- **AI-N60 — G5's avatar test** could record a turn as ending in "thinking" although the avatar had returned to rest. The test now reads the end of the turn from the latest pass (test only).
- **AI-N57 — the "not documented" check** missed common wordings ("SPADE does not document …"). One wider pattern (`guardrails.NOT_DOCUMENTED_RE`) is now shared by the assistant and the scoring.
- **AI-N58 — the "asks the user" check** required a question mark. A request in the imperative ("Indica el par de carga") now counts as asking, for new measurements; earlier verdicts are unchanged.
- **Direct page URLs.** A page opened by its URL right after the server started (for example `http://localhost:8501/assistant`) showed Streamlit's flat list of files and a narrow layout until another page was clicked.
  - **Cause:** Streamlit treats a folder named `pages/` next to `app.py` as its old multipage mode until `st.navigation` is first called.
  - **Fix:** the page scripts moved from `src/driveflow/viz/pages/` to `src/driveflow/viz/app_pages/`, and each URL is fixed explicitly (`url_path`). **URLs do not change.**
  - **Tests:** a browser test opens each of the 18 pages as the first URL of its own fresh server (`tests/browser/test_gui_cross_os.py`); `tests/test_app_pages_folder.py` checks that no page script returns to `pages/`.
  - **For anyone who edits the code:** the file paths are new (`app_pages/<page>.py`).
- **Leftover Streamlit servers after the browser tests.** Each test server now runs in its own process group (Windows: a new process group, stopped with `taskkill /T`), and the whole group is stopped.

## Upgrading from v0.3.0

```
git fetch --tags && git checkout v0.3.1
```

If `spade gui` prints a warning about `src/driveflow/viz/pages/`, remove that folder with the command it shows, then start `spade gui` again (see "Updating with git pull" in `docs/INSTALL.md`).

## Not in this release

- The assistant's version 8 (usage cards for "How do I…?", explanations with sources and a name check, fewer model calls): branch `feat/assistant-v8`, under measurement and a blind review.
- β5 (Windows) and β6 (macOS) on users' machines are still pending; Windows and macOS are validated on CI runners.
