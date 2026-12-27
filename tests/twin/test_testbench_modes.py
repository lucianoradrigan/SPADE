"""W2 (2026-12-27): operating modes, long runs, their record, return to an instant, command line and job."""

import json

import numpy as np
import pytest

from driveflow.twin.library import SHIPPED
from driveflow.twin.export import artifact
from driveflow.twin.testbench import engine, modes, runner

pytestmark = pytest.mark.control
needs_gcc = pytest.mark.skipif(not engine.available()[0], reason=f"C engine not built: {engine.available()[1]}")
ART = artifact.load(SHIPPED / "foc")
SI = ART["profile"].si()
PROGRAMS = [n for n in modes.names() if modes.get(n)["segments"]]


def started(segments, total_s=0.0, wait=1.5, **kw) -> engine.Bench:
    b = engine.Bench(runner.configure(runner.setup(mode="custom", segments=segments, total_s=total_s, **kw), ART))
    b.command("power", 1)
    b.run(wait)
    b.command("run")
    return b


SEG = lambda s, speed, load, kind="opposing", ramp_s=0.1, **kw: {"s": s, "speed": speed, "load": load, "kind": kind, "ramp_s": ramp_s, **kw}


# ------------------------------------------------------------------ the modes
def test_the_thirteen_modes_of_the_round_are_there():
    assert modes.names() == ["manual", "s1", "s2", "s3", "s5", "s6", "s8", "reversing", "fan", "vehicle", "hoist", "endurance", "custom"]
    assert modes.get("S5")["name"] == "s5" and "inspired by" in modes.INSPIRED and "not a life prediction" in modes.AGEING_NOTE


@pytest.mark.parametrize("name", PROGRAMS)
def test_every_shipped_segment_is_feasible(name):
    segments = modes.check(modes.get(name)["segments"])
    assert modes.warnings(SI, segments) == [] and max(abs(g["speed"]) for g in segments) <= 280


def test_a_segment_of_the_user_that_is_not_feasible_gives_a_warning_and_is_accepted():
    s = runner.setup(mode="custom", segments=[SEG(1, 280, 158)], total_s=1)
    assert "will not hold the speed" in runner.warnings(s, SI)[0]


@pytest.mark.parametrize("bad, words", [({"s": 0}, "at least"), ({"s": "x"}, "must be a number"), ({"speed": float("nan")}, "must be a number"), ({"kind": "spring"}, "unknown kind")])
def test_a_wrong_segment_says_which_one(bad, words):
    with pytest.raises(modes.ModeError, match="1") as e:
        modes.check([{**SEG(1, 10, 1), **bad}])
    assert words in str(e.value)


@pytest.mark.parametrize("bad", [{"topology": "T4"}, {"bus": "battery"}, {"seed": -1}, {"source": 1.2}, {"mode": "s4"}, {"total_s": 1e9}, {"mode": "s1", "control": "torque"}, {"ageing": {"kind": "magnet", "final": 0.9, "hours": 1}}, {"colour": 1}])
def test_a_wrong_setup_is_rejected(bad):
    with pytest.raises(ValueError):
        runner.setup(**bad)


# ------------------------------------------------------------------ running them
@needs_gcc
@pytest.mark.parametrize("name", PROGRAMS)
def test_the_first_minutes_of_every_mode_run_without_a_trip(name):
    m = modes.get(name)
    r = runner.run(runner.setup(mode=name, total_s=min(130.0, m["total_s"] or 15.0)))
    s = r["summary"]
    assert s["trips"] == [] and s["phase"] == "ready" and r["complete"] and s["detector_alarm"] is False
    assert s["bus_max_v"] < 1.13 * 330 and s["current_peak_a"] < 276


@needs_gcc
def test_a_program_repeats_ramps_and_ends_with_a_controlled_stop():
    b = started([SEG(1, 100, 20, ramp_s=0.5), SEG(1, -50, 20, ramp_s=0.5)], total_s=5)
    tr = b.trace(5.0)
    w = tr["reference"]
    assert w[2500] == pytest.approx(50, abs=1) and w[9000] == 100 and w[12500] == pytest.approx(25, abs=2) and w[19000] == -50 and w[29000] == 100 and w[49000] == 100
    b.run(1.5)
    e = [x["event"] for x in b.events()]
    assert b.phase == "ready" and "mode_complete" in e and "stopped" in e          # `trace` keeps no record of the first part


@needs_gcc
def test_the_events_of_a_program_have_their_hour():
    b = started([SEG(1, 100, 20), SEG(1, 0, 0)], total_s=4)
    b.run(6)
    seg = [x for x in b.events() if x["event"] == "segment"]
    assert [x["a"] for x in seg] == [0, 1, 0, 1] and np.allclose(np.diff([x["t_s"] for x in seg]), 1.0, atol=1e-3)


@needs_gcc
def test_torque_control_settles_against_a_quadratic_load():
    b = started([SEG(20, 60, 60, "quadratic")], total_s=0, control="torque")
    b.run(15)
    r = b.read()
    assert r["torque"] == pytest.approx(60, rel=0.04) and r["omega"] == pytest.approx(200, rel=0.04)
    b.command("stop")
    b.run(2)
    assert b.phase == "ready" and not b.trips()


@needs_gcc
@pytest.mark.parametrize("kind, final", [("phase_resistance", 0.5), ("magnet", 0.1), ("current_offset", 0.02)])
def test_ageing_grows_slowly_and_changes_the_machine(kind, final):
    seg = [SEG(100, 200, 100)]
    a, b = (started(seg, ageing=g) for g in ({"kind": "none"}, {"kind": kind, "final": final, "hours": 20 / 3600, "phase": 1}))
    a.run(2), b.run(2)
    early = np.abs(a.trace(0.2)["i_q"] - b.trace(0.2)["i_q"]).max()
    a.run(20), b.run(20)
    late = np.abs(a.trace(0.2)["i_q"] - b.trace(0.2)["i_q"]).max()
    assert late > 0.5 and late > early


# ------------------------------------------------------------------ the record (K5, reduced)
@needs_gcc
def test_a_long_run_keeps_a_bounded_overview_with_the_extremes():
    b = started([SEG(2, 200, 50), SEG(2, 50, 10)])
    b.run(100)
    o = b.overview()
    w = o["signals"]["omega"]
    assert 2000 <= len(o["t_s"]) <= 4000 and o["t_s"][-1] == pytest.approx(101.5, abs=2 * o["bin_s"])
    assert (w["lo"] <= w["mean"] + 1e-3).all() and (w["mean"] <= w["hi"] + 1e-3).all() and w["hi"].max() > 199


@needs_gcc
def test_returning_to_an_instant_gives_the_same_bits():
    seg = [SEG(1, 200, 80), SEG(1, 0, 0)]
    a, b = started(seg, topology="T3"), started(seg, topology="T3")
    a.run(2), b.run(2)
    a.fault("current_offset", 0.02, 1), b.fault("current_offset", 0.02, 1)
    a.run(60)
    for k in sorted(np.random.default_rng(5).integers(35000, a.k, 6)):
        b.run_periods(int(k) - b.k)
        n = a.seek(int(k))
        assert a.state(review=True) == b.state() and n >= 2000
    live = a.hash()
    a.seek(1000)
    a.review(500)
    assert a.hash() == live and a.read(review=True)["k"] == 1500


@needs_gcc
def test_a_record_reproduces_the_run_and_notices_a_change():
    r = runner.run(runner.setup(mode="hoist", total_s=45), extra=[(10, "link", 0), (10.05, "link", 1), (20, "fault", 6, 0.02, 1)])
    r.pop("bench")
    again = runner.reproduce(json.loads(json.dumps({k: v for k, v in r.items() if k != "overview"})))
    assert again["status"] == "reproduced on this computer"
    r["commands"][-1][3] += 1e-3
    assert runner.reproduce(r)["status"] == "different"
    assert runner.reproduce({**r, "engine_sha256": "x"})["status"] == "not checked here"


@needs_gcc
def test_a_trip_ends_the_run_and_is_told():
    r = runner.run(runner.setup(mode="s1", total_s=60), extra=[(5, "fault", 1, 1.0, 0)])
    assert r["summary"]["phase"] == "tripped" and "open_phase" in r["summary"]["trips"] and not r["complete"]
    assert r["periods"] < 300000 and [e["event"] for e in r["events"]][-1] == "trip"


# ------------------------------------------------------------------ the detector outside its measured range
@needs_gcc
@pytest.mark.parametrize("speed, load, state", [(200, 0, 5), (0, 80, 5), (200, 80, 3)])
def test_the_detector_has_no_opinion_without_torque_or_standing_still(speed, load, state):
    b = started([SEG(100, speed, load)])
    b.run(6)
    r = b.read()
    assert r["det_state"] == state and r["det_alarm"] == 0 and (r["windows_scored"] > 0) == (state == 3)


@needs_gcc
def test_the_detector_sees_a_demagnetized_machine_at_a_constant_point_and_never_trips():
    b = started([SEG(100, 200, 80)])
    b.run(6)
    b.fault("demagnetization", 0.8)
    b.run(5)
    assert b.read()["det_alarm"] == 1 and b.phase == "running" and "detector_alarm" in [e["event"] for e in b.events()]


# ------------------------------------------------------------------ command line and job
def test_the_command_line_lists_the_modes(capsys):
    from driveflow.twin import cli

    assert cli.main(["testbench", "--list"]) == 0
    out = capsys.readouterr().out
    assert "hoist" in out and "inspired by" in out


@needs_gcc
def test_the_command_line_runs_a_mode(capsys, tmp_path):
    from driveflow.twin import cli

    assert cli.main(["testbench", "--mode", "S5", "--minutes", "0.5", "--out", str(tmp_path / "o.npz")]) == 0
    r = json.loads(capsys.readouterr().out.split("overview:")[0])
    assert r["label"] == "SIMULATED" and r["phase"] == "ready" and (tmp_path / "o.npz").exists()


def test_without_a_compiler_the_command_line_points_to_the_browser(monkeypatch, capsys):
    from driveflow.twin import cli

    monkeypatch.setattr(engine, "available", lambda: (False, "no gcc"))
    assert cli.main(["testbench", "--mode", "s1"]) == 2 and "browser" in capsys.readouterr().err


class Context:
    def __init__(self, spec, cancel_after=None):
        self.spec, self.files, self.calls, self.cancel_after = spec, {}, 0, cancel_after

    def progress(self, *a):
        self.calls += 1

    def cancel_requested(self):
        return self.cancel_after is not None and self.calls > self.cancel_after

    def write_artifact(self, name, data):
        self.files[name] = data


def job(**params):
    from types import SimpleNamespace

    return SimpleNamespace(params=params)


@needs_gcc
def test_the_job_runs_reports_progress_and_can_be_cancelled():
    from driveflow.jobs.handlers import HANDLERS

    h = HANDLERS["twin_testbench"]
    spec = job(mode="s5", hours=0.02)
    h.validate(spec)
    ctx = Context(spec)
    r = h.fn(ctx)
    assert r.conditions[0]["status"] == "ok" and r.metrics["complete"] and ctx.calls > 2 and {"run.json", "overview.csv"} <= set(ctx.files)
    ctx = Context(job(mode="s1", hours=1), cancel_after=2)
    r = h.fn(ctx)
    assert r.metrics["complete"] is False and r.metrics["simulated_s"] < 200


@pytest.mark.parametrize("bad", [{"mode": "s9"}, {"mode": "s1", "hours": 100}, {"mode": "manual", "hours": 1}, {"mode": "s1", "hours": "x"}, {"mode": "s1", "colour": 1}])
def test_the_job_refuses_a_wrong_request(bad):
    from driveflow.runs.schemas import SpadeError
    from driveflow.jobs.handlers import HANDLERS

    with pytest.raises(SpadeError):
        HANDLERS["twin_testbench"].validate(job(**bad))
