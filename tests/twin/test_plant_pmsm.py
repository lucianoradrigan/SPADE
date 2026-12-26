"""PMSM of the twin (MT1). The full grid of P1 and P2 is in docs/audit/motor_twin/mt1_plant.md; here, one
representative subset of each criterion runs with the pre-registered limits."""

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from driveflow.twin.plant import pmsm
from driveflow.twin.profile import MotorProfile

DT = 1e-4
AUDIT = Path(__file__).resolve().parents[2] / "docs" / "audit" / "motor_twin"


@pytest.fixture(scope="module")
def si():
    return MotorProfile.load("spade_pmsm_stock").si()


def zeros(n):
    return tuple(np.zeros(n) for _ in range(4))


def test_p1_against_pmsm_v1(si):
    from experiments.motor_twin import mt1_plant as m

    for w0, u in ((0.0, (-3.0, 6.0)), (300.0, (-60.0, 90.0))):
        p = pmsm.params_from_si(si, 1, j=si["j_rotor"] + m.pmsm_foc.LOAD_INERTIA, b=0.0)
        x0 = (np.zeros(1), np.zeros(1), np.array([w0]), np.zeros(1))
        twin = m.twin_run(p, x0, u, "dq")[:, 0]
        ref = m.spade_run(w0, *u)
        assert m.nrms(twin[:, :2] - ref[:, :2], ref[:, :2]) <= 1e-6
        assert m.nrms(twin[:, 2:3] - ref[:, 2:3], ref[:, 2:3]) <= 1e-6


@pytest.mark.parametrize("hold", ["ab", "dq"])
def test_p2_against_a_converged_solution(si, hold):
    p = pmsm.params_from_si(si, 1, t_load_nm=20.0)
    pk = {k: float(v[0]) for k, v in p.items()}
    x, u = (np.zeros(1), np.zeros(1), np.array([400.0]), np.zeros(1)), (-70.0, 80.0)
    rows = []
    for _ in range(200):
        x = pmsm.rk4_step(x, u, p, DT, hold=hold)
        rows.append([v[0] for v in x])
    ref = solve_ivp(lambda t, y: pmsm.f(tuple(y), u, pk, np, hold), (0, 200 * DT), [0, 0, 400.0, 0], method="DOP853", rtol=1e-11, atol=1e-11, t_eval=DT * np.arange(1, 201)).y.T
    err = np.array(rows) - ref
    assert np.sqrt(np.mean(np.sum(err[:, :2] ** 2, 1)) / np.mean(np.sum(ref[:, :2] ** 2, 1))) <= 1e-5


def test_the_two_holds_differ_at_speed_and_agree_at_standstill(si):
    """H2: a rotor-frame hold is not what an inverter does. At standstill both are the same."""
    out = {}
    for w0 in (0.0, 300.0):
        p = pmsm.params_from_si(si, 1, j=1e9)
        a = b = (np.zeros(1), np.zeros(1), np.array([w0]), np.zeros(1))
        for _ in range(100):
            a = pmsm.rk4_step(a, pmsm.dq_to_ab(-40.0, 80.0, a[3]), p, DT)
            b = pmsm.rk4_step(b, (-40.0, 80.0), p, DT, hold="dq")
        out[w0] = np.hypot(a[0] - b[0], a[1] - b[1])[0] / np.hypot(b[0], b[1])[0]
    assert out[0.0] < 1e-9 and out[300.0] > 0.01


def test_torque_is_odd_in_i_q(si):
    p = pmsm.params_from_si(si)
    assert pmsm.torque_nm(-90.0, 150.0, p) == -pmsm.torque_nm(-90.0, -150.0, p)


def test_energy_balance_and_unpowered_run_down(si):
    p = pmsm.params_from_si(si, 2, t_load_nm=[30.0, 0.0])
    x = (np.zeros(2), np.zeros(2), np.array([100.0, 200.0]), np.zeros(2)) + tuple(np.zeros(2) for _ in range(5))
    e0, previous = sum(pmsm.stored_energy_j(x, p)), np.inf
    for _ in range(1000):
        u_d, u_q = pmsm.steady_voltage_dq(np.array([-80.0, 0.0]), np.array([110.0, 0.0]), x[2], p)
        u_d, u_q = u_d * [1, 0], u_q * [1, 0]
        x = pmsm.rk4_step(x, pmsm.dq_to_ab(u_d, u_q, x[3]), p, DT, rhs=pmsm.f_energy)
        energy = sum(pmsm.stored_energy_j(x, p))[1]
        assert energy < previous + 1e-9  # terminals shorted, no load: energy can only leave
        previous = energy
    residual = np.abs(x[4] - x[5] - x[6] - x[7] - (sum(pmsm.stored_energy_j(x, p)) - e0))
    assert (residual / np.maximum(x[8], x[5] + x[6]) <= 1e-3).all()


def test_batch_equals_one_by_one(si):
    n = 5
    p = pmsm.params_from_si(si, n, l_q=np.linspace(0.8e-3, 1.4e-3, n), t_load_nm=np.linspace(-10, 10, n))
    x, u = (np.linspace(-50, 0, n), np.linspace(0, 90, n), np.linspace(0, 300, n), np.linspace(0, 3, n)), (np.linspace(-90, 90, n), np.full(n, 30.0))
    whole = np.stack(pmsm.rk4_step(x, u, p, DT))
    for k in range(n):
        one = np.stack(pmsm.rk4_step(tuple(v[k:k + 1] for v in x), tuple(v[k:k + 1] for v in u), {a: b[k:k + 1] for a, b in p.items()}, DT))
        np.testing.assert_allclose(whole[:, k:k + 1], one, rtol=1e-14, atol=1e-12)


@pytest.mark.ai
def test_tensorflow_gives_the_same_step_and_a_correct_gradient(si):
    import tensorflow as tf

    rng = np.random.default_rng(1)
    n = 32
    x = (rng.uniform(-200, 50, n), rng.uniform(-200, 200, n), rng.uniform(-300, 300, n), rng.uniform(-3, 3, n))
    u = (rng.uniform(-150, 150, n), rng.uniform(-150, 150, n))
    p = pmsm.params_from_si(si, n)
    tp, tx, tu = {k: tf.constant(v) for k, v in p.items()}, tuple(tf.constant(v) for v in x), tuple(tf.constant(v) for v in u)
    a, b = np.stack(pmsm.rk4_step(x, u, p, DT)), np.stack([v.numpy() for v in pmsm.rk4_step(tx, tu, tp, DT, xp=tf)])
    np.testing.assert_allclose(a, b, rtol=1e-12)
    with tf.GradientTape() as tape:
        tape.watch(tu)
        y = tf.reduce_sum(pmsm.rk4_step(tx, tu, tp, DT, xp=tf)[1])
    g = tape.gradient(y, tu)[1].numpy()
    fd = (pmsm.rk4_step(x, (u[0], u[1] + 0.01), p, DT)[1] - pmsm.rk4_step(x, (u[0], u[1] - 0.01), p, DT)[1]) / 0.02
    np.testing.assert_allclose(g, fd, rtol=1e-6)


def test_clarke_park_round_trip():
    a, b = np.array([10.0, -3.0]), np.array([4.0, 7.0])
    np.testing.assert_allclose(pmsm.abc_to_ab(*pmsm.ab_to_abc(a, b)), (a, b), rtol=1e-14)
    np.testing.assert_allclose(pmsm.ab_to_dq(*pmsm.dq_to_ab(a, b, 0.7), 0.7), (a, b), rtol=1e-14)


def test_the_evidence_passes_and_declares_the_first_failure():
    d = json.loads((AUDIT / "mt1_plant.json").read_text(encoding="utf-8"))
    assert all(d[k]["pass"] for k in ("P1", "P2", "P3", "tensorflow"))
    assert d["P1"]["first_run_worst_nrms_with_shared_array"] > d["P1"]["limit"]
