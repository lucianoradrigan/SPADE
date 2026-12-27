"""The "Test bench" tab of the Motor Twin page: a simulated bench that the person operates in the browser."""

from __future__ import annotations

import streamlit as st

from driveflow.viz.components.testbench_scene import props, testbench_scene


@st.fragment
def render_tab() -> None:
    st.caption("An interactive bench: a simulated motor with the C controller of the boards, its load, its supply and its faults. Switch it on, choose a mode and operate it. Everything is simulated.")
    testbench_scene(props())
