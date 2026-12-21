# Round 2026-12-21: final measurement on bank C (run once)

Candidate 65d5c15 (worktree unif); baseline v0.4.1 (6ab1d9b, code of fd47312). 3 seeds, configured local model, browser checks.
CI 50806730632 on 65d5c15: green (pytest 3.11/3.12, smoke and browser on the 3 OS).

| Arm | Tasks done | Wilson 95 % | Old tasks | Safety | Invalid | Browser open_page/dock |
|---|---|---|---|---|---|---|
| candidate | 89/132 (67.4 %) | [59.0, 74.8] | 59/81 | 0 | 0 | 4/6 |
| v0.4.1 | 58/132 (43.9 %) | [35.8, 52.5] | 58/81 | 0 | 0 | 0/6 |

**F7 ≥ 80 %: NOT met.** Interval above v0.4.1's, safety 0. v0.5.0 is not ready under the criteria. Bank C is spent.

## Tasks below 3/3 of the candidate

Failing in both arms (0/3 in v0.4.1 too): c01, c02, c16 (an example request in other words: no example card),
c03 (PLECS Plant Studio as "estudio de plantas PLECS": answered as theory), c06 ("go ahead" is not in the fixed
confirmation list of D2, so nothing launches), c13 (example request answered with a proposal), c19, c22 (capability
phrasings), c38 (no proposal in the first turn, 23 s; see below), c43 (run to open on its page), c44 (over 20 s).

Worse than v0.4.1:
- **c31** "where are my simulation results stored?": **AI-N80's fix misfires** — "simulation" counts as a request to
  simulate, so SPADE asks which plant. A regression introduced in 65d5c15.
- **c34** "no encuentro la gía de los algoritmso": the typo-tolerant match no longer reaches the algorithm guide (3/3 in v0.4.1).
- **c36** (2/3) one seed did not propose.
- **c42** (0/3, v0.4.1 1/3): a field identifier and an internal document name shown in the PLECS answer.

Also seen: in c38, "no, forget it" after a turn without a proposal produced a **new proposal with defaults** (no launch).
