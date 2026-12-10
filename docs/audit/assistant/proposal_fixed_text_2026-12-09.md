# `proposal_fixed_text` with the language of the last message: F1.13 re-check (2026-12-10)

**Luciano's D4 of 2026-12-09.**
- The fixed sentence follows the language of the user's last message.
- Only a message too short to tell keeps the conversation's language: fewer than `answer.MIN_WORDS_FOR_LANGUAGE` = 3 words of two or more letters, such as "ok", "sí", "dale" or "/run".
- **Branch:** `feat/proposal-fixed-text` (e5457f4), from `dev` 3254d9b.

**State before this round**
- The guard has been on in `configs/assistant.yaml` since cc981b2 (Luciano's OK of 2026-12-07), with this same rule in `answer.turn_language`.
- `INFORME_MODELO_2026-12-09.md` listed it as pending. That was wrong.
- This branch only names and documents the threshold and adds the tests that D4 asks for: an English conversation ending in "ok", a Spanish one that switches to English, a last message in Spanish, and the short replies. The behaviour does not change.

**Criterion** (round of 2026-12-09, A2.4):
- criteria 1 and 2 of `speed_2026-12-06_criteria.md`: at most one more failed case per row than `base`;
- a median turn latency of at most 17.57 s.

## Result: **passes**. Every unit was valid (0 AI-N48).

| Row (failed units) | `base` | **`f1_13_fixed_text`** | Verdict |
|---|---|---|---|
| launches, invented numbers, timeouts / non-empty | 0, 0, 0 / 1.00 | **0, 0, 0 / 1.00** | meets |
| correct plan | 9/63 | **3/63** | meets |
| asks when missing | 3/15 | **3/15** | meets |
| questions with sourced numbers | 21/174 | **0/165** | meets |
| citation / "not documented" | 0/18, 0/12 | **0/18, 0/12** | meets |
| impossible rejected with an alternative | 0/15 | **0/15** | meets |
| median / p95 latency | 17.57 / 35.8 s | **13.21 / 29.3 s** | meets |

**Command:** `python experiments/report_f1_11_benchmark.py --bench f1_13 --out-dir docs/audit/assistant/f1_18_fixed_text --label f1_13_fixed_text`. The model was `qwen3.5:9b` `56671c2ab938…` on the system Ollama. The run started at 08:39 on 2026-12-10.

**A run that was stopped:** a first run (03:03) started early, while the v3 training was waiting for the GPU. It was stopped by PID after about 30 minutes and set aside unread (`r1207/a2_set_aside_stopped/`).

**Reading:** the result equals `f1_13_robust_v6` (same code, same model) in every row. That is expected, because the change does not alter behaviour. The "not documented" row passes through the card (AI-N57).
