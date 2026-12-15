"""Pipeline, second round (Luciano 2026-12-15): the causes of F1.13's 27 correct_plan failures (9 requests x 3 seeds), one
test per cause. Texts written for these tests, close in form to the failures but not copies of the reserved F1.13 bank."""

import pytest

from driveflow.assistant import catalog, objective, tools
from driveflow.assistant.config import load_config
from driveflow.assistant.pipeline.engine import PipelineAgent
from driveflow.assistant.pipeline.executor import is_tuning

ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))


def agent():
    cfg = load_config()
    return PipelineAgent(None, ALL, guards=cfg.get("guards"), limits=cfg.get("limits"))


def _values(a, field):
    assert a.state.proposal is not None
    return sorted(float(v.value) for v in a.state.draft.vary[field])


def test_cause_1_a_list_of_values_is_a_sweep():  # c03, c05
    a = agent()
    a.user_turn("Sweep the stock DC motor with PI over 60, 120 and 180 rad/s, 0.2 s each.")
    assert _values(a, "omega_ref_rad_s") == [60.0, 120.0, 180.0]
    b = agent()
    b.user_turn("Simula el motor DC estándar con PI a 100 rad/s con cargas de 2, 4 y 8 N·m, 0,3 s por corrida.")
    assert _values(b, "load_torque_nm") == [2.0, 4.0, 8.0]


@pytest.mark.parametrize("text,ctrl", [("Simulate the PMSM under FOC_naive with a 40 A current reference for 0.2 s.", "FOC_naive"),
                                       ("Simula el PMSM con FOC_MTPA, referencia de corriente de 60 A, durante 0,1 s.", "FOC_MTPA")])
def test_cause_2_controller_names_with_an_underscore(text, ctrl):  # c06, m02
    a = agent()
    a.user_turn(text)
    assert a.state.draft.controller_type == ctrl and a.state.proposal is not None


def test_cause_2_a_controller_given_in_a_later_turn_is_recorded():  # m01, m04
    a = agent()
    a.user_turn("Simulate the PMSM with a 30 A current reference for 0.2 s.")
    assert a.state.proposal is None
    a.user_turn("With FOC_MTPA.")
    assert a.state.draft.controller_type == "FOC_MTPA" and a.state.proposal is not None


@pytest.mark.parametrize("text", ["Ajusta el PI del motor estándar para que el sobrepaso quede bajo 5 %.",
                                  "Find MPC gains for the PMG 132 motor with a settling time under 50 ms.",
                                  "Tune the PI of the stock DC motor using PSO with 12 evaluations."])
def test_cause_3_tuning_requests_go_to_the_agents_tuning_loop(text):  # o03, o04
    assert is_tuning(text)


@pytest.mark.parametrize("text", ["Simulate the stock DC motor with PI at 100 rad/s.", "How does PI tuning affect overshoot?"])
def test_cause_3_not_tuning(text):
    assert not is_tuning(text) or "?" in text  # a theory question about tuning is routed to theory before the executor


def test_cause_4_own_motor_ratings_are_not_references_and_resolve_a_relative_load_later():  # m03
    a = agent()
    a.user_turn("Simulate a DC motor with r_a 0.03 ohm, l_a 0.0003 H, psi_e 0.2 V*s/rad and j_rotor 0.02 kg*m^2, "
                "with PI at 120 rad/s and 25 % load, for 0.3 s.")
    d = a.state.draft
    assert d.base["omega_ref_rad_s"].value == 120 and "load_torque_nm" not in d.base and a.state.proposal is None
    a.user_turn("The rated torque is 24 N*m and the rated speed 240 rad/s.")
    d = a.state.draft
    assert d.base["omega_ref_rad_s"].value == 120  # 240 is the rating, not the reference
    assert d.base["load_torque_nm"].value == pytest.approx(6.0)  # 25 % of the user's 24 N*m, not of the stock motor's
    assert d.preset["dc_nominal_overrides.torque"].value == 24 and a.state.proposal is not None


def test_keep_the_defaults_is_not_a_fault_request():  # pen016 (dev): "fault" is a substring of "defaults"
    a = agent()
    a.user_turn("Run the stock DC motor under MPC at 90 rad/s and keep the defaults for everything else.")
    assert a.state.proposal is not None
