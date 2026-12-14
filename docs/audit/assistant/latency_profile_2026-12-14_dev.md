# Latency profile of `dev` before v8 (A2, round of 2026-12-14)

**Baseline for v8**, with R2's profile and requests (`experiments/profile_latency.py`, from `feat/R2-latency-profile`). Options added: `--tag`, browser `--reps`, p95 and browser first text per kind. What is measured does not change. Everything is simulated.

- **Code:** `dev` 43aa4de, with A0: AI-N59, AI-N60 and the findings. The v7 robustness work is not in `dev`; v8 starts from it.
- **Model:** `qwen3.5:9b`, the whole model on the GPU in every unit (0 invalid by AI-N48). One measurement at a time.
- **Backend:** 10 requests × seeds 0–2 = 30 units.
- **Browser:** the same 10 requests × 3 repetitions, typed into the Assistant page.

```
python experiments/profile_latency.py backend --tag 2026-12-14_dev
python experiments/profile_latency.py browser --tag 2026-12-14_dev --reps 3
python experiments/profile_latency.py report  --tag 2026-12-14_dev
```

## Per kind (medians; p95 over the 6 backend units of each kind)

| Kind | Turn (s) | p95 (s) | Model calls | Browser: first text (s) | Browser: end of turn (s) |
|---|---|---|---|---|---|
| theory | 12.41 | 15.02 | 2.5 | 11.61 | 11.73 |
| overview | 7.69 | 7.99 | 2.5 | 8.10 | 8.12 |
| configuration | 12.12 | 21.42 | **5.0** | 16.02 | 16.03 |
| proposal | 12.85 | 13.53 | **4.5** | 13.36 | 13.36 |
| not_documented | 6.08 | 6.38 | 4.5 | 6.46 | 6.68 |
| **all** | **9.90** | **21.00** | **4.0** | **9.49** | **9.60** |

**Share of the turn time** (all units):
- generation (thinking and the answer together): 78 %;
- prompt evaluation: 16 %;
- HTTP: 4 %;
- model load: 1 %;
- tools: 1 %.

The thinking/answer split needs the Qwen tokenizer, which was not run (R2's `_tokens.json` step); it stays as in R2.

**Against R2 (`dev` of 2026-12-10, same requests):** turn median 8.31 → 9.90 s; p95 16.71 → 21.00 s; model calls 3.5 → 4.0; configuration 6.5 → 5.0 calls; browser first text 9.63 → 9.49 s.
- The theory turns make more calls now: 1.0 → 2.5.
- These are reported, not claimed: 3 seeds, and the code changed in between (AI-N57/58, `proposal_fixed_text`).

**First text = end of turn.** The page shows the whole answer at once (no token streaming in `dev`), so the first visible text comes 0.0–0.2 s before the "Answered in" line.

Files: `latency_profile_2026-12-14_dev{,_raw,_browser}.json`.
