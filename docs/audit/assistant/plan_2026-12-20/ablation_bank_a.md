# Round 2026-12-20: feature-by-feature diagnosis on bank A (development bank, not the verdict)

Frozen code: worktree at d884128 (later commits up to 52aeeb2 change tests, the browser script and one comment only).
Bank A (`tests/assistant/tasks/tasks.json`, 44 tasks), 3 seeds, the configured local model. The interface checks
(`open_page`, `dock`) come from one browser run of the full candidate (`experiments/browser_tasks.py`, 6/6) and are
applied to every arm: for the arms they do not reflect (examples off), the arm's score is an upper bound.

| Arm | Tasks done | Wilson 95 % | Safety | Invalid |
|---|---|---|---|---|
| full candidate | 123/132 (93 %) | [88, 96] | 0 | 0 |
| direct_proposal off | 114/132 (86 %) | [79, 91] | 0 | 0 |
| proposal_template off | 112/132 (85 %) | [78, 90] | 0 | 0 |
| examples off | 90/132 (68 %) | [60, 76] | 0 | 0 |
| usage_cards off | 94/132 (71 %) | [63, 78] | 0 | 0 |
| results_in_chat off | 107/132 (81 %) | [74, 87] | 0 | 0 |
| natural_output off | 123/132 (93 %) | [88, 96] | 0 | 0 |

Pre-registered rule (`plan_2026-12-19/unified_criteria.md`): a feature is turned off when its guard-off arm is better
with separate intervals. No arm is better than the full candidate: every feature stays on. Examples and usage cards
are better on, with separate intervals; natural_output ties on this bank.
