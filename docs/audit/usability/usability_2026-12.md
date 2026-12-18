# Usability review, December 2026 (round 2026-12-18, T3)

Scripted review in a real browser (Playwright + Chromium) of SPADE on `dev` (d829f43). The fixes are on `feat/usability-2026-12`. Everything SPADE shows is simulated, and so is everything here.

- **Tool:** `experiments/usability_audit_2026_12.py`. Playwright is already in the venv; it is not a SPADE dependency.
- **Machine data:** `usability_2026-12.json`.
- **Screenshots:** `screenshots_2026-12/` (webp; `sweep__*` per page, `journey*__*` per journey step).

**Limits.** Measured by a script, not a person: times and clicks are those of a scripted user who already knows where things are. Real users start with `LUCIANO_SESSION.md`. Page times were measured while the GPU ran the T2 benchmark queue.

## Journeys

| Journey | Result | Time / clicks | Notes |
|---|---|---|---|
| New user: clean clone of `v0.3.2`, `docs/INSTALL.md` (Linux), `spade doctor` | ok | clone 7 s, install 7 s (uv cache warm; not representative), doctor 15 OK / 0 WARN / 0 FAIL | Landing page: says SIMULATED and what each step is; C2000 badge true to the record |
| First simulation: DC motor, PI, change speed and load, read the result | ok, with a search | 37.3 s / 5 | The load is in the **Parameters** tab → **Advanced** (U5). There is no settling-time number (U6) |
| Diagnosis: fault, AI suggestion, out-of-envelope box | ok | 41.3 s / 6 | Label "AI SUGGESTION — REQUIRES VERIFICATION" shown. At 350 rad/s: "Outside the trained range … no diagnosis" and no prediction |
| Comparing two experiments | ok | 55.4 s / 6 | Queue two sweeps, "Start local worker", compare. Identical runs are labelled NEGATIVE RESULT (U7); default metric is rpm with "lower is better" (U8) |
| PMSM | ok | 18.3 s / 1 | SIMULATED |
| Buck (DC-DC) | ok | 12.3 s / 1 | SIMULATED |
| Without Ollama | ok | 35.8 s / 1 | The assistant warns and the rest of SPADE works. The message had a raw Python error (U1, fixed) |
| Assistant with Ollama (natural-language simulation, "how do I X?", theory, confirm, see the run in Experiment Runs) | ok, with detours | 89.2 s / 3 clicks, 5 messages | Run on 2026-12-18 after the T2 queue (`experiments/usability_assistant_journey_2026_12.py`, `dev` 27b80a3). Answers on screen in 18.2, 6.7, 9.1, 7.9 and 7.3 s. "Half the nominal speed" was asked back twice before the proposal (U18); the theory question was answered with the pending draft (U17). After **Run** and one processing pass: "Job completed · 1 / 1", and Experiment Runs shows it as **SIMULATED · AI-PLANNED** (screenshot `journey__assistant_journey_runs.webp`; the script's own check `runs_page_lists_a_run` said false because its pattern did not match that text, corrected here by reading the page). The "how do I" question, asked in English, was answered in Spanish: one language per conversation (AI-N56), by design. A first try without the answer-back turns stopped with no proposal (raw log only) |

## Problems (Nielsen heuristics, severity 0–4)

| ID | Page | Problem | Heuristic | Sev. | Status |
|---|---|---|---|---|---|
| U1 | Assistant | Without Ollama: the raw urllib error, and `systemctl` on every system | H9 recover from errors | 3 | **fixed** (a34de09) |
| U2 | Assistant | Status "internal-demo; F1.1 round-3 rule not met" (internal jargon) | H2 real-world language | 3 | **fixed** (a34de09): "experimental: it does not meet its own benchmarks yet" |
| U3 | sidebar | v0.3.0 shown on a 0.3.2 checkout (stale editable-install metadata) | H1 system status | 2 | **fixed** (2c733d8) |
| U4 | toolbar | Streamlit's "Deploy" button (Streamlit's cloud) next to SPADE's own deploy step | H4 consistency | 3 | backlog B9. Fix 2c733d8 (`--client.toolbarMode minimal`) **reverted**: it also hid Streamlit's "Running…" indicator (seen in 0 of 40 samples during a Monitoring pass vs 37 of 40 by default) and failed the Ubuntu browser job of CI run 50212935533 |
| U5 | DC Motor | The load torque is in Parameters tab → collapsed Advanced | H6 recognition | 3 | **mitigated** (b151d2b): a caption says where; moving it is backlog B1 |
| U6 | DC Motor | No settling time / overshoot shown after a run | H1 | 3 | backlog B2 (feature) |
| U7 | Experiment Runs | Two identical runs: "Candidate did not improve" + NEGATIVE RESULT | H2 | 2 | backlog B3 |
| U8 | Experiment Runs | Default metric `mean_rpm_second_half`, "lower is better" | H5 error prevention | 2 | backlog B3 |
| U9 | Experiment Runs | Comparison's Condition column is a raw dict | H8 minimalist design | 2 | backlog B3 |
| U10 | Tuning Studio | Evaluation grid's "Operating speed" column cut off | H8 | 2 | backlog B4 |
| U11 | all tables | No visible focus on the dataframe toolbar and cells (Streamlit internals) | accessibility | 2 | backlog B5 |
| U12 | all | 7.5–11.1 s per page on first open (median 9.0 s); Monitoring pass 22 s | H1 | 2 | backlog B6 |
| U13 | VSC/DPC | Once: "Failed to fetch dynamically imported module" boxes; not reproduced in 2 retries | H9 | 2 | not confirmed |
| U14 | PMSM, AI Diagnostics, Transfer Learning, DC Motor | Numeric labels without a unit ("Trajectory sample density", "Simulation processes", "Validation"/"Test", "Manual order") | truthfulness: units | 1 | backlog B7 |
| U15 | Experiment Runs | For a moment the table says "queued" while the card says "Running" | H1 | 1 | backlog B8 |
| U17 | Assistant | A theory question asked while a draft waits for a value ("¿Por qué un PI puede tener sobrepaso?") is answered with the draft's pending questions, not with theory | H2 / H3 | 3 | backlog B10 (assistant behaviour; changes are out of the close) |
| U18 | Assistant | "La mitad de su velocidad nominal": the assistant states 300 rad/s and 150 rad/s correctly but asks to confirm 150 rad/s twice; the proposal comes at the 5th message | H7 efficiency | 2 | backlog B11 (related to AI-N62) |
| U16 | Overview, Monitoring, Assistant | `alt=""` on the motor render and the chat avatar | accessibility | 0 | no change (decorative, with adjacent text) |

**Per page** (no problem of severity ≥ 2 beyond the table): Overview, PLECS Plant Studio, RL Lab, Edge Deployment, Model Registry, Alert History, Documentation and Algorithm Guide render with SIMULATED, no exception and no forbidden word. The 1440 px and 390 px screenshots of each are in `screenshots_2026-12/`.

## Accessibility

- **AA contrast:** `tests/test_contrast.py`, 20 passed (light and dark tokens).
- **Keyboard:** Tab reaches the controls. SPADE's buttons and inputs show a focus ring; Streamlit's dataframe toolbar does not (U11).
- **390 px view:** no horizontal overflow on any of the 18 pages.
- **prefers-reduced-motion:** rules in `theme/css.py`, `components/motor_status.py` and the avatar (CSS and JS); the 390 px screenshots were taken with reduced motion.
- **Alt text:** U16.

## Truthfulness

- **SIMULATED** on all 18 pages, and after every action.
- **AI label:** "AI SUGGESTION — REQUIRES VERIFICATION" on the three pages with a prediction (DC Motor's AI diagnosis tab, AI Diagnostics, Monitoring).
- **Units:** U14.
- **"live" / "production ready" / "hardware verified":** none in the GUI text.
  - The scan's two hits are false positives: a C variable named `live` in the generated inference code on Edge Deployment, and the sentence on Documentation saying LIVE is not implemented.

## Not executed

- Windows and macOS on real computers (β5, β6).
- Real users: `LUCIANO_SESSION.md` is the kit.
