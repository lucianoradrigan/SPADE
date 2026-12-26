# MT12 — closing checks

**SIMULATED.** Linux, Python 3.12, 2026-12-26.

| Check | Command | Result |
|---|---|---|
| Full suite, on `27caa1c` (same files as the merge `097e667`) | `pytest` in two parts, every file in one of them | **3,246 passed, 0 failed**, 104 skipped, 10 xfailed (9 from before and S-26) |
| Gate G1 | the suite above; **not run through `release_gates.py`**, which runs the same tests in one process | same result |
| Gates G2, G7 and G8 | `scripts/release_gates.py --only G2,G7,G8` | pass ([`release/`](release/motor-twin-round_gates.md)) |
| Gates G4, G5 and G6 | — | **not executed**: they belong to a release |
| README and guide commands, copied verbatim in a clean clone with a new environment | the five commands of the README section | all end with code 0 |
| Page and scene in a real browser | `pytest tests/browser/test_motor_twin_page.py tests/browser/test_motor_twin_scene.py --run-browser` | 6 passed |
| Coverage matrix of the assistant | `tests/assistant/coverage` | 882 of 914 (881 on `dev`) |
| CI | `gh workflow run tests.yml --ref round/v060-motor-twin` | @@CI@@ |

The first full suite, on `5815b1e`, had **5 failures**, all caused by this round and corrected before the merge (decision L23).
