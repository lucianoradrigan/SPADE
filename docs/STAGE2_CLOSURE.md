# SPADE stage 2: closure (v0.4.0)

Written 2026-12-18 (round "closing stage 2", task T5.3). Decisions D1–D6 of Luciano Radrigan, 2026-12-18. **Everything SPADE produces is simulated.**

`v0.4.0` closes stage 2. Stage 1 closed with `v0.3.0` ([`STAGE1_CLOSURE.md`](STAGE1_CLOSURE.md)). Stage 2 had one aim: make the experimental assistant ("PhD. Radrigan", `qwen3.5:9b` through Ollama) more useful and more robust without giving up safety, and make the interface easier to use. This page says:
- what was achieved;
- what was tried and discarded, with its evidence;
- what remains;
- the proposed list for stage 3.

After `v0.4.0`, SPADE is frozen until real testers report (D6). Only fixes of their findings go in.

## 1. Releases of stage 2

| Version | Date | Content |
|---|---|---|
| `v0.3.1` | 2026-12-15 | Animated avatar; the answer shown at once; fixed proposal sentence; robustness v5/v6 merged as declared exceptions; AI-N57–AI-N60; direct page URLs |
| `v0.3.2` | 2026-12-17 | Usage cards for "How do I…?" (A1); no internal tool names in answers (A2, AI-N63); measurement instruments AI-N64, AI-N65 |
| `v0.4.0` | 2026-12-18 | AI-N66 action guard, search glossary, AI-N67 with 160 unit tests, AI-N68 (DPC name), usability fixes U1–U3 and U5; closes stage 2 ([`RELEASE_NOTES_v0.4.0.md`](RELEASE_NOTES_v0.4.0.md)) |

## 2. Achievements

- **The assistant is more useful on SPADE itself.**
  - "How do I…?" questions get a usage card built from SPADE's own pages and code (A1, v0.3.2): `spade_usage` 0.63 → 1.00.
  - No internal tool names in answers (A2).
  - Spanish searches retry through a bilingual glossary (v0.4.0).
- **The assistant is more truthful.**
  - It cannot claim an action that no tool did (AI-N66).
  - "Default" is no longer read as "fault" (AI-N67).
  - SPADE's DPC is named correctly in every SPADE text (AI-N68).
  - It has an animated avatar that shows when it is thinking (v0.3.1).
- **Measurement that can be trusted.**
  - Measurement outputs are outside the assistant's search (AI-N64).
  - Conversations without a model call count (AI-N65).
  - Every change has pre-registered criteria.
  - 160 GPU-free unit tests of the turn classifier and value extraction.
- **A comparison criterion that resists noise** (D3, 2026-12-18).
  - 3 seeds first; a row where the candidate is lower is completed to 10 seeds in both arms; a row is worse only if the 95 % Wilson intervals do not overlap; safety is absolute.
  - Tool: `experiments/d3_compare.py`.
  - It replaced single-run comparisons. In round 2026-12-15, those had rejected three changes (AI-N66, the glossary, AI-N67) on what looks like single-run noise. Re-measured with D3, all three passed and were merged (`docs/audit/assistant/round_2026-12-18/t2_results.md`).
- **Safety held in every measured run of the stage:** 0 launches without confirmation, 0 invented numbers accepted, 0 model timeouts.
- **Usability:** a first review in a real browser (`docs/audit/usability/usability_2026-12.md`).
  - It covers 8 journeys, a Nielsen review of the 18 pages, accessibility and truthfulness.
  - The small severity-3 fixes are merged.
  - There is a 30-minute session sheet for testers (`LUCIANO_SESSION.md`).

## 3. What was discarded, with evidence

| What | Verdict | Evidence |
|---|---|---|
| **Retraining the model** (LoRA v3 on platform trajectories, A4) | Did not pass, 2026-12-10: precision +0.011 recall only; F1.13 plan 12/63; robustness `ask_first` 1.00 → 0.94, `user_values` 0.73. The default model does not change. **No more retraining** (round rules) | `docs/audit/assistant/platform_retrain_v3_results.{md,json}` on branch `feat/platform-retrain-v3` |
| **Another model** (`gemma4:12b` against `qwen3.5:9b`) | `qwen3.5:9b` stays, 2026-12-09: gemma fails safety (`ask_first` 0.85), quality (mean of the rows 0.824 vs 0.912) and speed (median 15.1 s vs 11.4 s) | `docs/audit/assistant/model_selection_2026-12-08_results.{md,json}` on branch `exp/model-selection-2026-12-08` |
| **The pipeline engine** (Python decides, the model only translates) | Frozen, 2026-12-15, after two B8 measurements that did not pass (robustness below the agent in `defaults`, `user_values`, theory, `ask_first`). The default engine stays `agent` | `docs/assistant/PIPELINE_STATUS.md` on branch `feat/assistant-pipeline` |
| **Assistant version 8** | Not merged (not part of v0.3.1) | branch `feat/assistant-v8` |
| **The blind-review kits** (pipeline, v8) | Discarded; files kept | `docs/audit/assistant/pipeline_blind_review/` on the pipeline branch |
| **A3, the faster configuration flow** (prefill, fewer model calls) | Closed for good, 2026-12-18, after its last measurement. It was about 2.5× faster (F1.13 median 5.3 s against 13.3 s; 2 model calls per configuration turn against 5), but 3 robustness rows were worse at 10 seeds: `defaults` 85.7 % vs 95.2 %, `not_documented_new` 91.7 % vs 100 %, `language` 99.3 % vs 100 % | `docs/audit/assistant/round_2026-12-18/t2_results.md`; branch `feat/fast-config` |
| **Streamlit's `toolbarMode minimal`** (to hide "Deploy") | Reverted: it also hid the "Running…" indicator (0 of 40 samples vs 37 of 40) | `docs/audit/usability/usability_2026-12.md` (U4) |

## 4. What remains

- **The assistant, measured on v0.4.0's code:**
  - safety 0 / 0 / 0;
  - F1.13 median 13.3 s, p95 36 s;
  - in 20 realistic conversations, 29 of 65 turns have a problem (8 invented, 13 bad answers, 7 confusing, 3 slow), with 0 launches without confirmation (`docs/audit/assistant/conversations_2026-12/review.md`).
  - Free explanations are the weak point. Configuration and usage questions work.
- **Open findings from this close:**
  - AI-N69 (wrong DPC expansion in the model's text);
  - AI-N70 (the text around a confirmation contradicts the state);
  - AI-N71 ("which faults can SPADE detect" blocked as not simulable).
- **The assistant is experimental (AI-N30).** It still does not meet all its own pre-registered benchmarks.
- **Not validated by people:** no real tester has reported yet; β5 (Windows) and β6 (macOS) only on CI runners; β11 (cloud with a real key) not executed; β12 only agent-operated.
- **Hardware:** the C2000 re-measurement (AI-N26) is still pending; no model has run on an ESP32 or a Raspberry Pi 5.
- **Theory base:** not in v0.4.0. None of the 10 entries of `REVIEW_10.md` (branch `feat/theory-kb-agent`) has been marked reviewed by Luciano (D2).
- **Everything is simulated.**

Open findings: [`AI_TECHNICAL_AUDIT.md`](AI_TECHNICAL_AUDIT.md), [`SIMULATION_STABILITY_REPORT.md`](SIMULATION_STABILITY_REPORT.md). Next free IDs: S-26 and AI-N72.

## 5. Stage 3 list (proposed)

1. **Real testers first (D6):** β5 (Windows) and β6 (macOS) on real machines, β11 with a real key, β12 by a person, and the `LUCIANO_SESSION.md` sessions. Only fixes of their findings until they report.
2. **The assistant's free text:** AI-N69, AI-N70, AI-N71, U17 and U18. Each is measured with the D3 criterion, with the 20 conversations kept as a reserved bank.
3. **Usability backlog B1–B11:** the load torque next to the setpoint, step-response metrics, the comparison of runs, and faster page renders.
4. **The theory base,** with the entries Luciano marks as reviewed.
5. **Hardware and models:** the C2000 re-measurement visit (AI-N26), the ESP32 round (AI-N28, AI-N29, AI-N36), and the induction motor.

Usability items: [`BACKLOG_STAGE3.md`](BACKLOG_STAGE3.md).
