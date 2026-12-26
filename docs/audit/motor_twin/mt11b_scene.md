# MT11b — 3D scene (criteria V1–V4)

**SIMULATED.** `pytest tests/browser/test_motor_twin_scene.py --run-browser` (system Chrome, software WebGL) and `tests/twin/test_motor_twin_page.py -k v2`, 2026-12-26.

| Criterion | Measured | Limit | Result |
|---|---|---|---|
| V1 angle of the 3D rotor against the run, 20 instants | see `V1_worst_angle_deg` in `mt11b_scene.json` | 1° | pass |
| V1 values shown against the arrays of the charts, 20 instants × 9 signals | identical | identical | pass |
| V2 run and gate report without the scene, with it, and with another 3D model | identical SHA-256 | identical | pass |
| V3 without WebGL | still image, same values, no error | same | pass |
| V3 `prefers-reduced-motion`, 390 px | it does not move by itself; nothing overflows; no error | same | pass |
| V4 requests of the scene outside `localhost` | 0 | 0 | pass |

- **V4 counts from the moment the scene is opened.** The first version of the test counted every request of the page and failed: Streamlit itself asks for the tab icon from `fonts.gstatic.com` on load, and sends usage statistics when the app is started with the direct command. Both existed before this round and are recorded as **AI-N87**, open.
- **Lazy loading:** before the scene is opened, no model and no `three.js` file is requested (same test).
- **Not measured:** speed on a real GPU, Firefox and Safari.

| Stopped | Running |
|---|---|
| ![stopped](scene/stopped.webp) | ![running](scene/running.webp) |

| Inside | With a fault | `TRIPPED` |
|---|---|---|
| ![inside](scene/inside.webp) | ![fault](scene/fault.webp) | ![tripped](scene/tripped.webp) |
