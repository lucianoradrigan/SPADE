"""The test bench of the Motor Twin page in a real browser: its engine, its scene and its controls (round 2026-12-27).

    pytest tests/browser/test_testbench.py --run-browser

The bench runs in the browser. Where gcc exists, what the page shows is compared with the native engine that repeats
the same commands; without gcc (Windows) the tests check the page alone. The speed is not checked: these machines draw
without a GPU (criterion K9 is measured with ``experiments/motor_twin/w4_bench.py``)."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest

from driveflow.twin.testbench import engine, runner
from driveflow.viz.adapters import testbench_adapter as adapter
from driveflow.viz.components import testbench_scene as scene
from tests.browser.test_gui_cross_os import CHROME, _free_port, _start, _stop, env  # noqa: F401  (fixture)
from tests.browser.test_motor_twin_scene import GL, NO_GL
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
    b.start(topology="T2")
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
    b.start(topology="T3", mode="s1")
    b.until("v.omega > 150")
    b.page.locator('[data-fault="kind"]').evaluate("e => { e.value = 1; e.dispatchEvent(new Event('change')); }")
    b.page.locator('[data-do="inject"]').evaluate("e => e.click()")
    b.until("v.phase === 5")
    b.page.wait_for_function("() => { const s = JSON.parse(window.__tb.root.dataset.values).screens; return s && s.state === 'TRIPPED'; }")
    v = b.values()
    assert v["rows"]["Trips"] == "open phase" and v["screens"]["state"] == "TRIPPED" and v["screens"]["cause"] == "open phase"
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
    b.start(topology="T2", mode="s5")
    b.page.locator('[data-rate="10"]').click()
    b.until("v.t > 14 && v.e_returned > 0")
    b.do("play")
    b.until("S.frame.running === false")
    b.do("save")
    b.page.wait_for_function("() => [...document.querySelectorAll('input')].some((x) => x.value.startsWith('testbench-001 · S5')) || document.body.innerText.includes('testbench-001 · S5')")
    if engine.available()[0]:
        b.page.get_by_role("button", name="Repeat and compare").click()
        b.page.get_by_text("Reproduced on this computer: the same final state").wait_for()
    b.page.get_by_role("button", name="Open it in the bench").click()
    b.page.locator('.tb[data-loaded="same"]').wait_for()                   # the browser computed it again, with the same hash
    assert "same final state" in b.page.locator(".tb-saved").inner_text()
    assert b.page.locator(".tb-events li").count() >= 4
    assert b.page.locator('[data-testid="stException"]').count() == 0


def test_the_cards_say_what_was_not_measured_and_show_the_code(bench):
    b = bench()
    b.start(topology="T3")
    b.page.locator('button[data-card="c2000"]').click()
    card = b.page.locator(".tb-card")
    text = card.inner_text()
    assert "not measured on the board" in text and "not running on the board" in text and "SHA-256" in text
    b.page.get_by_role("button", name="Show the code running").click()
    b.page.locator(".tb-card pre mark").wait_for()
    assert "current_loop" in b.page.locator(".tb-card pre mark").inner_text() or "speed_loop" in b.page.locator(".tb-card pre mark").inner_text()
    b.page.locator('button[data-card="esp32s3"]').click()
    assert adapter.SUGGESTION in card.inner_text()
    b.page.keyboard.press("Escape")
    b.root.evaluate("e => e.__bench.press('accelerometer')")
    assert "Not modelled" in card.inner_text()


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
    b.start(topology="T3", mode="s1")
    for v in adapter.scene()["views"]:
        b.page.locator(f'[data-view="{v}"]').click()
        b.page.wait_for_timeout(1200)
        f = Path(tmp_path) / f"{v}.png"
        b.page.locator(".tb-stage").screenshot(path=f)
        assert f.stat().st_size > 40_000, v
