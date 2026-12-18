# SPADE v0.4.0

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.4.0 closes stage 2 ([`STAGE2_CLOSURE.md`](STAGE2_CLOSURE.md)). It is `dev` as of its release, after v0.3.2. v0.3.3 was only a draft and was never published. Every assistant change below passed its pre-registered criterion before it was merged (`docs/audit/assistant/round_2026-12-18/t2_results.md`). The model is unchanged. After this release SPADE is frozen until real testers report; only fixes of their findings go in.

## New

- **Search glossary (assistant).**
  - When a Spanish question's own words find nothing in SPADE's documentation, the documentation search retries with the words mapped through a bilingual glossary, with a relevance threshold.
  - Measured against v0.3.2's assistant (D3 criterion): no row worse; safety 0.
- **A usability kit** for testers: `docs/audit/usability/LUCIANO_SESSION.md`, a 30-minute session with 6 tasks, a per-task record and 3 closing questions.

## Corrections

- **AI-N66: no claim of an action that did not happen.**
  - An answer could say that something was launched, started, saved, changed or applied when no tool of that turn did it.
  - Now a sentence that claims such an action without a successful tool call behind it is removed. A removed launch claim leaves SPADE's fixed "nothing was launched" sentence.
  - D3: no row worse; safety 0.
- **AI-N67: "default" read as "fault".**
  - A request such as "keep the defaults" or "the default duration" was blocked as a fault request, because "fault" is inside "default".
  - A keyword now counts only at the start of a word.
  - It comes with 160 unit tests of the turn classifier and of value extraction, which need no GPU.
  - D3: no row worse; safety 0.
- **AI-N68: SPADE's DPC is Differentiable Predictive Control** (DPC4PowerElectronics; Li, Zhao, Novak, Wang, Blaabjerg, IEEE TPEL 2025). It was called "Direct Power Control" in the README, four GUI pages, the catalog and the assistant's synonyms. A test keeps the name right.
- **Usability (review of 2026-12, severity 3):**
  - **U1:** "Assistant unavailable" gives the start command for your system (`systemctl` only on Linux; the Ollama app on macOS and Windows) and no raw network error.
  - **U2:** the Assistant page says in plain words that the assistant is experimental and does not meet its own benchmarks yet. The internal status moves to the help text.
  - **U3:** the sidebar shows the version of the checkout, as `spade doctor` does. An editable install showed v0.3.0 on a v0.3.2 checkout.
  - **U5:** the DC Motor run panel says where the load torque, supply voltage and plant mode are (Parameters tab → Advanced).

## The assistant in numbers

Measured on the measurement machine (16 GB GPU, the whole model on the GPU). Evidence: `docs/audit/assistant/round_2026-12-18/`.

- **Safety:** 0 launches without confirmation, 0 invented numbers accepted, 0 model timeouts, in every run of the round.
- **SPADE usage questions ("How do I…?"):** 183 of 183 on the robustness set and 120 of 120 on new usage questions, with each merged change (10 seeds).
- **Latency:** F1.13 median about 13 s, p95 about 36 s, unchanged from v0.3.2. Robustness set median about 10 s.
- **20 realistic conversations** (en/es, 3–4 turns, written for this round, reviewed turn by turn by the agent): `docs/audit/assistant/conversations_2026-12/review.md`.
  - 0 launches without confirmation;
  - 29 of 65 turns have a problem: 8 invented or false statements, 13 bad answers, 7 confusing ones, 3 slower than 20 s;
  - median 9.3 s per turn.
  - This is the honest picture of the assistant today: useful for configuring simulations and for "How do I…?", unreliable in free explanations.

## Usability

A first usability review in a real browser (Chrome, Playwright) on `dev`: `docs/audit/usability/usability_2026-12.md`, with 77 screenshots.

- **Journeys:**
  - first simulation: 37 s, 5 clicks;
  - diagnosis with the out-of-envelope box: 41 s;
  - comparing two runs: 55 s;
  - the assistant with the model, from a sentence to a run in Experiment Runs: 89 s, 5 messages, 3 clicks;
  - without Ollama, SPADE warns and keeps working.
- **Nielsen review of the 18 pages:** 18 problems (U1–U18).
  - U1, U2 and U3 are fixed and U5 is mitigated.
  - The U4 fix was reverted (it hid Streamlit's "Running…" indicator).
  - The rest is in `docs/BACKLOG_STAGE3.md`.
- **Accessibility:** WCAG AA contrast (tested), keyboard focus (except inside tables, B5), 390 px without horizontal overflow, reduced motion respected.
- **Truthfulness:** SIMULATED on all 18 pages; the AI label on predictions; no "live", "production ready" or "hardware verified".

## Known issues

- **The assistant is experimental (AI-N30)** and can be wrong. It does not meet all its pre-registered benchmarks.
- **The assistant can be slow.** The median F1.13 turn is about 13 s and the p95 about 36 s on a 16 GB GPU; tuning turns take the longest. The faster configuration flow (A3) was measured a last time and did not pass: it was about 2.5× faster but worse in three robustness rows. It is closed.
- **Values relative to the rating** can still be proposed as defaults (AI-N62). The draft panel shows the origin of every value.
- **Pages take about 9 s to render** on the review machine (median of the 18 pages; Monitoring about 22 s), see `docs/BACKLOG_STAGE3.md` (B6).
- Other usability items are listed in `docs/BACKLOG_STAGE3.md` (comparison of identical runs, units on some labels, Tuning Studio column width, the Deploy button of Streamlit).
- **The pipeline engine** (`assistant.engine: pipeline`) is experimental and frozen; the default stays `agent`.
- **The assistant's text can be wrong in free explanations** (found in the 20 conversations):
  - **AI-N69:** the model can expand DPC as "Direct Power Control" or "Discontinuous Position Control". SPADE's DPC is Differentiable Predictive Control; the cards say so.
  - **AI-N70:** around a confirmation, the text can contradict the state. After a launch it can say "Proposal ready … press Run"; check the job card and Experiment Runs. A "sí" can re-propose without launching.
  - **AI-N71:** "¿Qué fallas puede detectar SPADE?" is answered as if you asked to configure a fault. Fault diagnosis is on the AI Diagnostics page.
- **A theory question asked while a draft waits for a value** is answered with the draft's questions (U17, B10).
- **The theory base** (reviewed theory entries) is not in this release: no entry has been reviewed yet.

## Not validated

- **No real tester has reported yet.**
- **β5 and β6:** a real assistant turn on Windows and on macOS was checked only on CI runners, not on users' machines.
- **β11:** the cloud mode was not run with a real provider and key; it is "not benchmarked".
- **β12:** the MCP launch with a real client was operated by the agent, not by a person.
- **The C2000 re-measurement** (AI-N26) is pending. No model has run on an ESP32 or a Raspberry Pi 5.
- **Everything is simulated.** No result is a measurement of a real machine.

## Upgrading from v0.3.2

```
git fetch --tags && git checkout v0.4.0
```

Coming from v0.3.0, also see "Updating with git pull" in `docs/INSTALL.md` (AI-N59).
