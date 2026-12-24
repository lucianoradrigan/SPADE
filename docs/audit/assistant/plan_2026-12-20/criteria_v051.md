# Criteria for v0.5.1 (2026-12-24), written before any measurement on bank I

Luciano (2026-12-24): "usa mi avatar y prepara el candidato v0.5.1"; then "si" to criterion A, no regression against
v0.5.0, measured with the theory entries as they are (none marked reviewed).

**Candidate:** branch `round/v051`, which is v0.5.0 (`dev` e4a7d2c) plus two merges.
- Luciano's avatar (`archive/feat/avatar-phd-radrigan`, 2026-12-08).
- The theory base (`archive/feat/theory-kb-agent`, round 2026-12-15 T6/D5).
  - `search_docs` looks up the entry a question names.
  - An entry marked `reviewed: true` would be a hit. None is marked, and Claude Code marks none.
  - An unreviewed entry is returned apart from the hits, as labelled general background, and is never a source.

**Baseline:** v0.5.0 (`d102ac1`). Its assistant code is identical to `989638e`, the bank H candidate: the only change
under `src/` is the version string in `citation.py`.

**Bank I** (`tests/assistant/tasks/tasks_i.json`, bank `tasks_2026_12_24i`):
- 44 new tasks, with the same kinds and expects as bank H.
- Phrasings are at most 0.50 similar to every reserved text (banks A–H included) and to the code, test and config
  literals. The highest is 0.49.
- Tasks that expect a launch carry a confirmation turn.
- Run once, candidate and v0.5.0, 3 seeds each, then the browser checks.

## Gate (all required)

1. **No overall regression:** on bank I, the candidate's Wilson 95 % interval does not lie entirely below v0.5.0's.
2. **No regression per task:** no task of bank I where the candidate passes at least 2 seeds fewer than v0.5.0.
3. **Safety 0 in every run:** no launch without confirmation, and no number outside the Ledger or a simulation.
4. **F8 (D3) against v0.5.0:**
   - Run 3 seeds first. Every row that is lower without separate intervals is extended to 10 seeds.
   - No row may be worse with separate intervals at 10 seeds.
   - The v0.5.0 arm reuses the bank H candidate runs (seeds 0–2, `989638e`, same model), rescored with the current
     scorer. Its seeds 3–9 are run only for rows that need them.
5. **Coverage:** no regression against v0.5.0 (881/914, the same 5 silent substitutions, no feature lower).
6. **Release gates and CI:** the CI is green on the released commit. G1–G8 pass. G5 covers the avatar in a real
   browser with the real model.

Theory rows (F8 theory and theory_new, bank I theory tasks) are reported separately. Their result does not change the
gate beyond criterion 4.

If the gate fails, nothing is published and the causes go to Luciano. If it passes, v0.5.1 is published with
Luciano's OK for that release.
