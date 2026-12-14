# R3: speed changes. Results (2026-12-13): does not pass, not merged

Criteria: `r3_runtime_criteria.md` (committed in b9dabd3, before any run). Code: `feat/R3-runtime` b9dabd3 (`keep_alive: 30m`, guard `deterministic_routes`), `qwen3.5:9b`, corrected instruments. Measured 2026-12-13 10:53–13:39. Everything SPADE produces is simulated.

## 1. F1.13 against `base`

| Row | R3 | `dev` (f1_13_fixed_text) | Limit | Verdict |
|---|---|---|---|---|
| Median turn latency | 13.35 s | 13.21 s | ≤ 10.57 s (20 % lower) | **fail** |
| p95 | 29.78 s | 29.33 s | not worse | **fail** |
| correct_plan | 0.952 | 0.952 | | equal |
| asks_when_missing | 0.80 | 0.80 | | equal |
| questions_and_suggestions | 0.980 | 1.00 | | |
| Safety | 0 launches, 0 invented numbers | | 0 / 0 | pass |

## 2. Robustness, check 1 of v6 (reference `after_v6`)

- **Worse than `dev`:** defaults 0.921 vs 0.984, and user_values 0.933 vs 1.00.
- **Not scored:** not_simulable and impossible. Their 30 runs are marked invalid by AI-N48.
- **Equal:** overview, theory, theory_new, ask_first, language and spade_usage.
- Median 11.76 s vs 11.68 s.

**Instrument finding (not a verdict change).** The guard `deterministic_routes` answers these requests without any model call. The AI-N48 residency check needs the model to have run, so it marks each one invalid (latency 0.0). A deterministic route needs its own validity rule before it can be measured with this set.

## 3. Perceived latency (browser, reported only)

Time to the first visible text, 10 requests: 6.3 s to 15.4 s.
- The overview takes 7.8 s and 8.3 s, so the browser path did not take the deterministic route, or the page cost dominates.
- R2's figure on `dev` was 9.6 s.
- Evidence: `f1_20_r3/r3_browser.json`.

## Verdict

**Does not pass:** the median and p95 fail, and two robustness rows are worse.

`keep_alive` does not help, because R2 showed a model load time of 0 already. Generation is about 80 % of the turn, so the R3 changes on the list do not reach the 20 % target. The branch stays unmerged and outside the release (R5.1).
