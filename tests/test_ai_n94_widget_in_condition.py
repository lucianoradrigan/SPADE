"""AI-N94: a widget inside the condition of a comprehension is created once per item, with one key. With two
runs the page stopped with StreamlitDuplicateElementKey as soon as the selected run was not the first."""

import ast
from pathlib import Path

from driveflow.jobs.worker import Worker
from driveflow.runs.store import workspace_root
from driveflow.viz.adapters import rl_adapter as ra
from tests.test_rl_lab_page import _open

VIEWS = Path(__file__).resolve().parents[1] / "src" / "driveflow" / "viz"
WIDGETS = {"selectbox", "radio", "slider", "select_slider", "multiselect", "number_input", "text_input", "checkbox", "toggle", "button", "segmented_control"}


def test_no_widget_is_created_in_the_condition_of_a_comprehension():
    found = []
    for path in sorted(VIEWS.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            for test in (t for g in getattr(node, "generators", []) for t in g.ifs):
                found += [f"{path.name}:{c.lineno}" for c in ast.walk(test) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr in WIDGETS]
    assert not found


def test_rl_lab_shows_the_older_of_two_training_runs():
    for seed in (0, 1):
        ra.submit("SPADE/Buck-v0", "ddpg", 1, seed, None, None, 1)
        Worker(workspace_root()).serve(once=True, poll_s=0.05)
    runs = [r.run_id for r in ra.runs()]
    assert len(runs) == 2
    at = _open()
    at.selectbox(key="rl_run").set_value(runs[1]).run()
    assert not at.exception and at.session_state["rl_selected_run"] == runs[1]
