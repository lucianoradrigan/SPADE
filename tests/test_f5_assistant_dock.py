"""Plan 2026-12-19, F5: the floating assistant panel (viz/components/assistant_dock.py). What it shows, where, its
colours (WCAG AA), and that a page renders with it. AppTest does not run JS: the panel's buttons, the 390 px layout,
the keyboard and prefers-reduced-motion are tested in a real browser (tests/browser/test_gui_cross_os.py)."""

import textwrap
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from driveflow.viz.components import assistant_dock as D
from driveflow.viz.theme import tokens

DOCK = Path(D.__file__).with_name("assistant_dock")


def _lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_dock_colours_meet_wcag_aa(theme):
    p = tokens.palette(theme)
    for bg in ("surface", "surface_raised"):
        assert ratio(p["text"], p[bg]) >= 4.5, bg
    assert ratio(p["text_muted"], p["surface"]) >= 4.5  # the eyebrow
    assert ratio(p["primary"], p["surface"]) >= 3.0  # the focus ring (non-text contrast)


def test_no_library_or_cdn_and_reduced_motion_and_keyboard():
    js, css, html = ((DOCK / f).read_text(encoding="utf-8") for f in ("dock.js", "dock.css", "dock.html"))
    assert "import " not in js.replace("export default", "") and "http" not in js + css + html
    assert "prefers-reduced-motion: reduce" in css and ":focus-visible" in css
    assert html.count("<button") == 4 and 'role="complementary"' in html and "Escape" in js
    assert "min(360px, calc(100vw - 32px))" in css  # fits a 390 px screen


def test_content_prefers_the_configured_page_then_the_result_then_the_answer():
    ss = {"assistant_handoff": {"page": "dc_motor", "example": "dc_load_20pct", "applied": True}}
    c = D.content(ss)
    assert c["title"] == "Load at 20 % of rated torque" and c["explore"]
    ss = {"assistant_history": [{"role": "assistant", "text": "x", "cards": [{"tool": "result", "summary": "Simulation job-1 finished (SIMULATED results)."}]},
                                {"role": "user", "text": "gracias", "cards": []}]}
    assert D.content(ss)["summary"].startswith("Simulation job-1 finished")
    ss = {"assistant_history": [{"role": "assistant", "text": "word " * 200, "cards": []}]}
    c = D.content(ss)
    assert c["title"] == D.TITLES["answer"] and len(c["text"]) <= D.MAX_TEXT + 2
    assert D.content({}) is None


def test_spanish_conversation_gets_the_spanish_explanation():
    class A:
        lang = "es"

    c = D.content({"assistant_agent": A(), "assistant_handoff": {"page": "vsc_dpc", "example": "vsc_dpc_80v", "applied": True}})
    assert c["title"] == "VSC con DPC a 80 V"


def test_a_page_renders_with_the_dock_and_nothing_on_the_assistant_page():
    script = textwrap.dedent("""
        import streamlit as st
        st.session_state.setdefault("assistant_history", [{"role": "assistant", "text": "Hola.", "cards": []}])
        from driveflow.viz.components.assistant_dock import render_dock
        st.write("page")
        render_dock(st.session_state.get("_page", "dc_motor"))
    """)
    at = AppTest.from_string(script, default_timeout=60).run()
    assert not at.exception and at.session_state["assistant_dock"]["mode"] == "open"
    at.session_state["_page"] = "assistant"
    at.run()
    assert not at.exception


def test_app_calls_the_dock_after_the_page():
    src = (Path(D.__file__).parents[1] / "app.py").read_text(encoding="utf-8")
    assert src.index("page.run()") < src.index("render_dock(")


def test_the_mode_set_in_the_panel_is_read_before_rendering_and_only_for_the_same_content():
    script = textwrap.dedent("""
        import streamlit as st
        from driveflow.viz.components import assistant_dock as D
        st.session_state.setdefault("assistant_history", [{"role": "assistant", "text": "Hola.", "cards": []}])
        rep = st.session_state.get("_rep")
        if rep:
            st.session_state[D.COMPONENT_KEY] = {"mode": rep}
        D.render_dock("dc_motor")
    """)
    at = AppTest.from_string(script, default_timeout=60).run()
    key = at.session_state["assistant_dock"]["key"]
    at.session_state["_rep"] = {"mode": "closed", "key": key}
    at.run()
    assert at.session_state["assistant_dock"]["mode"] == "closed"
    at.session_state["_rep"] = {"mode": "min", "key": "other-content"}
    at.run()
    assert at.session_state["assistant_dock"]["mode"] == "closed"  # a report for other content is ignored


def test_reported_reads_a_mapping_or_an_object():
    class S:
        mode = {"mode": "min", "key": "k"}

    assert D._reported({"mode": {"mode": "open", "key": "k"}})["mode"] == "open"
    assert D._reported(S())["mode"] == "min" and D._reported(None) is None and D._reported({"mode": "min"}) is None
