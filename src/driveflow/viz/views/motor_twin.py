"""Motor Twin page: simulate the PMSM drive with the controller's C core, compare controllers and
topologies, see what each board has reached, and read the go/no-go report. Everything is simulated."""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from driveflow.runs.schemas import SpadeError
from driveflow.viz.adapters import jobs_adapter
from driveflow.viz.adapters import motor_twin_adapter as twin
from driveflow.viz.adapters.session import config_hash, record_run
from driveflow.viz.components.board_card import panel
from driveflow.viz.components.inputs import slider_with_custom
from driveflow.viz.components.metric_cards import kpi_row
from driveflow.viz.components.motor_twin_scene import motor_twin_scene, scene_config, scene_props
from driveflow.viz.components.page_header import badge_html, badges_row, empty_state, page_header, provenance_table, source_badge_html
from driveflow.viz.theme.plotly import PLOTLY_CONFIG, series_color, style_figure
from driveflow.viz.views import motor_twin_bench

SUGGESTION = "AI SUGGESTION — REQUIRES VERIFICATION"
BOARD_NAMES = {"c2000": "TI C2000", "esp32s3": "ESP32-S3", "rpi5": "Raspberry Pi 5"}
TOPOLOGY_TEXT = {"T1": "T1 — C2000 alone", "T2": "T2 — C2000 + ESP32-S3", "T3": "T3 — C2000 + ESP32-S3 + Raspberry Pi 5"}
VERDICT_TONE = {"GO — SIMULATION ONLY": ("healthy", "✓"), "INCOMPLETE": ("warning", "▲"), "NO-GO": ("critical", "✕")}
STATUS_TEXT = {"pass": "pass", "fail": "FAIL", "not_executed": "not executed", "estimated": "estimated (does not count)"}
ROWS = [("omega_rad_s", "Speed (rad/s)", "omega_ref_rad_s", "mechanical"), ("torque_nm", "Torque (N·m)", "load_nm", "mechanical"), ("i_d_a", "i_d (A)", "i_d_ref_a", "electrical"), ("i_q_a", "i_q (A)", "i_q_ref_a", "electrical"),
        ("temp_winding_c", "Winding (°C)", None, "vibration"), ("voltage_use", "Voltage used (–)", None, "electrical")]


def signals_figure(sig: dict, fault_at: float | None = None, other: dict | None = None, names=("run", "second run"), bus_row: bool = False) -> go.Figure:
    rows = [*ROWS[:-1], ("v_dc_v", "Bus voltage (V)", None, "electrical")] if bus_row else ROWS
    fig = make_subplots(rows=3, cols=2, shared_xaxes=True, vertical_spacing=0.07, horizontal_spacing=0.09)
    for n, (col, label, ref, role) in enumerate(rows):
        r, c = n // 2 + 1, n % 2 + 1
        fig.add_trace(go.Scatter(x=sig["t_s"], y=sig[col], mode="lines", name=names[0], legendgroup="a", showlegend=n == 0 and other is not None, line=dict(width=1.6, color=series_color(role if other is None else "electrical"))), row=r, col=c)
        if other is not None:
            fig.add_trace(go.Scatter(x=other["t_s"], y=other[col], mode="lines", name=names[1], legendgroup="b", showlegend=n == 0, line=dict(width=1.6, color=series_color("vibration"), dash="dash")), row=r, col=c)
        elif ref:
            fig.add_trace(go.Scatter(x=sig["t_s"], y=sig[ref], mode="lines", name="reference or load", showlegend=n == 0, line=dict(width=1.2, color=series_color("reference"), dash="dot")), row=r, col=c)
        fig.update_yaxes(title_text=label, row=r, col=c, title_font=dict(size=12))
    if fault_at is not None:
        fig.add_vline(x=float(fault_at), line_width=1.5, line_dash="dash", line_color=series_color("reference"))
    style_figure(fig, height=620)
    for c in (1, 2):
        fig.update_xaxes(title_text="Time (s)", row=3, col=c)
    return fig


def _bus_note(m: dict) -> str:
    return "stiff (absorbs all the braking energy)" if m["bus"] == "stiff" else f"capacitor of {1e3 * m['bus_capacitance_f']:g} mF (assumed) and a source that absorbs nothing"


def _operating_point(key: str, faults: bool = True) -> dict:
    lim = twin.limits()
    speed = slider_with_custom(st, "Speed reference (rad/s)", 20, int(lim["speed"]), 200, key=f"{key}_speed")
    top = lim["torque"](speed)
    load = slider_with_custom(st, "Load torque (N·m)", 0, 160, 60, key=f"{key}_load", help="It enters at 30 % of the run.")
    if load > top:
        st.warning(f"At {speed:.0f} rad/s this motor can give at most {top:.0f} N·m with 5 % of voltage margin: the speed will not hold.", icon=":material/warning:")
    duration = st.select_slider("Run length (s)", [0.3, 0.6, 1.0, 2.0], value=0.6, key=f"{key}_duration")
    p = {"speed": float(speed), "load": float(load), "duration": float(duration), "fault": None, "severity": None, "phase": 0}
    p.update(_bus(key))
    p["brake"] = st.toggle("Brake to zero", key=f"{key}_brake", help="The speed reference goes to zero at 65 % of the run.")
    if faults:
        kind = st.selectbox("Injected fault", [twin.NO_FAULT, *twin.FAULT_LABELS], format_func=lambda k: "None" if k == twin.NO_FAULT else twin.FAULT_LABELS[k], key=f"{key}_fault", help="It starts at 65 % of the run.")
        if kind != twin.NO_FAULT:
            p["fault"] = kind
            if kind != "open_phase":
                p["severity"] = st.number_input(f"Severity: {twin.KINDS[kind][0]}", value=float(twin.DEFAULT_SEVERITY[kind]), key=f"{key}_severity_{kind}")
            if kind in twin.WITH_PHASE:
                p["phase"] = "abc".index(st.radio("Phase or sensor", ["a", "b", "c"], horizontal=True, key=f"{key}_phase"))
            if kind in twin.SYNTHETIC:
                st.caption(f"This fault is {twin.SYNTHETIC_LABEL}.")
    return p


def _bus(key: str) -> dict:
    bus = st.selectbox("DC bus", list(twin.BUS_TEXT), format_func=twin.BUS_TEXT.get, key=f"{key}_bus")
    if bus == "stiff":
        return {"bus": bus, "bus_mf": 5.0}
    mf = st.select_slider("Bus capacitance (mF), assumed", twin.BUS_MF, value=5.0, key=f"{key}_bus_mf", help="No supply is defined yet. Above +13 % of the nominal bus voltage the controller brakes less, and not at all at +18 %. The protection trips at +20 %.")
    return {"bus": bus, "bus_mf": float(mf)}


def _controller(label: str, key: str, index: int = 0):
    options = twin.controllers()
    name = st.selectbox(label, list(options), index=min(index, len(options) - 1), key=key)
    return name, options[name]


def _no_core_notice() -> None:
    why = twin.missing_core()
    if why:
        st.info(f"On this computer {why}. Runs use the Python reference controller instead: the same control law, **without the protections**, so a fault never trips the drive.", icon=":material/info:")


def _simulate_tab() -> None:
    _no_core_notice()
    ctrl, view = st.columns([1, 3], gap="medium")
    with ctrl:
        with st.container(border=True):
            name, folder = _controller("Controller", "twin_controller")
            p = _operating_point("twin")
            board = st.radio("Board shown", list(BOARD_NAMES), format_func=BOARD_NAMES.get, key="twin_board", help="The board of the 3D scene. The run is the same: the current loop is always the C2000's code.")
        params = {"controller": name, **p}
        current = st.session_state.get("twin_result")
        unchanged = current is not None and current["run"]["config_hash"] == config_hash(params)
        clicked = st.button("Run motor twin", type="primary", key="twin_run_button", width="stretch", disabled=unchanged, icon=":material/play_arrow:")
    if clicked:
        with view, st.spinner("Simulating the drive…"):
            r = twin.run(folder, p["speed"], p["load"], p["duration"], p["fault"], p["severity"], p["phase"], bus=p["bus"], bus_mf=p["bus_mf"], brake=p["brake"])
        st.session_state["twin_result"] = {**r, "params": params, "run": record_run("motor_twin", params, {k: r["metrics"][k] for k in ("speed_error_rad_s", "peak_current_a")})}
        st.rerun()
    with view:
        res = st.session_state.get("twin_result")
        if res is None:
            empty_state("Choose an operating point on the left and click Run motor twin.")
            return
        if res["run"]["config_hash"] != config_hash(params):
            st.warning(f"Controls changed since run {res['run']['run_id']}: the results below are still of that run.", icon=":material/history:")
        m, q = res["metrics"], res["params"]
        if m["trips"]:
            st.error(f"The protections disabled the output at {1000 * m['first_trip_s']:.1f} ms: {', '.join(t.replace('_', ' ') for t in m['trips'])}. The output stays off until a reset.", icon=":material/power_off:")
        kpi_row([{"label": "Speed error, last 50 ms", "value": f"{m['speed_error_rad_s']:.2f}", "unit": "rad/s"}, {"label": "Peak current", "value": f"{m['peak_current_a']:.0f}", "unit": "A"}, {"label": "Current tracking RMS", "value": f"{m['tracking_rms_a']:.2f}", "unit": "A"}, {"label": "Winding, uncalibrated", "value": f"{m['winding_c']:.1f}", "unit": "°C"}])
        fault = None if q["fault"] is None else {"kind": q["fault"], "name": twin.FAULT_LABELS[q["fault"]], "at_s": m["fault_at_s"], "phase": q["phase"]}
        _scene(res, board, fault)
        st.plotly_chart(signals_figure(res["signals"], m["fault_at_s"], bus_row=m["bus"] != "stiff"), width="stretch", config=PLOTLY_CONFIG, key="twin_signals")
        provenance_table({"Run ID": res["run"]["run_id"], "Data origin": "SIMULATED — motor twin with the C core compiled for this computer" if m["engine"] == "c" else "SIMULATED — motor twin with the Python reference controller, without protections", "Controller": m["controller"], "Motor profile": m["profile"], "DC bus": _bus_note(m), "Configuration hash": res["run"]["config_hash"], "Timestamp (UTC)": res["run"]["utc"]})
        _detector(folder, name, p)


def _scene(res: dict, board: str, fault: dict | None) -> None:
    if not st.toggle("Show the 3D scene", key="twin_scene_on", help="It replays this run in slow motion. The models are loaded only when this is on."):
        return
    kind = twin.profile().data["motor_type"]
    note = "The 3D model is illustrative: it defines no parameter of the motor and changes no result."
    if kind != scene_config()["motor_type"]:
        note = f"3D model is illustrative: it shows a {scene_config()['motor_type'].upper()} and the profile is a {kind.upper()}. " + note
    _, loop, period = twin.BOARDS[board]
    motor_twin_scene(scene_props(res["run"]["run_id"], res["signals"], board, {"name": BOARD_NAMES[board], "loop": loop, "period": period, "level": twin.level(board)}, twin.scales(), fault, note))


def _detector(folder, name: str, p: dict) -> None:
    with st.expander("Residual detector", icon=":material/troubleshoot:"):
        st.caption("It compares the machine with its own healthy reference at a constant speed and load. It runs on the upper board, never in the current loop, and it never trips the drive.")
        key = config_hash({"c": name, **{k: p[k] for k in ("speed", "load", "fault", "severity", "phase")}})
        if st.button("Run detector on this point", key="twin_detector_button", icon=":material/troubleshoot:"):
            with st.spinner("Simulating a healthy reference and then the fault…"):
                st.session_state["twin_detector"] = {"key": key, **twin.detector(folder, p["speed"], p["load"], p["fault"], p["severity"], p["phase"])}
        d = st.session_state.get("twin_detector")
        if d is None or d["key"] != key:
            return
        if "unavailable" in d:
            st.info(f"No diagnosis: {d['unavailable']}.", icon=":material/info:")
            return
        badges_row([badge_html(SUGGESTION, "warning", "▲")])
        with st.popover("What it finds at each current", icon=":material/table_chart:"):
            st.dataframe(twin.detector_by_current(), hide_index=True, key="twin_detector_by_current")
            st.caption("Percentages on simulated machines (criterion K18), by i_q. Below 10 A it gives no opinion: there, false alarms reach 26 % of the healthy windows.")
        if d["not_evaluated"]:
            st.info(f"{d['not_evaluated']}." + (" The windows before that are shown." if d["scores"] else f" The mean i_q here is {abs(d['i_q_reference_a']):.1f} A."), icon=":material/visibility_off:")
        if not d["scores"]:
            return
        if d["weak"]:
            st.warning(d["weak"], icon=":material/warning:")
        text = "No change detected." if d["alarm_s"] is None else f"Change detected in the window that ends at {d['alarm_s']:.1f} s."
        st.markdown(f"{text} " + ("No fault was injected." if d["fault_at_s"] is None else f"The fault was injected at {d['fault_at_s']:.1f} s."))
        st.caption(_detector_note(d))
        t, s = zip(*d["scores"])
        fig = go.Figure([go.Scatter(x=t, y=s, mode="lines+markers", name="score", line=dict(color=series_color("electrical")))])
        fig.add_hline(y=1.0, line_dash="dash", line_color=series_color("reference"), annotation_text="alarm")
        st.plotly_chart(style_figure(fig, height=240, x_title="Time (s)", y_title="Score (–)", legend=False), width="stretch", config=PLOTLY_CONFIG, key="twin_detector_chart")


def _detector_note(d: dict) -> str:
    """Which detector answered, and how sure its measured performance is."""
    agree = sum((s > 1) == (b > 1) for (_, s), b in zip(d["scores"], d["thresholds"]))
    if d["kind"] != "network":
        return "Answered by the fixed thresholds: this artifact has no detector network."
    text = f"Answered by the detector network (C code, {d['macs']:,} MAC). The backup thresholds agree in {agree} of {len(d['scores'])} windows."
    f1 = d["f1"]
    if f1:
        w = f1["worst_detection"]
        text += (f" On simulated machines at a constant operating point, its weakest fault is {f1['worst_fault'].replace('_', ' ')}: detected in {100 * w['rate']:.1f} %, with a 95 % interval of {100 * w['low']:.1f} to {100 * w['high']:.1f} %{'; the lower end is below the 90 % asked' if w['low'] < 0.9 else ''}. "
                 f"False alarms: {100 * f1['false_alarm']['rate']:.2f} % of the healthy windows. These are averages over all loads: at low current it finds less, see the table.")
    return text


def _compare_tab() -> None:
    mode = st.segmented_control("Compare", ["Two controllers", "Boards", "Test bench runs"], default="Two controllers", key="twin_compare_mode") or "Two controllers"
    if mode == "Test bench runs":
        motor_twin_bench.compare()
        return
    ctrl, view = st.columns([1, 3], gap="medium")
    if mode == "Boards":
        if twin.missing_core():
            with view:
                empty_state(f"Not available here: the three boards run the C core, and {twin.missing_core()}.")
            return
        with ctrl, st.container(border=True):
            name, folder = _controller("Controller", "twin_boards_controller")
            speed = st.slider("Speed reference (rad/s)", 20, 150, 60, key="twin_boards_speed")
            go_ = st.button("Compare boards", type="primary", key="twin_boards_button", width="stretch", icon=":material/compare_arrows:")
        with view:
            if go_:
                with st.spinner("Simulating three topologies, each board at its own period…"):
                    st.session_state["twin_boards"] = {"speed": speed, "name": name, "runs": twin.topologies(folder, speed, 0.5 + speed / 400)}
            res = st.session_state.get("twin_boards")
            if res is None:
                empty_state("The same controller alone, with an ESP32-S3 that sends the speed reference, and with a Raspberry Pi 5 that plans it. The link delays and losses are assumed: no wiring exists yet.")
                return
            fig = go.Figure()
            for (t, r), role, dash in zip(res["runs"].items(), ("electrical", "mechanical", "vibration"), ("solid", "dash", "dot")):
                fig.add_trace(go.Scatter(x=r["t_s"], y=r["omega_rad_s"], mode="lines", name=TOPOLOGY_TEXT[t], line=dict(color=series_color(role), dash=dash)))
            style_figure(fig, height=380, x_title="Time (s)", y_title="Speed (rad/s)")
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key="twin_boards_chart")
            st.dataframe([{"Topology": TOPOLOGY_TEXT[t], "Final speed error (rad/s)": round(abs(float(np.mean(r["omega_rad_s"][-50:])) - res["speed"]), 3), "Messages sent": r["sent"], "Messages lost": r["lost"], "Trips": ", ".join(r["trips"]) or "none"} for t, r in res["runs"].items()], hide_index=True, width="stretch")
            st.caption(f"SIMULATED · {res['name']} · {res['speed']} rad/s · DC bus: stiff · link: assumed delay, jitter and loss.")
        return
    with ctrl:
        with st.container(border=True):
            a, fa = _controller("First controller", "twin_cmp_a")
            b, fb = _controller("Second controller", "twin_cmp_b", index=1)
            p = _operating_point("twin_cmp", faults=False)
        clicked = st.button("Compare controllers", type="primary", key="twin_compare_button", width="stretch", disabled=a == b, icon=":material/compare_arrows:")
        if a == b:
            st.caption("Choose two different controllers." if len(twin.controllers()) > 1 else "There is only one controller in this installation. Export or train an artifact to compare.")
    with view:
        if clicked:
            with st.spinner("Simulating both controllers with the same motor, noise and load…"):
                args = (p["speed"], p["load"], p["duration"])
                kw = {k: p[k] for k in ("bus", "bus_mf", "brake")}
                st.session_state["twin_compare"] = {"a": twin.run(fa, *args, **kw), "b": twin.run(fb, *args, **kw), "names": (a, b), "p": p}
        res = st.session_state.get("twin_compare")
        if res is None:
            empty_state("Two controllers on the same simulated motor, with the same noise and the same load.")
            return
        rows = [("Speed error, last 50 ms (rad/s)", "speed_error_rad_s"), ("Peak current (A)", "peak_current_a"), ("i_q ripple (A)", "i_q_ripple_a"), ("Current tracking RMS (A)", "tracking_rms_a")]
        st.dataframe([{"Metric": t, res["names"][0]: round(res["a"]["metrics"][k], 3), res["names"][1]: round(res["b"]["metrics"][k], 3)} for t, k in rows], hide_index=True, width="stretch")
        st.plotly_chart(signals_figure(res["a"]["signals"], other=res["b"]["signals"], names=res["names"], bus_row=res["a"]["metrics"]["bus"] != "stiff"), width="stretch", config=PLOTLY_CONFIG, key="twin_compare_chart")
        st.caption(f"SIMULATED · DC bus: {_bus_note(res['a']['metrics'])} · one operating point is an example, not a verdict: the pre-registered comparison over 2,000 conditions is in docs/audit/motor_twin/mt6_r1.md.")


def _targets_tab() -> None:
    st.caption("The support level is computed from evidence files, never declared. No board has been measured, flashed or energized.")
    for c in twin.cards():
        with st.container(border=True):
            st.markdown(f"##### {c['name']}")
            badges_row([badge_html(f"Level: {c['computed']['level']}", "primary", "◆", "Computed from docs/audit/motor_twin/evidence"), *[badge_html(t, "unknown") for t in c["topologies"]]])
            st.markdown(c["role"])
            left, right = st.columns(2, gap="medium")
            with left:
                st.dataframe([{"Step": s["level"], "Reached": "yes" if s["ok"] else "no", "Why": s["reason"]} for s in c["computed"]["steps"]], hide_index=True, width="stretch")
                st.dataframe([{"Interface": i["name"], "State": i["state"], "Note": i["note"]} for i in c["interfaces"]], hide_index=True, width="stretch")
            with right:
                st.dataframe([{"Fact": k.replace("_", " "), "Value": str(f["value"]), "Source": f["source"]} for k, f in c["facts"].items()], hide_index=True, width="stretch")
                panel("Before connecting anything", c["safety"], "warning", "▲")


def _gate_tab() -> None:
    options = {k: v for k, v in twin.controllers().items() if v is not None}
    if not options:
        empty_state("There is no artifact in this installation. Make one with: python -m driveflow.twin export --out workspace/motor_twin/export")
        return
    left, right = st.columns([2, 1])
    name = left.selectbox("Artifact", list(options), key="twin_gate_artifact")
    topology = right.selectbox("Topology", list(TOPOLOGY_TEXT), format_func=TOPOLOGY_TEXT.get, key="twin_gate_topology")
    with st.container(border=True):
        bus = _bus("twin_gate")
    r = twin.gate(options[name], topology, **bus)
    v = r["verdicts"]
    badges_row([badge_html(f"Simulation: {v['simulation']}", *VERDICT_TONE[v["simulation"]]), badge_html(f"Bring-up: {v['bring_up']}", *VERDICT_TONE[v["bring_up"]])])
    st.markdown("**No verdict on this page allows a motor to be energized.** The simulation verdict covers only the simulation checks. The bring-up verdict can only be INCOMPLETE or NO-GO: no board has been timed and no real motor is defined.")
    st.markdown(f"**DC bus:** {r['bus']['text']}.")
    missing = [c for c in r["checks"] if c["status"] != "pass"]
    if missing:
        panel("Not passed", [f"{c['id']}: {c['text']} — {STATUS_TEXT[c['status']]}" for c in missing], "warning", "▲")
    st.dataframe([{"Gate": c["gate"], "ID": c["id"], "Check": c["text"], "Value": c["value"], "Limit": c["limit"], "Status": STATUS_TEXT[c["status"]], "Evidence": c["evidence"] or "—"} for c in r["checks"]], hide_index=True, width="stretch", height=560)
    st.caption(f"SIMULATED · artifact {r['artifact']} · profile {r['profile']} · C sources {r['core_sha256'][:12]}")
    with st.container(border=True):
        st.markdown("**Longer checks run in the queue**")
        a, b = st.columns(2)
        n = a.number_input("Simulated motors", 10, 1000, 200, step=10, key="twin_sweep_n", help="Conditions of the partition `validation`.")
        if a.button("Queue sweep", key="twin_sweep_button", icon=":material/work_history:"):
            _submit(twin.sweep_spec(options[name], int(n)))
        measure = b.checkbox("Measure parity, trips, software in the loop and braking again", key="twin_gate_measure", help="Several minutes.")
        if b.button("Queue gate report", key="twin_gate_button", icon=":material/work_history:"):
            _submit(twin.gate_spec(options[name], topology, measure, **bus))


def _submit(spec) -> None:
    try:
        job = jobs_adapter.submit(spec)
    except SpadeError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    st.success(f"Job {job.job_id} is in the queue. It needs a running worker: see Experiment Runs.", icon=":material/work_history:")


def render() -> None:
    page_header("Design & Control / Motor Twin", "Motor twin: test the controller before the motor",
                "A simulated PMSM drive with its non-idealities, the controller's own C code, three control boards and a go/no-go report.",
                [source_badge_html("simulated"), badge_html("NO MOTOR ENERGIZED", "warning", "▲", "No board has been flashed and no motor has been connected.")])
    tabs = {"Test bench": motor_twin_bench.render_tab, "Simulate": _simulate_tab, "Compare": _compare_tab, "Targets": _targets_tab, "Gate report": _gate_tab}
    for tab, fn in zip(st.tabs(list(tabs)), tabs.values()):
        with tab:
            fn()
