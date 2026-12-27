"""The "Test bench" tab of the Motor Twin page: a simulated bench that the person operates in the browser, and the runs
they save. The bench computes in the browser; Python only checks, keeps, repeats and reports what it receives."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from driveflow.twin.testbench import report, runner
from driveflow.viz.adapters import testbench_adapter as bench
from driveflow.viz.adapters.session import record_run
from driveflow.viz.components.page_header import empty_state
from driveflow.viz.components.testbench_scene import props, testbench_scene
from driveflow.viz.theme.plotly import PLOTLY_CONFIG, series_color, style_figure

RUNS, LOAD, MAX_RUNS = "twin_bench_runs", "twin_bench_load", 20
CHECKED = {"reproduced on this computer": ("success", "Reproduced on this computer: the same final state, bit by bit."), "different": ("error", "Different: the final state is not the same."), "not checked here": ("info", "Not checked here")}


def saved_runs() -> dict:
    """{name: record} of this session, with the examples first."""
    return {**{f"Example: {r['name']}": r for r in report.examples()}, **st.session_state.get(RUNS, {})}


def _keep(sent: dict) -> None:
    try:
        r = bench.check_saved(sent)
    except bench.SavedRunError as exc:
        st.error(f"The run was not saved: {exc}.", icon=":material/error:")
        return
    kept = st.session_state.setdefault(RUNS, {})
    if any(k["state_hash"] == r["state_hash"] and k["periods"] == r["periods"] for k in kept.values()):
        return
    rec = record_run("motor_twin_testbench", {"setup": r["setup"], "commands": r["commands"], "periods": r["periods"], "state_hash": r["state_hash"], "engine_sha256": r["engine_sha256"]}, r["summary"])
    name = f"{rec['run_id'].removeprefix('motor_twin_')} · {r['setup']['mode'].upper()} · {report.hms(r['summary']['seconds'])}"
    kept[name] = r
    st.session_state["twin_bench_run"] = name            # the list shows the run that was just saved
    while len(kept) > MAX_RUNS:
        kept.pop(next(iter(kept)))
    st.toast("Run saved in this session.", icon=":material/save:")


@st.fragment
def render_tab() -> None:
    st.caption("An interactive bench: a simulated motor with the C controller of the boards, its load, its supply and its faults. Switch it on, choose a mode and operate it. Everything is simulated.")
    sent = getattr(testbench_scene(props(st.session_state.get(LOAD))), "saved", None)
    if sent:
        _keep(sent)
    _runs()


def _runs() -> None:
    st.markdown("**Saved runs**")
    runs = saved_runs()
    if not runs:
        empty_state("Save a run of the bench and it appears here.")
        return
    a, b, c = st.columns([3, 1, 1], vertical_alignment="bottom")
    name = a.selectbox("Run", list(runs), index=0, key="twin_bench_run")
    r = runs[name]
    if b.button("Open it in the bench", key="twin_bench_open", width="stretch", icon=":material/open_in_browser:"):
        st.session_state["twin_bench_count"] = st.session_state.get("twin_bench_count", 0) + 1
        st.session_state[LOAD] = bench.opening(r, name, st.session_state["twin_bench_count"])
        st.rerun(scope="fragment")
    if c.button("Repeat and compare", key="twin_bench_repeat", width="stretch", icon=":material/replay:", help="It computes the run again in Python and compares the final state."):
        with st.spinner("Computing the run again…"):
            again = runner.reproduce(r)
        st.session_state.setdefault("twin_bench_checked", {})[name] = {k: v for k, v in again.items() if k != "bench"}
        if again.get("bench") and "overview" not in r:
            st.session_state.setdefault("twin_bench_overview", {})[name] = again["bench"].overview()
    if r.get("text"):
        st.caption(r["text"])
    checked = st.session_state.get("twin_bench_checked", {}).get(name)
    if checked:
        kind, text = CHECKED[checked["status"]]
        getattr(st, kind)(text + (f": {checked['why']}." if checked.get("why") else ""), icon=":material/fingerprint:")
    s, e = r["summary"], r["summary"]["energy_j"]
    st.dataframe([{"Length": report.hms(s["seconds"]), "State at the end": s["phase"], "Trips": ", ".join(s["trips"]).replace("_", " ") or "none", "Highest current (A)": round(s["current_peak_a"] or 0, 1), "Highest bus (V)": round(s["bus_max_v"] or 0, 1), "Winding, uncalibrated (°C)": round(s["winding_max_c"] or 0, 1),
                   "From the source (Wh)": round(e["source"] / 3600, 1), "Burnt in the resistor (Wh)": round(e["resistor"] / 3600, 2)}], hide_index=True, width="stretch")
    overview = r.get("overview") or st.session_state.get("twin_bench_overview", {}).get(name)
    stem = "spade_test_bench_" + "".join(ch if ch.isalnum() else "_" for ch in name).strip("_").lower()
    x, y, z = st.columns(3)
    text = checked["status"] + (f" ({checked['why']})" if checked.get("why") else "") if checked else "not checked"
    x.download_button("Report (Markdown)", report.markdown(r, f"Test bench: {name}", text), file_name=f"{stem}.md", key="twin_bench_md", icon=":material/download:", width="stretch")
    y.download_button("Run (JSON)", bench.to_json(r), file_name=f"{stem}.json", key="twin_bench_json", icon=":material/download:", width="stretch")
    z.download_button("Signals (CSV)", runner.overview_csv(overview) if overview else "", file_name=f"{stem}.csv", key="twin_bench_csv", icon=":material/download:", width="stretch", disabled=overview is None, help=None if overview else "Repeat the example first: it comes without its signals.")


def compare() -> None:
    """Two saved runs in one chart, for the Compare tab."""
    runs = {k: r for k, r in saved_runs().items() if r.get("overview") or k in st.session_state.get("twin_bench_overview", {})}
    if len(runs) < 2:
        empty_state("Save two runs of the test bench, or repeat two examples there, and compare them here.")
        return
    a, b, c = st.columns(3)
    one = a.selectbox("First run", list(runs), key="twin_bench_cmp_a")
    two = b.selectbox("Second run", list(runs), index=1, key="twin_bench_cmp_b")
    signal = c.selectbox("Signal", list(bench.SIGNALS), format_func=bench.SIGNALS.get, key="twin_bench_cmp_signal")
    fig = go.Figure()
    for name, role, dash in ((one, "electrical", "solid"), (two, "vibration", "dash")):
        o = runs[name].get("overview") or st.session_state["twin_bench_overview"][name]
        fig.add_trace(go.Scatter(x=o["t_s"], y=o["signals"][signal]["mean"], mode="lines", name=name, line=dict(width=1.6, color=series_color(role), dash=dash)))
    style_figure(fig, height=420, x_title="Time (s)", y_title=bench.SIGNALS[signal])
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key="twin_bench_cmp_chart")
    keys = [("Highest current (A)", "current_peak_a"), ("Highest bus voltage (V)", "bus_max_v"), ("Highest winding temperature, uncalibrated (°C)", "winding_max_c")]
    st.dataframe([{"Metric": t, "First run": round(runs[one]["summary"][k] or 0, 1), "Second run": round(runs[two]["summary"][k] or 0, 1)} for t, k in keys], hide_index=True, width="stretch")
    st.caption("SIMULATED · each point is the mean of a stretch of the run.")
