"""The test bench of the Motor Twin page in a real browser: its engine, its scene and its controls (round 2026-12-27).

    pytest tests/browser/test_testbench.py --run-browser

The bench runs in the browser. Where gcc exists, what the page shows is compared with the native engine that repeats
the same commands; without gcc (Windows) the tests check the page alone. The speed is not checked: these machines draw
without a GPU (criterion K9 is measured with ``experiments/motor_twin/w4_bench.py``)."""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest

from driveflow.twin.testbench import engine, runner
from driveflow.viz.adapters import testbench_adapter as adapter
from driveflow.viz.components import testbench_scene as scene
from tests.browser.test_gui_cross_os import CHROME, _free_port, _start, _stop, env  # noqa: F401  (fixture)
from tests.browser.test_motor_twin_scene import GL, NO_GL
from experiments.motor_twin import w12_wiring
from tests.twin.test_testbench_page import SETUPS

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def url(env):  # noqa: F811
    cmd = [sys.executable, "-m", "streamlit", "run", "src/driveflow/viz/app.py", "--server.headless", "true", "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false", "--server.port", str(_free_port())]
    proc, base = _start(cmd, env)
    yield base
    _stop(proc)


@pytest.fixture(scope="module")
def play():
    with sync_playwright() as p:
        yield p


class Bench:
    def __init__(self, play, url, args=GL, **context):
        try:
            self.browser = play.chromium.launch(args=args)
        except Exception:  # no Playwright browser of this version: the system Chrome
            self.browser = play.chromium.launch(args=args, executable_path=CHROME)
        self.page = self.browser.new_context(**{"viewport": {"width": 1300, "height": 1000}, **context}).new_page()
        self.page.set_default_timeout(60_000)
        self.seen, self.errors = [], []
        self.page.on("request", lambda r: self.seen.append(r.url))
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(url, wait_until="domcontentloaded")
        self.page.goto(url + "/motor_twin", wait_until="domcontentloaded")
        self.page.locator('.tb[data-ready="1"][data-engine]').wait_for(timeout=120_000)
        self.root = self.page.locator(".tb")
        self.root.evaluate("e => { window.__tb = e.__bench; }")

    def do(self, name):
        self.page.locator(f'.tb [data-do="{name}"]').click()

    def choose(self, field, value):
        self.page.locator(f'.tb [data-set="{field}"]').evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('change')); }", value)

    def put(self, name, value):
        self.page.locator(f'.tb [data-live="{name}"]').evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('input')); }", str(value))

    def until(self, what):
        self.page.wait_for_function(f"() => ((v, S) => v && {what})(window.__tb.S.v, window.__tb.S)")

    def board(self, name):
        self.page.locator(".tb select[data-board]").select_option(name)

    def scene(self):
        """Where each board is, once nothing moves."""
        self.page.wait_for_function("() => !window.__tb.world.moving()")
        return self.page.evaluate("() => window.__tb.world.board()")

    def values(self):
        self.page.wait_for_timeout(400)
        return json.loads(self.root.get_attribute("data-values"))

    def state(self):
        return self.page.locator(".tb-state b").inner_text()

    def start(self, **setup):
        for k, v in setup.items():
            self.choose(k, v)
        self.do("power")
        self.until("v.phase === 2")
        self.do("run")
        self.until("v.phase === 3")


@pytest.fixture
def bench(play, url):
    opened = []

    def make(**kw):
        opened.append(Bench(play, url, **kw))
        return opened[-1]

    yield make
    for b in opened:
        assert b.errors == []
        b.browser.close()


def press(b, name: str) -> None:
    """While Streamlit draws the page again, a slow computer shows the old button and the new one for a moment."""
    from playwright.sync_api import expect

    button = b.page.get_by_role("button", name=name)
    expect(button).to_have_count(1, timeout=60_000)
    button.click()


def test_the_whole_story_of_a_person(bench):
    """Chooses S5, runs, goes to 60 times, sees the heat and the resistor, breaks a phase, sees the trip, goes back to it in
    slow motion, rearms, and saves the run with its report. ``SPADE_PICTURES=<folder>`` keeps a picture of each step, with
    the graphics card if there is one."""
    folder = os.environ.get("SPADE_PICTURES")
    b = bench(args=["--use-angle=gl", "--ignore-gpu-blocklist", "--enable-gpu"] if folder else GL, viewport={"width": 1600, "height": 1500} if folder else {"width": 1300, "height": 1000})

    def picture(name, all_of_it=True):
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            b.page.wait_for_timeout(900)
            (b.root if all_of_it else b.page.locator(".tb-stage")).screenshot(path=Path(folder) / f"{name}.jpg", type="jpeg", quality=82)

    b.page.locator('[data-set="mode"]').select_option("s5")
    b.do("power")
    b.until("v.phase === 2")
    b.do("run")
    b.until("v.omega > 240")
    picture("1_s5_running")
    b.page.locator('[data-rate="60"]').click()
    b.until("v.t > 130 && v.e_resistor > 0 && v.t_winding > 41 && v.t_resistor > 40.5")
    picture("2_sixty_times_faster")
    b.page.locator('[data-rate="1"]').click()
    b.page.locator(".tb summary", has_text="Faults").click()
    b.page.locator('[data-fault="kind"]').select_option("1")
    # pressed in the same instant it is seen under load: in the rest of the cycle the next start trips by overcurrent first
    b.page.wait_for_function("""() => { const v = window.__tb.S.v; if (!(v && v.omega > 240 && Math.abs(v.torque) > 60)) return false;
        window.__tb.root.querySelector('[data-do="inject"]').click(); return true; }""")
    b.until("v.phase === 5")
    b.page.locator('[data-view="drive"]').click()
    b.page.wait_for_function("() => { const s = JSON.parse(window.__tb.root.dataset.values).screens; return s && s.state === 'TRIPPED'; }")
    picture("3_trip_on_the_drive")
    b.page.locator('[data-view="bench"]').click()
    picture("4_trip_on_the_tower")
    b.page.locator(".tb-event-box summary").click()
    b.page.locator(".tb-events button", has_text="TRIP").first.click()                     # back to that instant
    b.until("S.review")
    b.do("zoom")
    b.until("S.frame.review && S.frame.running && S.rate === 0.01")
    assert "The rotation is the simulated one" in b.page.locator(".tb-pace").inner_text()
    picture("5_the_trip_in_slow_motion")
    b.board("c2000")
    picture("6_card_of_the_c2000", all_of_it=False)
    b.page.keyboard.press("Escape")
    b.page.locator('[data-view="boards"]').click()
    picture("7_boards", all_of_it=False)
    b.do("present")
    b.until("!S.review && v.phase === 5")
    b.do("rearm")
    b.until("v.phase === 2")
    b.do("save")
    b.page.get_by_text("Run saved in this session").wait_for()
    with b.page.expect_download() as d:
        press(b, "Report (Markdown)")
    text = Path(d.value.path()).read_text(encoding="utf-8")
    assert "trip: open phase" in text and "| Trips during the run | open phase at " in text and "**SIMULATED.**" in text and "S5" in text
    if folder:
        (Path(folder) / "report.md").write_text(text, encoding="utf-8")


def test_the_start_with_alignment_is_shown_as_a_study(bench):
    b = bench()
    b.choose("mode", "s1")
    b.page.locator(".tb summary", has_text="Set-up of the run").click()
    b.page.get_by_text("Start by finding the angle (study, not in the firmware)").click()
    b.do("power")
    b.until("v.phase === 2")
    b.do("run")
    b.until("v.phase === 7 && v.align_stage >= 2")
    b.page.locator(".tb-state", has_text="ALIGNING").wait_for()
    assert "A study, not in the firmware" in b.page.locator(".tb-state").inner_text()
    b.page.locator('[data-rate="10"]').click()
    b.until("v.phase === 3 && v.angle_known === 1 && v.omega > 50")
    b.board("c2000")
    assert "a study, not in the firmware" in b.page.locator(".tb-card").inner_text()
    b.page.locator(".tb-event-box summary").click()
    assert "Angle found; its true error is" in b.page.locator(".tb-events").inner_text()
    assert not b.errors


def test_the_guided_tour_can_be_paused_left_and_followed_to_its_end(bench):
    b = bench()
    tour = b.page.locator(".tb-tour")
    assert not tour.is_visible()
    b.do("tour")
    tour.get_by_text("1 of 10").wait_for()
    b.page.locator('[data-tour="hold"]').click()                               # the tour and the bench stop
    b.until("!S.playing")
    left = tour.locator("span").inner_text()
    b.page.wait_for_timeout(1500)
    assert tour.locator("span").inner_text() == left
    b.page.keyboard.press("Escape")
    tour.wait_for(state="hidden")
    b.until("S.playing")
    b.do("tour")                                                               # the bench is in use now: it asks first
    assert "Start a new run for the tour?" in b.page.locator('[data-do="tour"]').inner_text()
    b.do("tour")
    tour.get_by_text("1 of 10").wait_for()
    for step, what in ((2, "v.phase === 3"), (3, "v.phase === 3"), (4, "S.rate === 60 && v.t > 25 && v.e_resistor > 0"), (5, "S.rate === 1 && S.board === 'c2000'"), (6, "S.board === 'esp32s3'"), (7, "S.board === 'rpi5'"), (8, "v.phase === 5"), (9, "S.review && S.frame.review")):
        b.page.locator('[data-tour="next"]').click()
        tour.get_by_text(f"{step} of 10").wait_for()
        try:
            b.until(what)
        except Exception as e:
            raise AssertionError(f"step {step}: {b.page.evaluate('() => { const S = window.__tb.S, v = S.v; return JSON.stringify([v.phase, v.t, v.omega, v.torque, v.fault, S.rate, S.review, S.playing, S.frame.review]); }')}") from e
        assert b.page.locator(".tb-card").is_visible() == (step in (5, 6, 7))
    b.page.locator('[data-tour="next"]').click()
    tour.get_by_text("10 of 10").wait_for()
    tour.wait_for(state="hidden")
    b.until("!S.review && v.phase === 5")
    assert not b.errors


def test_the_browser_writes_the_same_configuration_as_python(bench):
    b, d = bench(args=NO_GL), adapter.data()
    jobs = [runner.setup(**s) for s in SETUPS.values()]
    out = b.page.evaluate("""async ({ js, config, fields, tables, jobs }) => {
      const m = await import(URL.createObjectURL(new Blob([js], { type: "text/javascript" }))), base = Uint8Array.from(atob(config), (c) => c.charCodeAt(0));
      return jobs.map((s) => { let t = ""; for (const x of m.configBytes(base, fields, s, tables)) t += String.fromCharCode(x); return btoa(t); });
    }""", {"js": scene.module("engine.js"), "config": d["config"], "fields": d["fields"], "tables": d["tables"], "jobs": jobs})
    for name, s, got in zip(SETUPS, jobs, out):
        assert base64.b64decode(got) == engine.config_bytes(runner.configure(s)), name


def test_the_sequence_of_a_real_drive_and_the_emergency_stop(bench):
    b = bench()
    assert b.root.get_attribute("data-mode") == "3d" and b.state() == "OFF"
    assert b.root.evaluate("e => e.__bench.world.isLow()")                 # no graphics card in this test: low from the start
    assert b.page.locator('[data-do="run"]').is_disabled()                 # the bus is not charged
    b.start()
    b.put("setpoint", 150), b.put("load", 40)
    b.until("v.omega > 140")
    b.do("estop")
    b.until("v.phase === 6 && v.gates === 0")
    b.page.wait_for_timeout(300)
    assert b.state() == "E-STOP" and b.page.locator('[data-do="run"]').is_disabled()
    b.do("rearm")
    b.until("v.phase === 2")
    b.page.wait_for_timeout(500)
    assert b.values()["phase"] == 2                                        # rearming does not start it
    b.do("run")
    b.until("v.phase === 3")
    outside = [u for u in b.seen if urlparse(u).scheme in ("http", "https", "ws", "wss") and urlparse(u).hostname not in ("127.0.0.1", "localhost")]
    assert outside == []


def test_a_fault_trips_the_drive_and_the_past_can_be_seen_again(bench):
    b = bench()
    b.start(mode="s1")
    b.until("v.omega > 150")
    b.page.locator('[data-fault="kind"]').evaluate("e => { e.value = 1; e.dispatchEvent(new Event('change')); }")
    b.page.locator('[data-do="inject"]').evaluate("e => e.click()")
    b.until("v.phase === 5")
    b.page.wait_for_function("() => { const s = JSON.parse(window.__tb.root.dataset.values).screens; return s && s.state === 'TRIPPED'; }")
    v = b.values()
    assert v["rows"]["Active trip"] == "open phase" and v["screens"]["state"] == "TRIPPED" and v["screens"]["cause"] == "open phase"
    b.do("play")
    b.until("S.frame.running === false")
    at = b.root.evaluate("e => e.__bench.S.v.k")
    line = b.page.locator(".tb-line")
    line.click(position={"x": 0.75 * line.bounding_box()["width"], "y": 40})
    b.until(f"S.review && v.k < {at}")
    b.page.wait_for_function("() => { const d = JSON.parse(window.__tb.root.dataset.values); return d.screens.k === d.k && d.k === window.__tb.S.v.k; }")
    past = b.values()
    assert past["angle"] == pytest.approx(6.283185307179586 * (past["turns"] % 1.0), abs=1e-9)
    b.do("present")
    b.until(f"!S.review && v.k === {at}")
    if engine.available()[0]:
        b.do("save")
        b.until("S.saved")
        r = b.root.evaluate("e => ({ setup: e.__bench.S.applied, commands: e.__bench.S.saved.commands, periods: e.__bench.S.saved.periods, state_hash: e.__bench.S.saved.hash })")
        s = runner.setup(**{k: x for k, x in r["setup"].items() if k in runner.SETUP})
        assert runner.reproduce({**r, "setup": s, "engine_sha256": engine.sources_sha256()})["status"] == "reproduced on this computer"


def test_a_run_is_saved_repeated_and_opened_again(bench):
    b = bench()
    b.start(mode="s5")
    b.page.locator('[data-rate="10"]').click()
    b.until("v.t > 14 && v.e_returned > 0")
    b.do("play")
    b.until("S.frame.running === false")
    b.do("save")
    b.page.wait_for_function("() => [...document.querySelectorAll('input')].some((x) => x.value.startsWith('testbench-001 · S5')) || document.body.innerText.includes('testbench-001 · S5')")
    if engine.available()[0]:
        press(b, "Repeat and compare")
        b.page.get_by_text("Reproduced on this computer: the same final state").wait_for()
    press(b, "Open it in the bench")
    b.page.locator('.tb[data-loaded="same"]').wait_for()                   # the browser computed it again, with the same hash
    assert "same final state" in b.page.locator(".tb-saved").inner_text()
    assert b.page.locator(".tb-events li").count() >= 4
    assert b.page.locator('[data-testid="stException"]').count() == 0


def test_the_cards_say_what_was_not_measured_and_show_the_code(bench):
    b = bench()
    b.start()
    b.board("c2000")
    card = b.page.locator(".tb-card")
    text = card.inner_text()
    assert "not measured on the board" in text and "not running on the board" in text and "SHA-256" in text
    press(b, "Show the code running")
    b.page.locator(".tb-card pre mark").wait_for()
    assert "current_loop" in b.page.locator(".tb-card pre mark").inner_text() or "speed_loop" in b.page.locator(".tb-card pre mark").inner_text()
    b.board("esp32s3")
    assert adapter.SUGGESTION in card.inner_text()
    b.page.keyboard.press("Escape")
    b.root.evaluate("e => e.__bench.press('accelerometer')")
    assert "Not modelled" in card.inner_text()


BOARDS = {"c2000": "TI C2000", "esp32s3": "ESP32-S3", "rpi5": "Raspberry Pi 5"}
#: how many boards were visible in each frame while the scene moves
SEEN = "() => { window.__seen = []; const f = () => { window.__seen.push(Object.values(window.__tb.world.board().places).filter((p) => p.visible).length); requestAnimationFrame(f); }; f(); }"


def shows(b, name: str) -> None:
    """The board is alone on the plate, in the main place, with its own camera, its card and what is assumed about it."""
    got = b.scene()
    assert got["chosen"] == name and got["view"] == "board" and [k for k, p in got["places"].items() if p["visible"]] == [name]
    assert [round(got["places"][name][k], 6) for k in "xy"] == adapter.scene()["boards"]["main"]
    assert b.page.locator(".tb select[data-board]").input_value() == name
    b.page.locator(".tb-card h3").get_by_text(BOARDS[name], exact=True).wait_for()
    card = b.page.locator(".tb-card").inner_text()
    assert "Support level" in card and "is assumed: not measured on this board" in card and "Detector network" in card and "Lights" in card and "Today " in card
    assert b.page.locator(".tb-board > p").inner_text().startswith("The only controller")


def test_the_chosen_board_takes_the_place_of_the_other_and_the_run_goes_on(bench):
    b = bench()
    b.start()
    b.page.evaluate(SEEN)
    for name in ("esp32s3", "rpi5", "c2000"):
        k = b.page.evaluate("() => window.__tb.S.v.k")
        b.board(name)
        shows(b, name)
        assert b.page.evaluate("() => { const S = window.__tb.S; return S.powered && S.v.phase === 3 && S.v.k; }") >= k     # the same run goes on
        assert b.page.evaluate("() => window.__tb.S.setup().board") == name
    assert set(b.page.evaluate("() => window.__seen")) == {1}                  # never two, never none
    b.board("rpi5")
    b.do("new")
    assert b.scene()["chosen"] == "rpi5"                                       # a new run keeps the board


def test_each_board_has_its_own_cables_and_they_end_on_its_connectors(bench):
    b = bench()
    for board in ("esp32s3", "rpi5", "c2000"):
        b.page.locator(".tb select[data-board]").select_option(board)
        b.page.wait_for_function("(id) => { const w = window.__tb.world, s = w.wiring.seen(); return !w.moving() && s.length === 2 && s.includes('drive') && s.includes(id); }", arg=board)
        d = b.page.evaluate(w12_wiring.DISTANCES, board)                    # in mm
        assert len(d["wires"]) > 10 and max(d["wires"]) <= 1, (board, max(d["wires"]))
        assert len(d["plugs"]) >= 2 and max(v for c in d["plugs"].values() for v in c) <= 1, (board, d["plugs"])
    assert max(b.page.evaluate(w12_wiring.DISTANCES, "drive")["wires"]) <= 1 and b.errors == []


def test_a_saved_run_with_three_boards_opens_as_it_was(bench):
    if not engine.available()[0]:
        pytest.skip("needs gcc")
    s = runner.setup(mode="s1", topology="T3", total_s=2.0, seed=3)
    r = runner.result(runner.run(s, extra=[(1.0, "link", 0)])["bench"], s)
    b = bench(reduced_motion="reduce")
    b.board("esp32s3")
    b.page.evaluate("r => window.__tb.open(r)", {"id": "old", "name": "old", **{k: r[k] for k in ("setup", "commands", "periods", "state_hash")}})
    b.page.locator('.tb[data-loaded="same"]').wait_for()
    chooser = b.page.locator(".tb select[data-board]")
    assert b.scene()["chosen"] == "c2000" and chooser.is_disabled() and "T3" in b.page.locator(".tb-board > p").inner_text()
    b.do("new")                                                                # a new run has one board
    b.page.wait_for_function("() => window.__tb.S.setup().topology === 'one'")
    assert chooser.is_enabled() and b.page.locator(".tb-board > p").inner_text().startswith("The only controller")


def test_the_map_of_the_motor_paints_one_quantity_at_a_time(bench):
    b = bench()
    picture, now, of = b.page.locator(".tb-map-gl"), b.page.locator(".tb-map-now"), {}
    b.start(mode="s1")
    b.until("v.torque > 80 && v.omega > 190")
    for name, words in (("temperature", "Winding"), ("torque", "Electromagnetic torque"), ("pulsation", "peak to peak")):
        button = b.page.locator(f'button[data-map="{name}"]')
        button.click()
        assert button.get_attribute("aria-pressed") == "true" and b.page.locator('button[data-map][aria-pressed="true"]').count() == 1
        assert words in now.inner_text()
        picture.scroll_into_view_if_needed()
        b.page.wait_for_timeout(1500)
        of[name] = picture.screenshot()
    assert len(set(of.values())) == 3 and min(map(len, of.values())) > 8000
    assert "not a vibration level" in b.page.locator(".tb-map-text").inner_text()
    q, v, drawn = b.page.evaluate("() => [window.__tb.map.now(), window.__tb.S.v, window.__tb.map.drawn()]")     # one reading: the motor goes on
    assert q["around"] == pytest.approx(v["torque"], abs=0.1) and q["winding"] == v["t_winding"]
    assert drawn == pytest.approx([q["stator"], q["rotor"]], rel=1e-3)         # the waves are those of the number
    assert b.page.locator(".tb-map-wave").is_visible() and b.page.locator(".tb-map-mark").count() == 2
    healthy = q["stator"]
    b.page.evaluate("() => window.__tb.act.command('fault', 6, 0.02, 0)")      # a current sensor with an offset: the torque pulsates
    b.page.wait_for_function("(x) => window.__tb.map.now().stator > x", arg=1.6 * healthy)


def test_the_board_never_changes_the_numbers(bench):
    """The same set-up, seed and commands with each board, and with changes on the way: the same final state, bit by bit."""
    b = bench(reduced_motion="reduce")
    b.page.evaluate("() => { const S = window.__tb.S; window.__count = 0; const old = Worker.prototype.postMessage; Worker.prototype.postMessage = function (m, ...a) { if (!['frame', 'play', 'rate'].includes(m.type)) window.__count++; return old.call(this, m, ...a); }; }")
    b.board("esp32s3")
    at = b.page.evaluate("() => window.__tb.world.board().places.esp32s3")      # reduced motion: straight there, without waiting
    assert [round(at[k], 6) for k in "xy"] == adapter.scene()["boards"]["main"]
    b.do("power"); b.until("v.phase === 2"); b.do("run"); b.until("v.phase === 3"); b.put("setpoint", 150); b.put("load", 40)
    before = b.page.evaluate("() => window.__count")
    for name in ("rpi5", "c2000", "esp32s3", "rpi5"):
        b.board(name)
        shows(b, name)
    assert b.page.evaluate("() => window.__count") == before                   # nothing was sent to the engine
    b.until("v.t > 6")
    b.do("play"); b.until("S.frame.running === false"); b.do("save")
    b.page.wait_for_function("() => window.__tb.S.saved")
    run = b.page.evaluate("() => { const { S } = window.__tb; return { setup: S.setup(), commands: S.saved.commands, periods: S.saved.periods, state_hash: S.saved.hash }; }")
    for i, name in enumerate(BOARDS):
        b.page.evaluate("r => window.__tb.open(r)", {**run, "id": f"again-{i}", "name": name})
        b.board(name)
        b.page.locator('.tb[data-loaded="same"]').wait_for()
        assert b.scene()["chosen"] == name
    if engine.available()[0]:
        s = runner.setup(**{k: v for k, v in run["setup"].items() if k in runner.SETUP})
        assert runner.reproduce({**run, "setup": s, "engine_sha256": engine.sources_sha256()})["status"] == "reproduced on this computer"


def test_a_click_on_the_board_opens_its_card_and_twenty_changes_leave_nothing_behind(bench):
    b = bench(reduced_motion="reduce")
    b.board("rpi5")
    b.page.locator(".tb-close").click()
    b.page.locator(".tb-card").wait_for(state="hidden")
    b.page.locator('[data-view="boards"]').click()
    b.scene()
    b.page.mouse.click(*b.page.evaluate("() => window.__tb.world.where('rpi5')"))
    b.page.locator(".tb-card").wait_for()
    shows(b, "rpi5")
    for name in ("esp32s3", "c2000", "rpi5"):                                  # each one drawn once: what is counted is what a change leaves behind
        b.board(name)
        b.scene()
    b.page.wait_for_timeout(800)
    first = b.scene()["memory"]
    for i in range(20):
        b.board(("c2000", "esp32s3", "rpi5")[i % 3])
        b.scene()
    b.board("rpi5")
    b.page.wait_for_timeout(800)
    shows(b, "rpi5")
    assert b.scene()["memory"] == first


def test_without_webgl_the_bench_works_the_same(bench):
    b = bench(args=NO_GL)
    assert b.root.get_attribute("data-mode") == "still" and b.page.locator(".tb-still").is_visible()
    b.start()
    b.put("setpoint", 100)
    b.until("v.omega > 95")
    assert float(b.values()["rows"]["Speed"].split()[0]) > 95


def test_a_phone_width_has_no_sideways_scroll_and_every_control_has_a_name(bench):
    b = bench(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    assert b.root.evaluate("e => e.scrollWidth - e.clientWidth") <= 0
    assert b.page.evaluate("document.documentElement.scrollWidth") <= 390
    nameless = b.root.evaluate("""e => [...e.querySelectorAll("button, input, select")].filter((x) => !(x.textContent.trim() && x.tagName === "BUTTON") && !x.getAttribute("aria-label") && !(x.labels && x.labels.length && x.labels[0].textContent.trim())).map((x) => x.outerHTML)""")
    assert nameless == []
    turned = b.root.evaluate("async e => { const w = e.__bench.world, a = w.angle(); await new Promise((r) => setTimeout(r, 300)); return w.angle() - a; }")
    assert turned == 0


def test_the_pictures_of_the_views_are_not_empty(bench, tmp_path):
    b = bench()
    b.start(mode="s1")
    for v in adapter.scene()["views"]:
        b.page.locator(f'[data-view="{v}"]').click()
        b.page.wait_for_timeout(1200)
        f = Path(tmp_path) / f"{v}.png"
        b.page.locator(".tb-stage").screenshot(path=f)
        assert f.stat().st_size > 40_000, v


def test_the_card_of_the_detector_says_when_the_current_is_too_low(bench):
    """Finding AI-N88: no opinion below 10 A of i_q, a warning up to 30 A, nothing to add above."""
    from playwright.sync_api import expect

    b = bench()
    b.board("esp32s3")
    b.start()
    card = b.page.locator(".tb-card")
    b.put("setpoint", 200)
    for load, state, text, absent in ((0, "v.det_state === 5", "Not evaluated: current too low", "it can miss"), (6, "v.det_state === 3", "it can miss a resistance asymmetry", "current too low"), (40, "v.det_state === 3 && v.i_q_ref > 40", "watching", "it can miss")):
        b.put("load", load)
        b.until(state)
        expect(card).to_contain_text(text)
        expect(card).not_to_contain_text(absent)
        assert "healthy machine" in card.inner_text() and "REQUIRES VERIFICATION" in card.inner_text()
