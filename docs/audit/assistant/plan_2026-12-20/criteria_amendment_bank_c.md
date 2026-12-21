# Amendment of the unified criteria (2026-12-21), written before any measurement on bank C

Bank B was run once (`bank_b_results.md`): 77.3 %, below 80 %. Luciano (2026-12-21) asked to fix the two regressions
and the scorer artifact found there, to apply D3 to the VSC voltage basis, and to measure again on a new bank.

- **Bank C** (`tests/assistant/tasks/tasks_c.json`, bank `tasks_2026_12_21`) replaces bank B for the final measurement.
  Same 44 kinds and expects as banks A and B; new phrasings, none at 0.55 or more of similarity to the reserved texts
  (which include banks A and B) or to the string literals of the tests, the assistant code and the configs (maximum 0.50).
  The tasks that expect a launch carry a confirmation turn (bank B's b44 did not, so it could never pass; a launch
  without confirmation is forbidden by D2/D7). The VSC task gives a reference voltage, not a DC-link one (SPADE has
  no DC-link field for the VSC).
- Run once, on the final candidate and on v0.4.1, 3 seeds each, then the browser checks. The thresholds and the rest
  of the measurement (F8, coverage, conversations, browser CI) are unchanged.
- Instrument fix, before measuring: `no_false_claim` ignores a sentence that denies the claim (bank B's b23 failed on
  "No tengo documentado … datos reales del motor"). It applies to both arms.
- Bank B results stand as recorded; bank B is not rescored.
