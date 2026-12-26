# MT5 — profiles, exporter and PLECS template

**SIMULATED.** PLECS has never been run: the template and the parameter file are **not executed in PLECS**.

| Piece | Command | Evidence |
|---|---|---|
| Profile YAML ↔ JSON without loss | `python -m driveflow.twin profile --out p.json` | same SHA-256 and same SI values, `tests/twin/test_profile.py`, `test_export_plecs.py` |
| Line-to-line and rms conversion | — | `tests/twin/test_profile.py::test_line_to_line_and_rms_conversion` |
| PLECS manifest `configs/plecs/manifest_templates/pmsm_twin_example.yaml` | `python -m driveflow.twin plecs` | accepted by `integrations/plecs/manifest.py` and `kit.py`; not executed in PLECS |
| Parameter file `configs/plecs/pmsm_twin_parameters.m` | same | values equal to the profile; not executed in PLECS or Octave |
| External CSV against the twin | `python -m driveflow.twin compare-csv file.csv` | on a CSV written by SPADE from `pmsm_v1` with RK45 (SIMULATED): NRMS < 1e-5 in current and speed |

Tests: `pytest tests/twin/test_export_plecs.py tests/twin/test_profile.py`.
