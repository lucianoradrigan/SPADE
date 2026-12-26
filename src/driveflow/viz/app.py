"""SPADE -- Engineering Workbench: Streamlit multipage entry point (guide Sec. 3.2 / 5.1).

Run with either of:
    streamlit run src/driveflow/viz/app.py
    streamlit run src/driveflow/viz/dashboard.py   # legacy command, same app

Native st.navigation (Streamlit >= 1.36). Each page is a thin script in app_pages/ that calls one
render() function in views/ -- the views hold the UI logic and are importable/testable; numerics
stay in the library packages (sim/, control/, models/, ai/, monitoring/, analysis/), reached via
adapters/. The five original macro-phases map onto sections: A -> Simulation (DC Motor, PMSM),
B -> Simulation (VSC / DPC), IA -> AI Diagnostics + Model Registry, TL -> Transfer Learning,
LM -> Monitoring + Alert History.
"""

from pathlib import Path

import streamlit as st

from driveflow.viz.adapters.jobs_adapter import queue_summary
from driveflow.viz.adapters.workspace import workspace_status
from driveflow.viz.theme.css import inject_base_css

PAGES = {
    "Workspace": [
        ("app_pages/overview.py", "Overview", ":material/home:"),
        ("app_pages/experiment_runs.py", "Experiment Runs", ":material/work_history:"),
    ],
    "Simulation": [
        ("app_pages/dc_motor.py", "DC Motor", ":material/electric_bolt:"),
        ("app_pages/pmsm.py", "PMSM / FOC", ":material/radio_button_checked:"),
        ("app_pages/vsc_dpc.py", "VSC / DPC", ":material/power:"),
        ("app_pages/dcdc_converters.py", "DC-DC Converters", ":material/bolt:"),
        ("app_pages/plecs_plant_studio.py", "PLECS Plant Studio", ":material/schema:"),
    ],
    "Design & Control": [
        ("app_pages/tuning_studio.py", "Tuning Studio", ":material/tune:"),
        ("app_pages/rl_lab.py", "RL Lab", ":material/smart_toy:"),
        ("app_pages/motor_twin.py", "Motor Twin", ":material/view_in_ar:"),
    ],
    "Intelligence": [
        ("app_pages/ai_diagnostics.py", "AI Diagnostics", ":material/psychology:"),
        ("app_pages/edge_deployment.py", "Edge Deployment", ":material/developer_board:"),
        ("app_pages/transfer_learning.py", "Transfer Learning", ":material/sync_alt:"),
        ("app_pages/model_registry.py", "Model Registry", ":material/inventory_2:"),
        ("app_pages/assistant.py", "Assistant", ":material/forum:"),
    ],
    "Operations": [
        ("app_pages/monitoring.py", "Monitoring", ":material/monitor_heart:"),
        ("app_pages/alert_history.py", "Alert History", ":material/list_alt:"),
    ],
    "Help": [
        ("app_pages/documentation.py", "Documentation", ":material/menu_book:"),
        ("app_pages/algorithm_guide.py", "Algorithm Guide", ":material/alt_route:"),
    ],
}


def _sidebar_status() -> None:
    status = workspace_status()
    with st.sidebar:
        st.caption("SPADE · Engineering Workbench")
        n_ok = sum(1 for c in status["checks"] if c["ok"])
        icon = ":material/check_circle:" if n_ok == len(status["checks"]) else ":material/warning:"
        st.caption(f"{icon} {n_ok}/{len(status['checks'])} workspace checks pass · data source: simulation only · v{status['version']}")
        jobs = queue_summary()
        if jobs.get("error"):
            st.caption(":material/warning: Jobs: store unavailable")
        else:
            st.caption(f":material/work_history: Jobs: {jobs['running']} running · {jobs['queued']} queued · {jobs['workers']} worker(s)")
        st.page_link("app_pages/experiment_runs.py", label="Open queue", icon=":material/list:")


APP_ICON = Path(__file__).parent / "assets" / "app_icon.png"


def main() -> None:
    st.set_page_config(page_title="SPADE · Engineering Workbench", layout="wide", page_icon=str(APP_ICON))  # a local file: a :material/ icon is fetched from fonts.gstatic.com (AI-N87)
    inject_base_css()
    # v0.3.1: the folder is app_pages/, not pages/. Streamlit treats a pages/ folder next to the main script as the old
    # multipage mode until st.navigation is first called, so the first URL opened directly after a server start
    # (/assistant) ran the page without this script: flat menu, narrow layout. Each URL is fixed explicitly (url_path).
    nav = {section: [st.Page(path, title=title, icon=icon, url_path=Path(path).stem, default=(path == "app_pages/overview.py"))
                     for path, title, icon in items] for section, items in PAGES.items()}
    page = st.navigation(nav, position="sidebar", expanded=True)
    _sidebar_status()
    page.run()
    # plan 2026-12-19 (F5): the floating assistant panel on every page but the Assistant's own
    from driveflow.viz.components.assistant_dock import render_dock

    render_dock(getattr(page, "url_path", ""))


if __name__ == "__main__":
    main()
