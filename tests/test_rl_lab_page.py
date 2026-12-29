"""Design & Control / RL Lab (expansion task E8): reward preview only after a real episode, a real
training job through the worker, playback of recorded episodes, the benchmark and the blocked default."""

import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from driveflow.jobs.worker import Worker
from driveflow.runs.store import workspace_root
from driveflow.viz.adapters import rl_adapter as ra
from tests.streamlit_compat import chart_keys

APP_PATH = str(Path(__file__).resolve().parents[1] / "src" / "driveflow" / "viz" / "app.py")


def _open():
    at = AppTest.from_file(APP_PATH, default_timeout=300)
    at.run()
    at.switch_page("app_pages/rl_lab.py").run()
    assert not at.exception
    return at


def _text(at):
    return " ".join(e.value for kind in ("markdown", "caption", "info", "warning", "error", "success") for e in at.get(kind))


def test_empty_states_and_reward_preview():
    at = _open()
    text = _text(at)
    assert "No evaluated episode yet." in text and "No simulation has been executed for this configuration." in text
    at.button(key="rl_preview").click().run()
    assert not at.exception
    table = next(d.value for d in at.dataframe if "Sum of weighted penalties" in getattr(d.value, "columns", []))
    assert set(table["Term"]) == {"tracking", "overcurrent", "action_rate"}
    assert "Baseline: PI (BuckVoltageController)" in _text(at)


def test_dqn_asks_for_a_discretization():
    at = _open()
    at.radio(key="rl_algo").set_value("dqn").run()
    assert at.slider(key="rl_levels").value == 11 and "11 discrete actions" in _text(at)


def test_training_job_end_to_end_and_blocked_default():
    at = _open()
    at.number_input(key="rl_episodes").set_value(2).run()
    at.number_input(key="rl_eval_every").set_value(1).run()
    at.button(key="rl_start").click().run()
    assert any("Queued as job" in s.value for s in at.success)
    Worker(workspace_root()).serve(once=True, poll_s=0.05)
    at.button(key="rl_refresh").click().run()
    assert not at.exception
    keys = chart_keys(at)
    run_id = ra.runs()[0].run_id
    assert {f"rl_reward_{run_id}", f"rl_loss_{run_id}", f"rl_viol_{run_id}", f"rl_pb_fig_{run_id}"} <= keys
    bench = next(d.value for d in at.dataframe if "Median tracking RMSE (V)" in getattr(d.value, "columns", []))
    assert set(bench["Controller"]) == {"RL (DDPG)", "PI (BuckVoltageController)"}
    assert at.button(key=f"rl_gate_{run_id}_approve").disabled
    at.button(key=f"rl_save_{run_id}").click().run()
    assert any("Nothing was deployed" in s.value for s in at.success)


def test_the_converter_benchmark_has_the_mpc_and_the_chosen_training_settings():
    at = _open()
    at.selectbox(key="rl_env").set_value("SPADE/Vsc-v0").run()
    at.number_input(key="rl_vsc_limit").set_value(134.0).run()
    assert any("[-134, -134] … [134, 134]" in c.value for c in at.caption)      # the page states the bounds the agent will have
    at.radio(key="rl_vsc_load").set_value("Random, 4 to 20 Ω").run()
    at.number_input(key="rl_episodes").set_value(1).run()
    at.number_input(key="rl_eval_every").set_value(1).run()
    at.button(key="rl_start").click().run()
    assert not at.exception
    Worker(workspace_root()).serve(once=True, poll_s=0.05)
    at.button(key="rl_refresh").click().run()
    assert not at.exception
    run = ra.runs()[0]
    b = ra.benchmark(run)
    assert set(b["summary"]) == {"RL (DDPG)", "DPC v3", "DPC v4", "MPC (5-step)"}
    assert b["env_kwargs"] == {"voltage_limit_v": 134.0, "load_resistance_ohm": None, "load_range_ohm": [4.0, 20.0]}
    assert b["summary"]["MPC (5-step)"]["median_tracking_rmse"] < 0.5
    assert f"rl_err_{run.run_id}" in chart_keys(at) and "voltage_limit_v = 134.0" in _text(at)
    assert f"rl_signals_{run.run_id}" in chart_keys(at)
    s = ra.signal_traces(b, 0)
    assert set(s) == set(b["summary"]) and at.multiselect(key=f"rl_sig_{run.run_id}").value == ["MPC (5-step)", "RL (DDPG)"]
    mpc = s["MPC (5-step)"]
    assert len(mpc["t_ms"]) == len(mpc["output_v"]) == 500 and mpc["reference_v"] == s["DPC v4"]["reference_v"]
    assert max(abs(x) for x in mpc["action"]) <= 134.0                          # the action that the plant received, after the limit
    assert max(abs(v - r) for v, r in zip(mpc["output_v"][250:], mpc["reference_v"][250:])) < 1.0
    layout = json.loads(next(c.proto.spec for c in at.get("plotly_chart") if f"rl_signals_{run.run_id}" in c.proto.id))["layout"]
    assert layout["yaxis"]["range"][0] < -49 and layout["yaxis"]["range"][1] > 49 and layout["yaxis2"]["range"] == layout["yaxis"]["range"]   # the whole curve, one scale
    at.multiselect(key=f"rl_sig_{run.run_id}").set_value([]).run()
    assert not at.exception and "Choose at least one controller" in _text(at)


def test_the_default_converter_training_sends_no_setting():
    at = _open()
    at.selectbox(key="rl_env").set_value("SPADE/Vsc-v0").run()
    at.button(key="rl_start").click().run()
    from driveflow.jobs.service import JobService

    s = JobService()
    params = s.experiment(max(s.list(), key=lambda j: j.queued_at)).params
    assert params["env_id"] == "SPADE/Vsc-v0" and "env_kwargs" not in params
