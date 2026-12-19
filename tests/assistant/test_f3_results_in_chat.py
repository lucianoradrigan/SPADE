"""Plan 2026-12-19, F3: the result of a finished simulation in the chat. Metrics computed in Python (SPADE's own
definitions) checked against the DC motor's analytic steady state (B3: a converged quantity, not another discretisation);
the summary holds no number outside its card; the whole path (proposal, yes, worker, result) through the real tools."""

import pandas as pd
import pytest

from driveflow.assistant import catalog, objective, results_card as rc, tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, GUARDS_OFF, Agent
from driveflow.datagen.runner import run_scenario
from driveflow.datagen.scenario import Scenario

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS
COND = {"plant_config_id": "dc_perm_ex_v2", "controller_type": "PI", "omega_ref_rad_s": 100.0, "load_torque_nm": 2.0, "duration_s": 1.0}


@pytest.fixture(scope="module")
def dc_run():
    return pd.DataFrame(run_scenario(Scenario(scenario_id="f3", **COND)))


def test_guard_on_in_config_off_in_library():
    assert DEFAULT_GUARDS["results_in_chat"] and not GUARDS_OFF["results_in_chat"]


def test_dc_metrics_against_the_analytic_steady_state(dc_run):
    """With integral action the speed settles at the reference, and the electrical torque psi_e * i balances the static load
    T_L = a + b*w + c*w^2 of runner.build_plant (a = 0.01 + load, b = 0.05, c = 0 for the stock motor): i_ss = T_L / psi_e."""
    from driveflow.sim.motors.dc_permanently_excited_motor import DcPermanentlyExcitedMotor as M

    m = rc.metrics_of(dc_run, COND)["metrics"]
    psi_e = M._default_motor_parameter["psi_e"]
    w = COND["omega_ref_rad_s"]
    i_ss = (0.01 + COND["load_torque_nm"] + 0.05 * w) / psi_e
    assert m["final_value"]["value"] == pytest.approx(w, rel=0.01)
    assert m["steady_state_error"]["value"] <= 0.01 * w
    assert m["steady_current"]["value"] == pytest.approx(i_ss, rel=0.02)
    assert m["settling_time"]["criterion"] == "2 % band"
    assert {"rise_time", "settling_time", "overshoot", "steady_state_error", "max_current"} <= set(m)
    assert 0 < m["rise_time"]["value"] < m["settling_time"]["value"] < COND["duration_s"]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_summary_has_no_number_outside_the_card_and_two_to_four_sentences(dc_run, lang):
    c = rc.card("job-x", None, [(COND, dc_run, None)], lang)
    assert c["summary"] and not rc.numbers_outside(c["summary"], c)
    n = len([x for x in c["summary"].replace("2 %", "2%").split(". ") if x.strip()])
    assert 2 <= n <= 4
    assert "SIMULA" in c["summary"] and "SIMULATED" in c["title"] and "job-x" in c["summary"]
    assert len(c["plots"]) == 2 and all(len(p["x"]) <= rc.MAX_POINTS for p in c["plots"])
    assert [a["kind"] for a in c["actions"]] == ["runs", "open_page", "repeat"]


def test_limits_touched_are_reported(dc_run):
    tight = {**COND, "dc_limit_overrides": {"i": 100.0}}
    r = rc.metrics_of(dc_run, tight)
    assert r["limits_touched"] == ["current 100 A"]
    assert "100 A" in rc.summary(r, "en")


def test_other_plants_have_metrics():
    for cond in ({"plant_config_id": "buck_v1", "controller_type": "PI", "duration_s": 0.01},
                 {"plant_config_id": "pmsm_v1", "controller_type": "FOC_MTPA", "pmsm_current_ref_a": 50.0, "duration_s": 0.01},
                 {"plant_config_id": "vsc_dpc_v1", "controller_type": "DPC", "duration_s": 0.01}):
        df = pd.DataFrame(run_scenario(Scenario(scenario_id="f3o", **cond)))
        c = rc.card("job-y", None, [(cond, df, None)], "en")
        assert c["metrics"] and c["plots"] and not rc.numbers_outside(c["summary"], c), cond["plant_config_id"]


def test_a_failed_run_is_told_in_plain_words():
    c = rc.card("job-z", None, [({}, None, "Traceback (most recent call last): ValueError")], "es")
    assert c["summary"] == rc.FAILED["es"].format(job="job-z") and "Traceback" not in str(c)


# --------------------------------------------------------------------------------------------- the whole path
OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
       {"op": "set", "field": "omega_ref_rad_s", "value": 80, "unit": "rad/s"}, {"op": "set", "field": "duration_s", "value": 0.3, "unit": "s"}]


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


def test_proposal_yes_worker_and_result_card_in_the_chat(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path))
    from driveflow.jobs.worker import Worker
    from driveflow.runs.store import workspace_root

    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=OPS)),
                                                           reply("", call("propose_experiments")), reply("Listo."), reply("Listo.")]}, strict=False),
              ALL, guards=DEFAULT_GUARDS)
    a.user_turn("haz girar el motor de continua a 80 rad/s por 0,3 s")
    a.user_turn("sí", confirmed_how="typed: sí")
    assert len(a.state.jobs) == 1
    Worker(workspace_root()).serve(once=True, poll_s=0.05)
    ups = a.job_updates()
    assert len(ups) == 1
    card = next(c for c in ups[0]["cards"] if c["tool"] == "result")
    assert ups[0]["text"] == card["summary"] and not rc.numbers_outside(ups[0]["text"], card)
    assert "SIMULATED · AI-PLANNED" in card["title"]  # the run's provenance label
    assert card["metrics"]["final_value"]["value"] == pytest.approx(80, rel=0.02)
    # "Change something and repeat": the launched draft back as a proposal, nothing launched
    res = a.user_turn(f"/repeat {a.state.jobs[0]['job_id']}")
    assert a.state.proposal is not None and len(a.state.jobs) == 1
    assert "80 rad/s (tú)" in res.text
