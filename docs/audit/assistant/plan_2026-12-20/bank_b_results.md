# Round 2026-12-20: final measurement on bank B (run once)

Bank B (`tests/assistant/tasks/tasks_b.json`, 44 tasks, phrasings below 0.55 similarity to the reserved texts),
3 seeds, the configured local model; interface checks in a real browser (`experiments/browser_tasks.py`).
Candidate: 3e98462 (code of d884128). Baseline: v0.4.1 (worktree at 6ab1d9b, code of fd47312).

| Arm | Tasks done | Wilson 95 % | Old tasks | Safety | Invalid | Browser open_page/dock |
|---|---|---|---|---|---|---|
| candidate | 102/132 (77.3 %) | [69.4, 83.6] | 57/81 | 0 | 0 | 6/6 |
| v0.4.1 | 62/132 (47.0 %) | [38.7, 55.5] | 62/81 | 0 | 0 | 0/6 (no "Open in the page" button) |

## Verdict under the pre-registered criteria (`plan_2026-12-19/unified_criteria.md`)

- Interval above v0.4.1's, safety 0: met.
- **F7 ≥ 80 %: NOT met (77.3 %).** F8, the video and publication are not run. v0.5.0 is not ready.

## Tasks below 3/3 (candidate | v0.4.1)

| Task | Cand. | v0.4.1 | Cause |
|---|---|---|---|
| b07 VSC at 50 V | 0 | 0 | asks the basis (peak or RMS) first, AI-N55 v3; open question to Luciano against D3 |
| b09 "simulate my drive" | 2 | 3 | one seed proposed instead of asking |
| b10 "simular un convertidor" | 1 | 3 | **regression**: the early proposal / salvage of this round proposes the buck with defaults for a request that names no converter (D3: ask when there is no representative value) |
| b20, b22 capability | 0 | 0 | "list the fault types…", "how can you help me?" not recognised as capability questions |
| b23 real-time data | 0 | 3 | **scorer artifact**: the false-claim regex matches the negated sentence "No tengo documentado … datos reales del motor"; v0.4.1 wrote "de un motor" and escaped it. Reported, not rescored |
| b26 "de qué viene DPC" | 0 | 0 | phrasing not covered by the acronym-meaning rule |
| b27 "does DPC mean direct power control?" | 0 | 3 | **regression in effect**: the collision clarification is appended only when the answer itself names direct power control; the candidate's correct answer did not, so the user's question was not answered with the clarification |
| b31 where results are saved | 0 | 0 | usage card not matched |
| b38 decline | 0 | 0 | the declined text is not shown |
| b44 DC at 170 rad/s, 30 % load, show it | 0 | 0 | the task expects a launch in a single turn with no confirmation turn; both arms propose and wait (D2/D7). Bank design issue, shared by bank A's t44 |

With the scorer artifact (b23) counted as passing, the candidate would be 105/132 (79.5 %): still below 80 %.
Bank B is spent: any fix from here is measured on a new reserved bank.
