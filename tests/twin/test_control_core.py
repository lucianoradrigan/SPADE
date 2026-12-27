"""FOC reference, envelope, residual policy and the C core (MT3). C tests need gcc."""

import subprocess

import numpy as np
import pytest

from driveflow.control.classical import pmsm_foc
from driveflow.twin import cbridge, randomize
from driveflow.twin.control.foc import FocController, design
from driveflow.twin.control.limits import protection_limits, safe_state
from driveflow.twin.control.mtpa import mtpa_id_iq, torque_table
from driveflow.twin.control.residual import ResidualPolicy, default_in_scale
from driveflow.twin.envelope import mtpa_envelope
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import Conditions, TwinOptions, TwinPlant
from driveflow.twin.profile import MotorProfile

PROFILE = MotorProfile.load("spade_pmsm_stock")
SI = PROFILE.si()
PARAMS = design(PROFILE)
needs_gcc = pytest.mark.skipif(not cbridge.available()[0], reason=f"C core not built: {cbridge.available()[1]}")


def loop(conditions, steps, controller, options=None):
    plant = TwinPlant(options)
    out = plant.reset(PROFILE, conditions)
    rows = []
    for _ in range(steps):
        out = plant.step(controller.step(out.measured, conditions.omega_ref_rad_s))
        rows.append([out.true.omega_rad_s, np.hypot(out.true.i_d_a, out.true.i_q_a), out.true.i_q_a])
    return np.array(rows)


# ------------------------------------------------------------------ Python
def test_mtpa_equals_spades_own_locus_and_handles_a_round_rotor():
    for i in (1.0, 50.0, 240.0, 390.0):
        np.testing.assert_allclose(mtpa_id_iq(i, SI), pmsm_foc.mtpa_id_iq(i), rtol=1e-12)
    np.testing.assert_allclose(mtpa_id_iq(100.0, {**SI, "l_d": 1e-3, "l_q": 1e-3}), (0.0, 100.0), atol=1e-12)


def test_table_reproduces_the_torque():
    t_max, d, q = torque_table(SI, SI["i_max"])
    foc = FocController(PARAMS)
    for t in np.linspace(-t_max, t_max, 41):
        i_d, i_q = foc.references(np.array([t]))
        assert pmsm.torque_nm(i_d, i_q, SI)[0] == pytest.approx(t, abs=0.02)
        assert np.hypot(i_d, i_q)[0] <= SI["i_max"] * (1 + 1e-9)


def test_gains_come_from_the_profile():
    double = design({**SI, "l_q": 2 * SI["l_q"], "r_s": 3 * SI["r_s"], "j_load": 2 * SI["j_load"] + SI["j_rotor"]})
    assert double.kp_q == pytest.approx(2 * PARAMS.kp_q) and double.ki_d == pytest.approx(3 * PARAMS.ki_d) and double.kp_w == pytest.approx(2 * PARAMS.kp_w)
    assert PARAMS.kp_d == pytest.approx(SI["l_d"] / (2 * 1.5e-4))


def test_foc_reaches_the_speed_and_respects_the_current():
    c = Conditions(3, omega_ref_rad_s=np.array([200.0, -150.0, 250.0]), load_nm=np.array([80.0, 0.0, 40.0]), t_load_s=0.15, current_noise_a=0.5, dead_time_s=1e-6)
    r = loop(c, 3000, FocController(PARAMS, 3))
    assert np.abs(r[-300:, 0].mean(0) - c.omega_ref_rad_s).max() < 0.5
    assert r[:, 1].max() <= 1.15 * SI["i_max"]


def test_the_controller_refuses_true_values():
    out = TwinPlant().reset(PROFILE, Conditions(1))
    with pytest.raises(TypeError, match="measured"):
        FocController(PARAMS).step(out.true, 0.0)


def test_a_zero_or_disabled_residual_is_exactly_the_foc():
    zero = ResidualPolicy([(np.ones((6, 8)), np.ones(8)), (np.zeros((8, 2)), np.zeros(2))], default_in_scale(SI))
    off = ResidualPolicy([(np.ones((6, 8)), np.ones(8)), (np.ones((8, 2)), np.ones(2))], default_in_scale(SI), enabled=False)
    c = Conditions(1, omega_ref_rad_s=150.0, current_noise_a=1.0)
    base = loop(c, 400, FocController(PARAMS))
    for policy in (zero, off):
        np.testing.assert_array_equal(loop(c, 400, FocController(PARAMS, residual=policy)), base)


def test_the_residual_is_bounded_and_small():
    big = ResidualPolicy([(np.full((6, 2), 100.0), np.zeros(2))], np.ones(6))
    d, q = big(np.array([50.0]), 1.0, 1.0, 1.0, 1.0, 1.0)
    assert d[0] == q[0] == 0.10
    with pytest.raises(ValueError, match="MAC"):
        ResidualPolicy([(np.zeros((6, 12)), np.zeros(12)), (np.zeros((12, 12)), np.zeros(12)), (np.zeros((12, 2)), np.zeros(2))], np.ones(6))
    with pytest.raises(ValueError, match="D8"):
        ResidualPolicy([(np.zeros((6, 2)), np.zeros(2))], np.ones(6), limit=0.5)


def test_envelope_respects_both_limits():
    w = np.array([0.0, 100.0, 250.0, 300.0, 400.0, 1000.0])
    v = SI["v_dc"] / np.sqrt(3)
    t, i_s = mtpa_envelope(SI, w, 240.0, v)
    assert t[0] == pytest.approx(PARAMS.t_max) and (np.diff(t) <= 1e-9).all() and t[-1] == 0.0
    u = np.hypot(*pmsm.steady_voltage_dq(*mtpa_id_iq(i_s, SI), w, SI))
    assert (u[:5] <= v * (1 + 1e-9)).all() and (i_s <= 240.0).all()


def test_safe_state_follows_the_back_emf():
    s = safe_state(SI)
    assert s["state"] == "coast" and s["emf_line_to_line_v"] == pytest.approx(143.65, abs=0.01)
    fast = safe_state({**SI, "omega_max": 1200.0})
    assert fast["state"] == "active_short_circuit" and fast["short_circuit_current_a"] == pytest.approx(178.4, abs=0.1)
    assert protection_limits({**SI, "omega_max": 1200.0}, PARAMS)["safe_state_asc"] == 1


# ------------------------------------------------------------------ randomization
def test_conditions_are_reproducible_feasible_and_inside_the_ranges():
    rows = randomize.rows("validation", range(40))
    again = randomize.rows("validation", [7, 3])
    assert again[0]["omega"] == rows[7]["omega"] and again[1]["load"] == rows[3]["load"]
    cfg = randomize.config()
    for r in rows:
        assert 0.7 <= r["l_d"] / SI["l_d"] <= 1.3 and 0.6 <= r["l_q"] / SI["l_q"] <= 1.2 and 20 <= r["omega"] <= 280 and 0 <= r["dead"] <= 2e-6
        assert r["load"] + SI["b_viscous"] * r["omega"] <= cfg["feasibility"]["torque_margin"] * r["t_env"] and r["duration"] > r["t_load"] + 0.15


def test_partitions_do_not_overlap_and_match_the_criteria():
    names = list(randomize.config()["partitions"])
    seen = set()
    for n in names:
        s = set(randomize.partition_seeds(n))
        assert not s & seen, n
        seen |= s
    assert len(randomize.partition_seeds("test")) == 2000 and len(randomize.partition_seeds("validation")) == 1000


def test_fault_conditions_are_half_healthy_and_balanced():
    c = randomize.fault_conditions("faults_validation", range(280))
    kinds = [f.kind for f in c.faults if f]
    assert len(kinds) == 140 and {kinds.count(k) for k in set(kinds)} == {20} and len(set(kinds)) == 7


# ------------------------------------------------------------------ C core
@needs_gcc
@pytest.mark.parametrize("with_net", [False, True])
def test_c1_voltage_parity(with_net):
    from experiments.motor_twin import mt3_core as m

    net = m.demo_residual() if with_net else None
    c = randomize.conditions("validation", range(3))
    meas = m.record(c, c.omega_ref_rad_s, 1500, net)
    assert m.open_loop_error(meas, c.omega_ref_rad_s, net)[0] <= 1e-5


@needs_gcc
def test_c2_closed_loop():
    from experiments.motor_twin import mt3_core as m

    c = randomize.conditions("validation", range(3))
    a, b = (m.closed_loop(c, c.omega_ref_rad_s, 1500, use) for use in (False, True))
    rmse = np.sqrt(((a - b) ** 2).mean(0)).max(0)
    assert rmse[0] <= 0.005 * SI["i_max"] and rmse[1] <= 0.001 * SI["omega_nominal"]


@needs_gcc
def test_c2_without_the_quantization_of_the_encoder():
    from driveflow.twin.gate import evidence

    values = cbridge.params_values(PARAMS, SI)
    r = evidence.parity(PROFILE, values, range(3), 1500, partition="validation")
    assert r["C2"]["encoder"] == evidence.C2_ENCODER and r["C2_quantized"]["encoder"] == "16384 counts per turn"
    assert evidence.judge(r)["C1"][:2] == (True, 3) and evidence.judge(r)["C2"][:2] == (True, 3)
    assert len(r["C1"]["per_condition"]) == 3 and max(r["C2"]["per_condition"]["i_q"]) == r["C2"]["i_q_rmse_pct_of_i_max"]
    assert r["C2"]["i_q_rmse_pct_of_i_max"] < r["C2_quantized"]["i_q_rmse_pct_of_i_max"]


@needs_gcc
def test_each_condition_counts_over_its_own_duration_and_a_defect_of_the_core_is_seen():
    from driveflow.twin import randomize
    from driveflow.twin.gate import evidence

    values = cbridge.params_values(PARAMS, SI)
    c = randomize.conditions("validation", range(2))
    meas = evidence.record(PROFILE, c, 400, PARAMS)
    broken = values | {"kp_w": 1.01 * values["kp_w"]}
    whole = evidence.open_loop_error(meas, c.omega_ref_rad_s, broken, PARAMS)
    some = evidence.open_loop_error(meas, c.omega_ref_rad_s, broken, PARAMS, last=np.array([5, 400]))
    assert some[0] < whole[0] and some[1] == whole[1] > evidence.C1_LIMITS[0]


@needs_gcc
def test_speed_observer_in_c_equals_the_sensor_model():
    import ctypes

    from driveflow.twin.plant import sensors

    theta = sensors.wrap(np.cumsum(np.linspace(0, 0.09, 800))).astype(np.float32)
    p = cbridge.c_params(cbridge.params_values(PARAMS, SI))
    out = np.empty(len(theta), dtype=np.float32)
    cbridge.library().spade_est_replay(len(theta), theta.ctypes.data, 0.0, ctypes.byref(p), out.ctypes.data)
    gains, th, w, ref = sensors.observer_gains(1500.0, 1e-4), float(theta[0]), 0.0, []
    for x in theta.astype(np.float64):
        th, w = sensors.observer_step(th, w, x, gains, 1e-4)
        ref.append(w / 3)
    assert np.abs(out - ref).max() < 1e-2


@needs_gcc
def test_m1_static_review():
    from experiments.motor_twin import mt3_core as m

    r = m.static_review()
    assert r["recursion"] == []
    for name in ("spade_ctrl.c", "spade_safety.c"):
        assert not {"malloc", "free", "printf"} & set(r[name]["undefined"]) and r[name]["data"] == r[name]["bss"] == 0


@needs_gcc
@pytest.mark.parametrize("flags, message", [(["-DSPADE_BUILD_MODE=2"], "RUN is not implemented"), (["-DSPADE_BUILD_MODE=1"], "SAFE_BRINGUP needs an approval file"), (["-DSPADE_BUILD_MODE=7"], "unknown SPADE_BUILD_MODE")])
def test_forbidden_build_modes_do_not_compile(tmp_path, flags, message):
    r = subprocess.run(["gcc", "-std=c99", *flags, f"-I{cbridge.CSRC}", f"-I{cbridge.KIT}", "-c", str(cbridge.CORE_SOURCES[0]), "-o", str(tmp_path / "x.o")], capture_output=True, text=True)
    assert r.returncode != 0 and message in r.stderr


@needs_gcc
def test_the_default_build_never_enables_the_gates():
    assert cbridge.library().spade_build_mode() == 0
    core = cbridge.CoreBatch(cbridge.params_values(PARAMS, SI), 1)
    out = TwinPlant().reset(PROFILE, Conditions(1, omega0_rad_s=50.0))
    for flags in (0, cbridge.FLAG_START):
        _, enable = core.step(out.measured, 50.0, flags=flags)
        assert enable[0] == cbridge.OUT_VALID and core.states() == ["DRY_RUN"]


def test_core_sources_follow_the_portability_rules():
    import re

    for path in (*cbridge.CORE_SOURCES, *cbridge.CORE_HEADERS, *cbridge.WATCH_SOURCES, *cbridge.WATCH_HEADERS):
        text = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        assert not re.search(r"\b(uint8_t|int8_t|double|malloc|free|printf|stdio)\b", text), path.name
        assert not re.search(r"^static (?!const)[\w ]+\w+\s*(=|;|\[)", text, flags=re.M), f"{path.name}: mutable global"
