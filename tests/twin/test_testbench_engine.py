"""W1 (2026-12-27): the C engine of the test bench: parity with TwinPlant, energy, loads, faults, resistor, stop button."""

import ctypes
import platform
import subprocess
from fractions import Fraction

import numpy as np
import pytest

from driveflow.twin import cbridge, randomize
from driveflow.twin.control import limits as lim
from driveflow.twin.library import SHIPPED
from driveflow.twin.export import artifact
from driveflow.twin.plant import thermal
from driveflow.twin.plant.faults import Fault
from driveflow.twin.plant.twin_plant import PERIOD_S, TwinOptions, TwinPlant
from driveflow.twin.testbench import engine, report, runner

pytestmark = pytest.mark.control
needs_gcc = pytest.mark.skipif(not engine.available()[0], reason=f"C engine not built: {engine.available()[1]}")
ART = artifact.load(SHIPPED / "foc")
PROFILE, SI = ART["profile"], ART["profile"].si()
THERMAL_BITS = ["0x1.ffffa91250adap-1", "0x1.5bb6bb52aa4d7p-19", "0x1.162bc90eeea46p-22", "0x1.fffff1859bdbbp-1", "0x1.ad7f0535ea9aap-25", "0x1.d2b19c56456f9p-48"]


def bench(**kw) -> engine.Bench:
    return engine.Bench(engine.configure(PROFILE, ART, **{"start_running": True, "noise": False, **kw}))


def turning(speed=200.0, load=60.0, seconds=1.0, load_type="opposing", **kw) -> engine.Bench:
    b = bench(**kw)
    b.command("setpoint", speed)
    b.command("load", load, engine.LOAD_TYPES[load_type])
    return b.run(seconds)


# ------------------------------------------------------------------ configuration, without a compiler
def test_the_structures_are_read_from_the_headers():
    assert engine.SIGNALS[:3] == ("omega", "reference", "torque") and engine.EVENTS[8] == "emergency_stop"
    assert engine.CPlant._fields_[0][0] == "dt" and {"res_on_v", "brake_nm"} <= {f[0] for f in engine.CPlant._fields_}


def test_every_configuration_of_the_same_run_has_the_same_bytes():
    a, b = (engine.config_bytes(engine.configure(PROFILE, ART, seed=3)) for _ in range(2))
    assert a == b and len(a) == engine.layout()["config"] and a != engine.config_bytes(engine.configure(PROFILE, ART, seed=4))


@pytest.mark.parametrize("on, off", [(1.08, 1.07), (1.14, 1.12), (1.11, 1.12)])
def test_a_resistor_that_burns_with_a_high_source_or_acts_too_late_is_rejected(on, off):
    r = engine.rig()
    r["braking_resistor"].update(turn_on=on, turn_off=off)
    with pytest.raises(engine.RigError, match="resistor must switch between"):
        engine.check_rig(r)
    assert engine.rig()["braking_resistor"]["turn_on"] < lim.BRAKE_BAND[0]


def test_unknown_fields_are_not_ignored():
    with pytest.raises(KeyError, match="unknown field"):
        engine.configure(PROFILE, ART, plant={"r_z": 1.0})


# ------------------------------------------------------------------ parity with the Python twin (K1, reduced)
def _replay(kind, bus, steps=5000, phase=1):
    """The two plants with the same duties and gates: start, load, fault, gates open."""
    cond = randomize.conditions("tuning", [150])
    severity = randomize.config()["fault_severity"][kind]["severity"] if kind else 0.0
    cond.current_noise_a = np.zeros(1)
    cond.t_load_s, cond.faults = np.array([0.1]), [Fault(kind, 0.2, severity, phase)] if kind else None
    plant, core = TwinPlant(TwinOptions(bus=bus, bus_capacitance_f=5e-3)), cbridge.CoreBatch(ART["controller"], 1)
    out, duty, gates = plant.reset(PROFILE, cond), np.empty((steps, 3)), np.empty(steps, dtype=np.int32)
    load, want, got = np.where(np.arange(steps) >= 1000, float(cond.load_nm[0]), 0.0), np.empty((steps, 8)), np.empty((steps, 8))
    for k in range(steps):
        d, enable = core.step(out.measured, float(cond.omega_ref_rad_s[0]) * (1 if k < 3000 else -1))
        gates[k] = bool(enable[0] & cbridge.OUT_VALID) and k < 4500
        duty[k] = d[0] if gates[k] else 0.5
        out = plant.step_duty(duty[k: k + 1], [bool(gates[k])])
        s = out.true
        want[k] = s.i_d_a[0], s.i_q_a[0], s.omega_rad_s[0], s.theta_e_rad[0], s.temp_winding_c[0], s.temp_housing_c[0], np.asarray(s.v_dc_v)[0], out.measured.omega_rad_s[0]
    p = {k: float(v[0]) for k, v in cond.plant.items()}
    off, gain = cond.three("current_offset_a")[0], cond.three("current_gain")[0]
    c = engine.configure(PROFILE, ART, noise=False, bus=bus, resistor=False, load_type="constant", start_running=True, v_source=float(cond.v_dc[0]),
                         plant={"r_s": p["r_s"], "l_d": p["l_d"], "l_q": p["l_q"], "psi": p["psi_p"], "j": p["j"], "enc_offset": float(cond.encoder_offset_rad[0]), "dead_time": float(cond.dead_time_s[0]), "theta0": float(cond.theta0_rad[0]),
                                "brake_nm": 0.0, "block_faulted": 0, **{f"off_{x}": off[n] for n, x in enumerate("abc")}, **{f"gain_{x}": gain[n] for n, x in enumerate("abc")}})
    b = engine.Bench(c)
    b.lib.tb_replay_fault(b.at, engine.FAULTS.index(kind or "none"), severity, phase, 0.2)
    b.lib.tb_replay(b.at, steps, duty.ctypes.data, gates.ctypes.data, load.ctypes.data, got.ctypes.data)
    return np.abs(got - want).max(0)


@needs_gcc
@pytest.mark.parametrize("bus", ["stiff", "one_quadrant"])
@pytest.mark.parametrize("kind", [None, "open_phase", "resistance_asymmetry", "mechanical_ripple", "encoder_offset"])
def test_the_plant_in_c_repeats_twin_plant(kind, bus):
    e = _replay(kind, bus)
    assert max(e[0], e[1]) <= 1e-6 and e[2] <= 1e-7 and max(e[4], e[5]) <= 1e-6 and e[6] <= 1e-6 and e[7] <= 1e-6


@needs_gcc
def test_one_hour_of_heat_is_the_analytic_solution():
    b = bench()
    b.lib.tb_heat(b.at, 36_000_000 // 10, 300.0)
    want = np.ravel(thermal.ThermalModel(SI, PERIOD_S).analytic(360.0, 300.0))
    assert abs(b.read()["t_winding"] - want[0]) < 1e-3 and abs(b.read()["t_housing"] - want[1]) < 1e-3


# ------------------------------------------------------------------ energy
@needs_gcc
@pytest.mark.parametrize("load_type", engine.LOAD_TYPES)
def test_the_energy_of_the_source_goes_somewhere(load_type):
    """Source = copper + load + friction + resistor + what is still stored. Without dead time, which is a loss nobody counts."""
    b = turning(220.0, 70.0, 1.5, load_type, plant={"dead_time": 0.0, "omega0": 1e-9})
    b.command("setpoint", 0)
    b.run(1.0)
    r = b.read()
    c = b.config.plant
    stored = 0.5 * c.j * r["omega"] ** 2 + 0.5 * c.bus_c * (r["v_dc"] ** 2 - c.v_source**2) + 0.75 * (c.l_d * r["i_d"] ** 2 + c.l_q * r["i_q"] ** 2)
    spent = r["e_copper"] + r["e_load"] + r["e_friction"] + r["e_resistor"] + stored
    assert r["e_resistor"] > 100 and r["e_source"] == pytest.approx(spent, rel=0.005)


# ------------------------------------------------------------------ loads
@needs_gcc
def test_each_load_is_what_it_says():
    assert turning(150, 50, load_type="constant").read()["load"] == 50
    assert turning(-150, 50, load_type="constant").read()["load"] == 50          # it keeps pushing the same way
    assert turning(-150, 50, load_type="opposing").read()["load"] == pytest.approx(-50)
    assert turning(100, 60, load_type="quadratic").read()["load"] == pytest.approx(60 * (100 / 200) ** 2, rel=0.01)
    rig = engine.rig()["load_machine"]
    assert turning(rig["table_w_max_rad_s"] / 2, 50, load_type="table").read()["load"] == pytest.approx(50 * rig["table"][4], rel=0.01)


@needs_gcc
def test_the_torque_of_the_shaft_is_the_load_plus_its_own_inertia():
    b = turning(200, 0, 0.0)
    b.command("load", 40, 0)
    tr = b.trace(0.05)
    dw = np.diff(tr["omega"].astype(float)) / PERIOD_S
    assert np.allclose(tr["torque_shaft"][101:], 40 + SI["j_load"] * dw[100:], atol=0.5) and tr["torque"].max() > tr["torque_shaft"].max() + 20


@needs_gcc
def test_the_holding_brake_acts_only_with_the_output_open_and_a_load_that_pushes():
    b = turning(100, 60, load_type="constant")
    assert b.read()["braked"] == 0
    b.command("stop")
    b.run(1.5)
    r = b.read()
    assert (b.phase, r["braked"], r["gates"]) == ("ready", 1, 0) and abs(r["omega"]) < 0.5
    b = turning(100, 60, load_type="opposing")
    b.command("stop")
    assert b.run(1.5).read()["braked"] == 0


# ------------------------------------------------------------------ braking resistor
@needs_gcc
def test_the_resistor_avoids_the_overvoltage_and_heats_up():
    out = {}
    for res in (True, False):
        b = turning(270, 0, 1.0, resistor=res, v_source=1.1 * SI["v_dc"])
        b.command("setpoint", 0)
        out[res] = b.run(1.0)
    with_, without = out[True].read(), out[False].read()
    assert "overvoltage" not in out[True].trips() and with_["t_resistor"] > 40.5 and with_["e_resistor"] > 1000 and abs(with_["omega"]) < 2
    assert without["e_resistor"] == 0 and (out[False].trips() or abs(without["omega"]) > 2 or without["v_dc"] > with_["v_dc"])


@needs_gcc
def test_the_resistor_does_not_burn_when_nobody_brakes():
    assert turning(200, 60, 1.0, v_source=1.1 * SI["v_dc"]).read()["e_resistor"] == 0


# ------------------------------------------------------------------ faults
@needs_gcc
@pytest.mark.parametrize("kind", engine.FAULTS[1:])
def test_each_fault_changes_the_run_and_can_be_removed(kind):
    severity = randomize.config()["fault_severity"][kind]["severity"]
    a, b = turning(), turning()
    b.fault(kind, severity, 1)
    b.run_periods(1), a.run_periods(1)                  # `trace` keeps no record of events
    assert not np.array_equal(a.trace(0.2)["i_q"], b.trace(0.2)["i_q"])
    b.fault("none")
    b.run(0.1)
    assert b.read()["fault"] == 0 and b.read()["phase_open"] == 0 and {"fault_injected", "fault_removed"} <= {e["event"] for e in b.events()}


@needs_gcc
def test_an_open_phase_trips_the_drive_and_its_current_stays_at_zero():
    b = turning()
    b.fault("open_phase", 1.0, 1)
    b.run(0.5)
    assert b.phase == "tripped" and "open_phase" in b.trips() and abs(b.read()["i_b"]) < 1e-9


# ------------------------------------------------------------------ sequence
@needs_gcc
def test_the_drive_starts_only_from_ready_and_the_bus_charges_before():
    b = engine.Bench(engine.configure(PROFILE, ART))
    b.command("run")
    b.run(0.01)
    assert b.phase == "off" and b.read()["v_dc"] == 0 and b.events()[-1]["event"] == "refused"
    b.command("power", 1)
    b.run(0.2)
    assert b.phase == "precharge" and 0 < b.read()["v_dc"] < 330
    b.run(2.0)
    assert b.phase == "ready" and b.read()["gates"] == 0
    b.command("setpoint", 100)
    b.command("run")
    b.run(1.0)
    assert b.phase == "running" and b.read()["omega"] == pytest.approx(100, abs=2)


@needs_gcc
def test_the_stop_button_opens_the_output_in_the_next_period_and_needs_rearm_and_run():
    b = turning()
    b.command("estop")
    b.run_periods(1)
    assert b.read()["gates"] == 0 and b.phase == "estop"
    b.run(0.5)
    b.command("run")
    b.run(0.1)
    assert b.phase == "estop" and b.read()["gates"] == 0
    b.command("rearm")
    b.run(0.5)
    assert b.phase == "ready" and b.read()["gates"] == 0
    b.command("run")
    b.run(1.0)
    assert b.phase == "running" and not b.trips() and b.read()["omega"] == pytest.approx(200, abs=4)


@needs_gcc
def test_stop_brakes_and_then_opens_the_output():
    b = turning()
    b.command("stop")
    b.run(1.0)
    assert b.phase == "ready" and b.read()["gates"] == 0 and abs(b.read()["omega"]) < 2 and not b.trips()


@needs_gcc
def test_the_same_commands_and_seed_repeat_the_run_bit_by_bit():
    b = turning(noise=True, topology="T3")
    b.fault("current_offset", 0.02, 2)
    b.run(1.0)
    again = engine.Bench(b.config)
    for c in b.commands():
        again.schedule(*c)
    again.run_periods(b.k)
    assert again.hash() == b.hash() and again.state() == b.state() and again.events() == b.events()


@needs_gcc
@pytest.mark.skipif(platform.machine() not in ("x86_64", "AMD64"), reason="sets a register of x86")
def test_a_library_that_rounds_small_numbers_to_zero_does_not_change_the_bits(tmp_path):
    """Finding S-32: the mode is set here by hand; no library of SPADE was seen to leave it."""
    source, so = tmp_path / "mode.c", tmp_path / "mode.so"
    source.write_text("unsigned get(void) { return __builtin_ia32_stmxcsr(); }\nvoid set(unsigned v) { __builtin_ia32_ldmxcsr(v); }\n", encoding="utf-8")
    subprocess.run(["gcc", "-shared", "-fPIC", "-o", str(so), str(source)], check=True)
    mode, run = ctypes.CDLL(str(so)), report.examples()[1]                      # the open phase: its currents fade down to very small numbers
    before = mode.get()
    try:
        mode.set(before | 0x8040)
        status, after = runner.reproduce(run)["status"], mode.get()
    finally:
        mode.set(before)
    assert status == "reproduced on this computer" and after & 0x8040 == 0x8040  # and it gives back the mode it found


def test_the_thermal_step_is_exact_and_has_the_same_bits_on_any_processor():
    """Finding S-33: the exponential of SciPy changes in its last bit with the processor, and a run then ends with other bits.
    The reference is the same series in exact fractions; SciPy's own step is up to 1.4e-4 away from it in the smallest term."""
    a, b = (x.tolist() for x in thermal.matrices(SI))
    m, term, phi = [[Fraction(x) * Fraction(PERIOD_S) for x in row] for row in a], [[1, 0], [0, 1]], [[1, 0], [0, 1]]
    for k in range(2, 14):
        term = [[(term[i][0] * m[0][j] + term[i][1] * m[1][j]) / Fraction(k) for j in (0, 1)] for i in (0, 1)]
        phi = [[phi[i][j] + term[i][j] for j in (0, 1)] for i in (0, 1)]
    want = [(i == j) + m[i][0] * phi[0][j] + m[i][1] * phi[1][j] for i in (0, 1) for j in (0, 1)]
    want += [Fraction(PERIOD_S) * (phi[i][0] * Fraction(b[0]) + phi[i][1] * Fraction(b[1])) for i in (0, 1)]
    ad, bd = engine.thermal_step(SI, PERIOD_S)
    got = (*ad[0], *ad[1], *bd)
    assert max(abs(float((Fraction(x) - w) / w)) for x, w in zip(got, want, strict=True)) < 1e-15
    np.testing.assert_allclose(ad, thermal.ThermalModel(SI, PERIOD_S).ad, rtol=1e-12)
    assert [x.hex() for x in got] == THERMAL_BITS


@needs_gcc
def test_python_and_c_agree_on_the_layout():
    lib = engine.library()
    assert lib.tb_sizeof(1) == ctypes.sizeof(engine.CConfig) and lib.tb_sizeof(14) == len(engine.SIGNALS)


# ------------------------------------------------------------------ the boards, against sil.py
@needs_gcc
@pytest.mark.parametrize("topology", ["T1", "T2", "T3"])
def test_the_boards_follow_the_software_in_the_loop_of_python(topology, monkeypatch):
    """The link without loss and with a fixed delay: the same references, to the bit, and the same scores of the same windows."""
    from driveflow.twin import sil
    from experiments.motor_twin.w1_engine import config_of

    for name in ("C2000_ESP32", "ESP32_RPI"):
        monkeypatch.setattr(sil, name, sil.LinkModel(getattr(sil, name).delay_s, 0.0, 0.0, 0.0))
    cond = randomize.conditions("validation", [4])
    cond.current_noise_a = np.zeros(1)
    cond.omega0_rad_s = np.zeros(1)
    cond.duration_s = np.full(1, 1.6)
    want = sil.run(ART, topology, cond)
    rig = engine.rig()
    for link in rig["links"].values():
        link.update({k: 0.0 for k in ("jitter_s", "loss", "corrupt") if k in link})
    b = engine.Bench(config_of(ART, cond, 0, noise=False, bus="stiff", resistor=False, load_type="constant", start_running=True, topology=topology, rig_values=rig, options={"detector": 2 if topology != "T1" else 0}))
    b.command("setpoint", want["target"])
    b.schedule(int(np.ceil(float(cond.t_load_s[0]) / PERIOD_S - 1e-9)), engine.COMMANDS["load"], float(cond.load_nm[0]), engine.LOAD_TYPES["constant"], 0.0)
    steps, scores, refs = len(want["ref"]), [], []
    for k in range(steps):
        b.run_periods(1)
        r = b.read()
        refs.append(r["reference"])
        if r["windows_scored"] > len(scores):
            scores.append((k * PERIOD_S, r["score"]))
    np.testing.assert_array_equal(np.float32(refs), np.float32(want["ref"]))
    ours, theirs = scores, [s for s in want["scores"] if s[1] >= 0]
    assert [round(t, 6) for t, _ in ours] == [round(t, 6) for t, _ in theirs]
    if topology != "T1":
        assert len(ours) >= 3
        np.testing.assert_allclose([s for _, s in ours], [s for _, s in theirs], rtol=2e-3)
    assert b.trips() == want["trips"]


@needs_gcc
def test_one_board_does_the_work_of_two_without_a_link():
    """The set-up of the page: the ramp and the detector on the chip of the control."""
    one, two = turning(noise=True, topology="one"), turning(noise=True, topology="T2")
    for b in (one, two):
        b.run(6.0)
    r, w = one.read(), two.read()
    assert not any(r[k] for k in ("down_sent", "up_sent", "rpi_sent", "runs_rpi")) and w["up_sent"] > 0
    assert r["runs_reference"] == w["runs_reference"] and r["runs_detector"] == w["runs_detector"] and r["windows_scored"] > 10 and not one.trips()
    assert r["omega"] == pytest.approx(w["omega"], abs=0.2) and r["reference"] == w["reference"]
    one.command("link", 0)                                                     # there is no cable to cut
    one.run(1.0)
    assert not one.trips() and one.phase == "running"


@needs_gcc
def test_the_reference_of_one_board_has_the_same_ramp():
    b = engine.Bench(engine.configure(PROFILE, ART, topology="one", noise=False))
    b.command("power", 1)
    b.run(1.5)
    b.command("run")
    b.command("setpoint", 100.0)
    b.run(0.1)
    assert b.read()["reference"] == pytest.approx(50.0, abs=0.6)               # 0.5 rad/s in each millisecond


@needs_gcc
def test_the_board_chosen_does_not_change_a_number():
    assert len({engine.config_bytes(runner.configure(runner.setup(topology="one", board=x))) for x in runner.BOARDS}) == 1
    with pytest.raises(runner.SetupError):
        runner.setup(topology="one", board="fpga")


@needs_gcc
def test_the_controller_counts_only_the_periods_it_ran():
    b = engine.Bench(engine.configure(PROFILE, ART))
    b.command("power", 1)
    b.run(1.5)
    assert b.read()["runs_ctrl"] == 0 and b.read()["runs_c2000"] == 15000
    b.command("run")
    b.run(0.5)
    assert b.read()["runs_ctrl"] == 5000


def _aligned(index_present: int = 1, load: float = 0.0):
    b = engine.Bench(runner.configure(runner.setup(alignment=True, bus="stiff", resistor=False)))
    b.config.index_present = index_present
    c = b.config
    b = engine.Bench(c)
    b.command("power", 1), b.command("load", load, engine.LOAD_TYPES["opposing"])
    b.run(1.5)
    b.command("setpoint", 100), b.command("run")
    return b


def test_the_start_with_alignment_finds_the_angle_and_then_runs():
    """X1: a study, not in the firmware. The angle of the index carries the error of its calibration, 0.5° here."""
    b = _aligned()
    b.run(1.0)
    assert b.phase == "aligning" and not b.read()["angle_known"]
    b.run(6.0)
    e = {x["event"]: x for x in b.events()}
    assert b.phase == "running" and abs(e["angle_found"]["a"]) < 1.0 and e["run"]["t_s"] >= e["angle_found"]["t_s"]
    assert abs(b.read()["omega"] - 100) < 1 and not b.trips()
    b.command("stop"), b.run(3)
    b.command("run"), b.run(0.2)
    assert b.phase == "running", "the angle is known until the power goes off"
    b.command("power", 0), b.run(1)
    b.command("power", 1), b.run(3)
    b.command("run"), b.run(0.2)
    last = [x for x in b.events() if x["event"] == "angle_not_found"][-1]
    assert b.phase == "ready" and engine.ALIGN_REASONS[int(last["a"])] == "the rotor ran away", "without power the counter forgets, and this shaft still turns"


def test_without_the_index_the_drive_does_not_start_and_says_why():
    b = _aligned(index_present=0)
    b.run(9)
    e = [x for x in b.events() if x["event"] == "angle_not_found"]
    assert b.phase == "ready" and len(e) == 1 and engine.ALIGN_REASONS[int(e[0]["a"])] == "no index in the travel allowed"
    assert not b.read()["gates"] and not any(x["event"] == "run" for x in b.events())


def test_stop_and_emergency_stop_open_the_output_while_it_looks_for_the_angle():
    for name, phase in (("stop", "ready"), ("estop", "estop")):
        b = _aligned()
        b.run(1.0)
        b.command(name), b.run_periods(2)
        assert b.phase == phase and not b.read()["gates"]


def test_a_run_with_alignment_returns_to_any_instant_and_repeats():
    b = _aligned()
    b.run(6)
    again = _aligned()
    again.run(6)
    assert b.hash() == again.hash()
    k = b.k - 25000
    b.seek(k)
    one = _aligned()
    one.run_periods(k - one.k)
    assert b.state(review=True) == one.state()
