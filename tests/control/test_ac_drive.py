"""The AC drive of RL Lab: published values, exact step, the MPCs against brute force, agents that learn, the job and the page."""

import dataclasses
import json
import math
from pathlib import Path

import gymnasium as gym
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env
from streamlit.testing.v1 import AppTest

import driveflow.envs  # noqa: F401  (registers the IDs)
from driveflow.control.ac_drive import benchmark as bm
from driveflow.control.ac_drive import plant as pl
from driveflow.control.ac_drive import runner
from driveflow.control.ac_drive.env import OBS, TRIP_REWARD, DriveEnvBatch
from driveflow.control.ac_drive.mpc import CcsMpc, FcsMpc, Foc
from driveflow.control.ac_drive.objective import PRESETS, StageCost
from driveflow.control.ac_drive.policy import Policy, PolicyDefinition
from driveflow.runs.schemas import ExperimentSpec, SpadeError
from driveflow.twin.plant import pmsm

pytestmark = pytest.mark.control
APP_PATH = str(Path(__file__).resolve().parents[2] / "src" / "driveflow" / "viz" / "app.py")
D, M = pl.load_drive("finite"), pl.load_drive("continuous")


# --------------------------------------------------------------------------- drive
def test_the_drive_has_the_published_values_and_says_where_each_one_comes_from():
    assert (D.pole_pairs, D.r_s, D.l_d, D.l_q, D.psi_p, D.i_max, D.rated_torque) == (3, 18e-3, 370e-6, 1200e-6, 66e-3, 240, 130)      # arXiv:2003.06268, table III
    assert (D.v_dc, D.t_s, D.t_interlock) == (300, 50e-6, 3.3e-6)                                                                       # table IV; arXiv:1911.12065, table I
    assert D.f_sw == 4e3 and M.t_s == 1 / (2 * M.f_sw)                                                                                     # Siemens PM240-2, below 75 kW; two decisions per carrier period
    assert dataclasses.replace(M, t_s=D.t_s) == D
    c = pl.config()
    for part in ("motor", "inverter", "operation"):
        for k, v in c[part].items():
            assert v["source"].startswith(("[H20]", "[B20]", "[S17]", "1/(2 f_sw)", "assumed")) and v["unit"] and v["label"], k
    assert float(np.hypot(*pl.mtpa(D, D.rated_torque))) < D.i_max                                 # the rated torque fits in the largest current


@pytest.mark.parametrize("D", [D, M], ids=["50us", "125us"])
@pytest.mark.parametrize("rpm", [200.0, 1000.0, 2000.0])
def test_the_step_is_the_solution_of_the_twins_equations(rpm, D):
    w = float(D.omega_e(rpm))
    phi, g, e = (x[0] for x in pl.step_matrices(D, w))
    i, u, theta = np.array([-80.0, 120.0]), np.array([-90.0, 60.0]), 0.7
    p = dict(r_s=D.r_s, l_d=D.l_d, l_q=D.l_q, psi_p=D.psi_p, pole_pairs=D.pole_pairs, j=1e15, b=0.0, t_load_nm=0.0, ripple_nm=0.0, ripple_phase_rad=0.0)
    ref = pmsm.rk4_step((i[0], i[1], w / D.pole_pairs, theta), pl.rotate(u, theta), p, D.t_s, substeps=100)
    assert phi @ i + g @ u + e == pytest.approx(np.array(ref[:2]), abs=1e-6)


def test_mtpa_is_the_least_current_for_a_torque():
    for t in (20.0, 80.0, -130.0):
        i_d, i_q = pl.mtpa(D, t)
        assert D.torque(i_d, i_q) == pytest.approx(t, rel=1e-3)
        grid = np.linspace(-240, 0, 4001)
        need = np.hypot(grid, t / (1.5 * D.pole_pairs * (D.psi_p + (D.l_d - D.l_q) * grid)))
        assert np.hypot(i_d, i_q) == pytest.approx(need.min(), rel=2e-3)


def test_a_command_acts_one_period_later_and_the_interlocking_time_costs_voltage():
    b = pl.DriveBatch(1, "continuous")
    b.reset(D.omega_e(1000.0))
    b.step([[0.0, 100.0]])
    assert b.pending[0] == pytest.approx([0.0, 100.0]) and np.all(b.applied == 0)
    b.i[:] = [-60.0, 90.0]
    b.step([[0.0, 0.0]])
    lost = b.applied[0] - b.u_dq[0]
    assert 2.0 < np.hypot(*lost) < 5.6 and lost @ np.array([-60.0, 90.0]) > 0                   # 300 V · 3.3 µs · 4 kHz = 4 V per leg, against the current
    b.step([[500.0, 0.0]])
    assert np.hypot(*b.pending[0]) == pytest.approx(D.v_dc / math.sqrt(3))                        # the inverter's circle
    legs = pl.interlock_average(np.array([1.0, 0.0, 1.0]), np.array([0.0, 1.0, 1.0]), np.array([10.0, 10.0, -5.0]), 0.066)
    assert legs == pytest.approx([0.934, 0.0, 1.0])                                               # positive current: turning on is late, turning off is not


# --------------------------------------------------------------------------- cost and MPC
def test_the_cost_is_its_formula():
    c = StageCost(current=1.0, torque=0.5, copper=0.1, effort=0.02, field=3.0)
    i, ref = np.array([[24.0, 48.0]]), np.array([[-24.0, 96.0]])
    t = c.terms(D, i, ref, np.array([50.0]), np.array([1 / 3]))
    assert t["current"][0] == pytest.approx(0.08) and t["copper"][0] == pytest.approx(0.005) and t["effort"][0] == pytest.approx(0.02 / 3) and t["field"][0] == pytest.approx(0.03)
    assert t["torque"][0] == pytest.approx(0.5 * ((50 - 4.5 * (0.066 - 0.00083 * 24) * 48) / 130) ** 2) and t["limit"][0] == 0
    assert c(D, i, ref, np.array([50.0]), np.array([1 / 3]))[0] == pytest.approx(sum(v[0] for v in t.values()))
    assert "n_{sw}" in c.latex("finite") and "u_{dq}^{prev}" in c.latex("continuous") and "T^{*}" not in StageCost().latex("finite")
    for bad in ({"current": 0.0}, {"copper": -1.0}, {"effort": float("nan")}, {"current": True}):
        with pytest.raises(ValueError):
            StageCost(**bad)


def _situations(kind, n=25):
    env = DriveEnvBatch(n, kind, seed=5)
    rng = np.random.default_rng(1)
    for _ in range(6):
        env.step(rng.integers(8, size=n) if kind == "finite" else rng.uniform(-100, 100, (n, 2)))
    return [env.measurement(j) for j in range(n)]


@pytest.mark.parametrize("preset", list(PRESETS))
def test_the_fcs_mpc_finds_the_state_that_the_plant_confirms(preset):
    """Every state is really applied to a copy of the plant: the chosen one has the least cost."""
    cost = StageCost.preset(preset)
    mpc = FcsMpc(D, cost, 1)
    for m in _situations("finite"):
        real = []
        for a in range(8):
            b = pl.DriveBatch(1, "finite")
            b.reset(m["omega_e"], m["i"][None], m["theta"])
            b.pending, b.applied = m["pending"][None].copy(), m["applied"][None].copy()
            b.step([a])
            b.step([a])
            real.append(float(cost(D, b.i, m["i_ref"][None], np.array([m["t_ref"]]), np.array([np.abs(pl.STATES[a] - m["pending"]).sum() / 3]))[0]))
        chosen = mpc.act(m)
        assert mpc.last == pytest.approx(real, abs=1e-9) and real[chosen] == pytest.approx(min(real), abs=1e-12)


@pytest.mark.parametrize("preset", list(PRESETS))
def test_the_ccs_mpc_is_not_worse_than_a_search_and_respects_the_circle(preset):
    cost = StageCost.preset(preset)
    mpc = CcsMpc(M, cost, 1, passes=6)
    angle, size = np.meshgrid(np.linspace(0, 2 * np.pi, 121), np.linspace(0, 1, 31))
    grid = np.stack([size * np.cos(angle), size * np.sin(angle)], axis=-1).reshape(-1, 2) * D.v_max
    for m in _situations("continuous"):
        mpc.reset()
        mpc.act(m)
        u = mpc.last["voltages"][0]
        assert np.hypot(*u) <= D.v_max + 1e-6
        i0 = mpc.model.next(m["i"], m["pending"] + mpc._dead_time(m["i"], m["theta"]))
        found = cost(D, mpc.model.next(i0, grid), m["i_ref"], m["t_ref"], ((grid - m["pending"]) ** 2).sum(axis=1) / D.v_max**2).min()
        if preset != "torque_loss":                             # convex: the solution is the best point of the circle
            assert mpc.last["cost"] <= found + 1e-4
        else:                                                   # the torque makes it non-convex: a local solution, never worse than doing nothing
            nothing = float(cost(D, mpc.model.next(i0, np.zeros(2)), m["i_ref"], m["t_ref"], (m["pending"] ** 2).sum() / D.v_max**2))
            assert mpc.last["cost"] <= nothing + 1e-9


def test_the_controllers_without_training_follow_the_torque_and_the_loss_cost_finds_mtpa():
    cost = StageCost.preset("current")
    s = bm.summary(bm.run(runner.model_controllers(cost, 1, 5), cost, bm.GRID[:3]))
    for name, limit in (("FCS-MPC", 5.0), ("CCS-MPC", 0.5), ("FOC", 1.0)):
        n = s[name]["nominal"]
        assert n["trips"] == 0 and n["steps_settled"] == 9 and n["torque_error_steady_nm"] < limit and n["settling_ms"] < 2.5, name
    assert s["CCS-MPC"]["nominal"]["switching_khz"] == s["FOC"]["nominal"]["switching_khz"] == pytest.approx(4.0)
    loss = StageCost.preset("torque_loss")
    r = bm.episode("continuous", bm.controller(CcsMpc(M, loss, 5)), {"motor": "nominal", "speed_rpm": 1000.0}, loss)
    assert r["torque_error_steady_nm"] < 1.0 and r["current_error_steady_a"] < 2.0               # nobody gave it the current reference


def test_the_effort_weight_lowers_the_switching_frequency():
    def khz(w):
        c = StageCost(effort=w)
        return bm.episode("finite", bm.controller(FcsMpc(D, c, 1)), {"motor": "nominal", "speed_rpm": 1000.0}, c)["switching_khz"]

    assert khz(0.002) < 0.7 * khz(0.0)


def test_a_long_cost_is_written_in_two_lines():
    """Five terms in one line passed the right edge of their box."""
    long, short = StageCost.preset("torque_loss").latex("finite"), StageCost.preset("current_effort").latex("finite")
    assert long.count(r"\\") == 1 and long.startswith(r"\begin{aligned}") and long.endswith(r"\end{aligned}")
    assert r"\begin" not in short and all(f"{w:g}" in long for w in (0.01, 0.002, 10))


@pytest.mark.parametrize("preset", ["current_effort", "torque_loss"])
def test_the_costs_for_training_keep_an_industrial_switching_frequency(preset):
    """At most 4 kHz on average at every speed: what an industrial IGBT drive of this power uses."""
    c = StageCost.preset(preset)
    rows = bm.run({"FCS-MPC": runner.model_controllers(c, 1, 5)["FCS-MPC"]}, c, bm.GRID[:3])["FCS-MPC"]
    assert all(r["outcome"] == "completed" and 0.5 < r["switching_khz"] <= 4.0 for r in rows), [r["switching_khz"] for r in rows]
    assert next(iter(PRESETS)) == "current_effort"                                               # the first of the menu


def test_each_kind_has_its_own_time_step_in_the_results():
    c = StageCost()
    a, b = (bm.episode(k, mk(), {"motor": "nominal", "speed_rpm": 1000.0}, c) for k, mk in (runner.model_controllers(c, 1, 5)[n] for n in ("FCS-MPC", "CCS-MPC")))
    assert (a["t_s"], b["t_s"]) == (50e-6, 125e-6)
    assert a["t_s"] * len(a["signals"]["torque"]) == pytest.approx(0.04) == b["t_s"] * len(b["signals"]["torque"])


def test_a_trip_ends_the_episode_and_is_reported():
    c = StageCost()
    r = bm.episode("continuous", lambda env: np.array([-D.v_max, D.v_max]), {"motor": "nominal", "speed_rpm": 500.0}, c)
    assert r["outcome"] == "overcurrent trip" and len(r["signals"]["torque"]) < 800 and None not in [r["mean_cost"]]
    s = bm.summary({"x": [r]})["x"]["nominal"]
    assert s["trips"] == 1 and s["mean_cost"] is None and s["steps"] == 3


@pytest.mark.parametrize("bad", [0, 4])
def test_horizons_are_bounded(bad):
    with pytest.raises(ValueError):
        FcsMpc(D, StageCost(), bad)
    with pytest.raises(ValueError):
        CcsMpc(M, StageCost(), 11 if bad else 0)


# --------------------------------------------------------------------------- environment
@pytest.mark.parametrize("action_set", ["continuous", "finite"])
def test_the_gymnasium_environment_keeps_its_contract(action_set):
    env = gym.make(runner.ENV_ID, action_set=action_set)
    check_env(env.unwrapped, skip_render_check=True)
    traces = []
    for _ in range(2):
        env.action_space.seed(3)
        obs, info = env.reset(seed=11, options={"speed_rpm": 1500.0, "torque_ref_nm": 60.0})
        assert info["speed_rpm"] == pytest.approx(1500) and info["torque_ref_nm"] == 60 and obs.shape == (len(OBS[action_set]),)
        rows = [obs]
        for _ in range(40):
            obs, r, term, trunc, info = env.step(env.action_space.sample())
            assert r == (TRIP_REWARD if term else pytest.approx(-sum(info["reward_terms"].values())))
            rows.append(np.append(obs, r))
            if term or trunc:
                break
        traces.append(rows)
    assert len(traces[0]) == len(traces[1]) and all(np.array_equal(a, b) for a, b in zip(*traces))
    env.close()


def test_the_observation_has_no_motor_parameter():
    a, b = (DriveEnvBatch(4, "finite", seed=2, plant=D.scaled(l_q=f)).reset() for f in (1.0, 0.6))
    assert np.array_equal(a, b)


# --------------------------------------------------------------------------- policies and agents
def test_the_policy_definition_checks_and_explains_itself():
    p = PolicyDefinition("dqn", (128, 128), "relu")
    assert p.kind == "finite" and p.parameters == 16 * 128 + 129 * 128 + 129 * 8 and "arg\\max" in p.latex()
    linear = PolicyDefinition("ppo", ())
    assert linear.parameters == 22 and "K\\,s + b" in linear.latex() and "mathcal{N}" in linear.latex()
    for bad in ({"algorithm": "sac"}, {"algorithm": "ppo", "hidden": (300,)}, {"algorithm": "ppo", "hidden": (8, 8, 8, 8)}, {"algorithm": "dqn", "gamma": 1.0},
                {"algorithm": "dqn", "eps_start": 0.1, "eps_end": 0.5}, {"algorithm": "ppo", "sigma_start": 0.0}, {"algorithm": "ppo", "activation": "sin"}):
        with pytest.raises(ValueError):
            PolicyDefinition(**bad)


@pytest.mark.parametrize("definition,steps", [(PolicyDefinition("dqn", (128, 128), "relu"), 200_000), (PolicyDefinition("ppo", ()), 330_000)])
def test_the_agents_learn_and_repeat_with_the_same_seed(definition, steps):
    from driveflow.control.ac_drive.agents import train

    policy, h = train(definition, StageCost(), steps, seed=0)
    assert len(h["eval_reward"]) == 20 and h["eval_reward"][-1] > 0.6 * h["eval_reward"][0] and h["eval_reward"][-1] > -0.12      # rewards are negative
    again, h2 = train(definition, StageCost(), 25_000, seed=0)
    twice, h3 = train(definition, StageCost(), 25_000, seed=0)
    assert h2["eval_reward"] == pytest.approx(h3["eval_reward"], rel=1e-3)
    assert Policy(json.loads(json.dumps(policy.data))).act(np.zeros(definition.sizes[0])) == pytest.approx(policy.act(np.zeros(definition.sizes[0])))


def test_the_page_shows_q_in_the_units_of_the_cost():
    """The network learns ten times the reward; the page says r = -l, so its Q is the return of that r."""
    from driveflow.control.ac_drive.agents import REWARD_SCALE, train
    from driveflow.viz.adapters import ac_drive_adapter as aa

    policy, _ = train(PolicyDefinition("dqn", (32, 32), "relu"), StageCost(), 100_000, seed=0)
    v = aa.policy_view(policy, 0.0, 80.0, 1000.0)
    env = DriveEnvBatch(1, "finite")
    env.sim.reset(D.omega_e(1000.0), np.array(pl.mtpa(D, 0.0))[None], 0.3)
    env.set_reference(np.array([80.0]))
    assert v["q"] == pytest.approx((policy.output(env.observe())[0] / REWARD_SCALE).tolist()) and v["chosen"] == int(np.argmax(v["q"]))
    assert -6.0 < max(v["q"]) < 0.0                                                               # about 0.35 per period at first, discounted with 0.9


# --------------------------------------------------------------------------- job and page
def _params(**k):
    return {"env_id": runner.ENV_ID, "steps": 20_000, "cost": PRESETS["current"][1], "policy": {"hidden": [], "gamma": 0.9}, "fcs_horizon": 1, "ccs_horizon": 5, **k}


@pytest.mark.parametrize("algorithm,change,reason", [
    ("ddpg", {}, "algorithm"), ("ppo", {"steps": 10}, "steps"), ("ppo", {"cost": {"current": 0.0}}, "tracking"), ("dqn", {"fcs_horizon": 9}, "fcs_horizon"), ("ppo", {"policy": {"layers": 3}}, "layers")])
def test_a_wrong_job_is_rejected_with_the_reason(algorithm, change, reason):
    from driveflow.jobs.service import JobService

    with pytest.raises(SpadeError, match=reason):
        JobService().submit(ExperimentSpec.create("rl_training", algorithm=algorithm, seed=0, params=_params(**change)))


def _text(at):
    return " ".join(str(e.value) for kind in ("markdown", "caption", "info", "warning", "error", "success", "latex") for e in at.get(kind))


def test_the_page_from_the_cost_to_the_benchmark():
    from driveflow.jobs.worker import Worker
    from driveflow.runs.store import workspace_root
    from driveflow.viz.adapters import ac_drive_adapter as aa
    from driveflow.viz.adapters import rl_adapter as ra
    from tests.streamlit_compat import chart_keys

    at = AppTest.from_file(APP_PATH, default_timeout=300)
    at.run()
    at.switch_page("app_pages/rl_lab.py").run()
    at.selectbox(key="rl_env").set_value(runner.ENV_ID).run()
    assert not at.exception and "Brusa HSM16.17.12-C01" in _text(at) and "No simulation has been executed" in _text(at)
    at.selectbox(key="ac_cost").set_value("torque_loss").run()
    assert "T^{*}-T" in _text(at) and "no current reference" in _text(at)
    at.button(key="ac_model_run").click().run()
    assert not at.exception and {"ac_model_chart", "ac_vector_costs"} <= chart_keys(at) and "FCS-MPC at 1000 rpm: completed" in _text(at)
    at.selectbox(key="ac_cost").set_value("custom").run()
    at.number_input(key="ac_w_current").set_value(0.0).run()
    assert not at.exception and "needs a tracking term" in _text(at) and at.button(key="ac_start").disabled
    at.number_input(key="ac_w_current").set_value(2.0).run()
    at.radio(key="ac_algo").set_value("ppo").run()
    at.selectbox(key="ac_net_ppo").set_value("custom").run()
    at.text_input(key="ac_layers_ppo").set_value("a, b").run()
    assert not at.exception and "integers separated by commas" in _text(at) and at.button(key="ac_start").disabled
    at.selectbox(key="ac_net_ppo").set_value("linear").run()
    assert "22 parameters" in _text(at)
    at.number_input(key="ac_steps_ppo").set_value(20).run()
    at.button(key="ac_start").click().run()
    assert not at.exception and any("Queued as job" in s.value for s in at.success)
    Worker(workspace_root()).serve(once=True, poll_s=0.05)
    at.button(key="ac_refresh").click().run()
    assert not at.exception
    run = aa.runs()[0]
    assert run.status == "completed" and run.origin == "SIMULATED" and ra.runs() == []            # the converter tabs do not list it
    b = aa.benchmark(run)
    assert list(b["summary"]) == ["PPO", "FCS-MPC", "CCS-MPC", "FOC"] and b["cost"]["current"] == 2.0 and b["status"] == "policy candidate -- not a default"
    assert {f"ac_eval_reward_{run.run_id}", f"ac_policy_{run.run_id}", f"ac_chart_{run.run_id}"} <= chart_keys(at)
    gains = next(d.value for d in at.dataframe if "Input" in getattr(d.value, "columns", []))
    assert len(gains) == len(OBS["continuous"]) + 1
    assert at.multiselect(key=f"ac_signals_{run.run_id}").value == ["CCS-MPC", "PPO"]
    at.selectbox(key="ac_motor").set_value("saturated q axis (L_q × 0.6)").run()
    assert not at.exception and "converted" not in _text(at) and "with a saturated axis the torque misses it" in _text(at)
    at.multiselect(key=f"ac_signals_{run.run_id}").set_value([]).run()
    assert not at.exception and "Choose at least one controller" in _text(at)
    at.selectbox(key="rl_env").set_value("SPADE/Buck-v0").run()
    assert not at.exception and "No evaluated episode yet." in _text(at)
    for word in ("best", "winner", "better", "worse", "live", "real time", "hardware verified", "production ready"):
        assert f" {word} " not in f" {_text(at).lower()} ", word
