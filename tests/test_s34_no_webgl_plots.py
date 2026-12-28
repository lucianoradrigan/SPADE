"""S-34: no plot of the GUI uses Plotly's WebGL traces. With an NVIDIA card and its OpenGL back end their points were missing in Chrome."""

from pathlib import Path

import driveflow.viz

VIZ = Path(driveflow.viz.__file__).resolve().parent


def test_no_view_draws_with_webgl_traces():
    used = [str(p.relative_to(VIZ)) for p in sorted(VIZ.rglob("*.py")) for line in p.read_text(encoding="utf-8").splitlines()
            if any(f"go.{name}gl(" in line for name in ("Scatter", "Heatmap", "Scatterpolar")) or "render_mode=\"webgl\"" in line]
    assert used == []


def test_the_pmsm_plot_has_both_strategies_as_svg_points():
    from driveflow.viz.views.pmsm import _dq_figure

    line = [(0.0, 0.0), (1.0, 1.0)]
    fig = _dq_figure({"limit_circle": line, "mtpa_curve": line, "mtpa": line, "naive": line})
    assert {t.name: (t.type, len(t.x)) for t in fig.data if t.mode == "markers"} == {"FOC + MTPA": ("scatter", 2), "FOC naive (i_d = 0)": ("scatter", 2)}
