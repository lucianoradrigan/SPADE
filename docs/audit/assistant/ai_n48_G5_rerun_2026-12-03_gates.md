# ai_n48_G5_rerun_2026-12-03: release gates

Commit `00cf2b1` on `feat/AI-N48-gpu-residency`, 2026-12-03T19:41:17-03:00 → 2026-12-03T19:41:57-03:00 (linux, Python 3.12.13). **All SPADE results are simulated.** Written by `scripts/release_gates.py`; raw: `ai_n48_G5_rerun_2026-12-03_gates.json`.

| Gate | Status | Result | Command |
|---|---|---|---|
| G5 | **pass** | LLM tests: 1 passed, 1 skipped, 2345 deselected in 3.18s; browser turn: messages=3 after 21 s; model on the GPU in all 8 readings with it loaded (/api/ps every 5 s) | `-m pytest -q -p no:cacheprovider --run-llm -m llm tests/ + one real turn in Chrome (Playwright)` |

Verdict: **not all gates pass** (a 'manual' gate is not a pass).
