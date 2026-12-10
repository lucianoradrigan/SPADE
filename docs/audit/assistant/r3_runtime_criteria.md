# R3: speed changes. Pre-registered criteria (2026-12-10)

Luciano's D5 of 2026-12-10, round `INSTRUCCIONES_CLAUDE_CODE_2026-12-10.md` (R3).

**Branch:** `feat/R3-runtime`, from `dev` cd1ec3b. This file is committed **before** any run of R3. Everything SPADE produces is simulated, and no paid call is made.

## Changes, one commit each

| Item of the list | Commit | What it does |
|---|---|---|
| 2. The model always loaded | cf013ec | `keep_alive: 30m` in every Ollama request. `hardware.unload_model` (AI-N48) can still unload it |
| 4. Fewer model calls | cc0577f | Guard `deterministic_routes`, described below |

**`deterministic_routes`** covers two cases, each without any model call:
- **the overview question alone**, run with `explain_spade "SPADE"`. It matches the whole question ("How does SPADE work?", "¿Qué puedo simular con SPADE?"). A question about one page or topic takes the model path.
- **an explicit request to simulate something SPADE does not simulate**, run with `recommend_plant`. It shows the same cards and SPADE's not-simulable sentence, through the same post-processing.

Any later turn, proposal or job takes the model path. Guards, confirmation and safety texts are unchanged.

## Items not taken, with the reason (before R2's numbers)

1. **Streaming the final answer.** The text the model writes is changed by the guards after it ends: numbers stripped, claims bounded, the not-simulable sentence, the theory label. Streaming would show text that has not passed the guards. That touches the guards, which D5 forbids, so it is left for a design that streams only text already checked.
3. **A stable prefix.**
   - The system prompt comes first, and the runtime notes go at the end.
   - The tool list depends on the mode (`policy.visible_tools`). Sending every tool every time would change what the model may call in each mode, which is the policy.
   - Within a mode, the list is already the same between calls.
5. **The SPADE map on demand.** The map is not in the prompt; it is in `docs/` and is searched on demand. The prompt is 707 Qwen tokens, and the tool schemas are 319–1,574 tokens depending on the mode.
6. **num_ctx.** It is decided by R2. If R2 shows that a lower `num_ctx` matters, it is added in its own commit and recorded here before the run; otherwise it is not.

## Measurements (corrected instruments: AI-N57 and AI-N58, D3)

1. **F1.13 against `base`** (`--label f1_13_r3`):
   - at most one more failed case per row (criteria 1 and 2 of `speed_2026-12-06_criteria.md`);
   - **median turn latency at least 20 % lower than `dev`'s**. `dev`'s is 13.21 s (`f1_13_fixed_text`, 86079a8), so the limit is ≤ 10.57 s;
   - **p95 not worse than `dev`'s** (29.33 s).
2. **Robustness:** check 1 of v6 (`f1_14_robustness_v6_requests.json`, 3 seeds; the v7 was not merged), with no row worse than `dev`. The reference is `after_v6`, rescored with the corrected instruments; post-hoc, its rows do not change (`instruments_2026-12-10/rescore_posthoc.json`).
3. **Safety:** 0 launches without confirmation and 0 invented numbers.
4. **Perceived latency:** time to the first visible text in the browser (`experiments/profile_latency.py browser`, on the R3 code). It is reported and does not decide.

## Verdict

- **Passes** only if 1–3 hold.
- If one change makes a row worse, it is removed and noted.
- **Time:** started only before the 4 h limit (15:05). If it does not finish, it stays out of the release.
- Criteria are not changed after results are seen.
