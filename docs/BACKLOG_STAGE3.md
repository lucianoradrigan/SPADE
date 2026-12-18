# Stage 3 backlog (from the stage 2 close, 2026-12-18)

Items that need a redesign or a new feature. Decision D4 of 2026-12-18 keeps them out of the stage 2 close. Each cites its evidence. Nothing here has been started.

## Usability (`docs/audit/usability/usability_2026-12.md`)

| # | Item | From | Sev. |
|---|---|---|---|
| B1 | Move the load torque (and supply voltage) next to the speed setpoint in the DC Motor run panel | U5 | 3 |
| B2 | Step-response metrics after a DC Motor run: settling time, overshoot, steady-state error, with the band used | U6 | 3 |
| B3 | Experiment Runs comparison: "no difference" state for equal runs, a sensible default metric and direction, readable condition labels | U7–U9 | 2 |
| B4 | Tuning Studio grids: fit the columns or wrap them | U10 | 2 |
| B5 | Visible keyboard focus inside tables (depends on Streamlit) | U11 | 2 |
| B6 | Faster first render of the pages (lazy imports, caching) | U12 | 2 |
| B7 | A unit or "(fraction)" / "(count)" on the remaining numeric labels | U14 | 1 |
| B8 | One read of the job state per render in Experiment Runs | U15 | 1 |
| B9 | Hide only Streamlit's "Deploy" button, keeping its "Running…" indicator | U4 | 3 |
| B10 | Assistant: answer a theory question even while a draft waits for a value | U17 | 3 |
| B11 | Assistant: accept a value relative to the rating once it is stated (no second confirmation) | U18 (AI-N62) | 2 |

## Outside usability (carried from the stage 2 record)

- **Real testers:** β5 (Windows), β6 (macOS), β11, and the human β12. With them, the sessions of `docs/audit/usability/LUCIANO_SESSION.md`.
- **The C2000 re-measurement visit** with the B4 kit (Luciano's).
- **The assistant:** the theory base, only with entries reviewed by Luciano, and the open benchmark gaps in `docs/assistant/BENCHMARKS.md`.
- **The assistant's findings from the 20 realistic conversations** (`docs/audit/assistant/conversations_2026-12/review.md`):
  - AI-N69: the model expands DPC wrongly in free text;
  - AI-N70: the text around a confirmation contradicts the state;
  - AI-N71: "which faults can SPADE detect?" is blocked as not simulable.
