"""MT11b: the 3D scene of the Motor Twin page in a real browser (criteria V1, V3 and V4 of the round 2026-12-26).

    pytest tests/browser/test_motor_twin_scene.py --run-browser

The scene has no physics: these tests compare what it shows with the arrays of the run."""

import json
import math
import sys

import numpy as np
import pytest

from driveflow.twin import cbridge
from tests.browser.test_gui_cross_os import CHROME, _free_port, _start, _stop, env  # noqa: F401  (fixture)

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

pytestmark = pytest.mark.browser
GL = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
NO_GL = ["--disable-gpu", "--disable-3d-apis"]


@pytest.fixture(scope="module")
def url(env):  # noqa: F811
    cmd = [sys.executable, "-m", "streamlit", "run", "src/driveflow/viz/app.py", "--server.headless", "true", "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false", "--server.port", str(_free_port())]  # as `spade gui`
    proc, base = _start(cmd, env)
    yield base
    _stop(proc)


def open_scene(p, url, args=GL, fault=None, **context):
    """(browser, page, requests) with the page run and the scene open."""
    try:
        browser = p.chromium.launch(args=args)
    except Exception:  # no Playwright browser of this version: the system Chrome
        browser = p.chromium.launch(args=args, executable_path=CHROME)
    page = browser.new_context(**{"viewport": {"width": 1400, "height": 1000}, **context}).new_page()
    seen = []
    page.on("request", lambda r: seen.append(r.url))
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(url, wait_until="domcontentloaded")
    page.goto(url + "/motor_twin", wait_until="domcontentloaded")
    page.get_by_role("tab", name="Simulate").click(timeout=90_000)
    page.get_by_role("button", name="Run motor twin").wait_for(timeout=90_000)
    if fault:
        page.get_by_role("combobox", name="Injected fault").click()
        page.get_by_role("option", name=fault).click()
        page.wait_for_timeout(1500)
    page.get_by_role("button", name="Run motor twin").click()
    page.get_by_text("Show the 3D scene", exact=True).wait_for(timeout=90_000)
    before = list(seen)
    assert page.locator(".twin-scene").count() == 0, "the scene was loaded before it was opened"
    page.get_by_text("Show the 3D scene", exact=True).click()
    page.locator(".twin-scene[data-ready='1']").wait_for(timeout=90_000)
    page.wait_for_timeout(300)
    return browser, page, seen, before


def seek(page, i):
    page.locator(".twin-seek").evaluate("(e, i) => { e.value = String(i); e.dispatchEvent(new Event('input', {bubbles: true})); }", i)
    return page.locator(".twin-scene").evaluate("e => ({...e.dataset})")


def expected(fault=None):
    from driveflow.viz.adapters import motor_twin_adapter as twin

    p = {"fault": fault, "severity": None}
    return twin.run(None, 200.0, 60.0, 0.6, **p)["signals"]


def test_v1_angle_and_values_are_those_of_the_run_and_v4_no_outside_request(url, tmp_path):
    sig = expected()
    with sync_playwright() as p:
        browser, page, seen, before = open_scene(p, url)
        # since 2026-12-27 the first tab of the page, the test bench, loads the same three.js and models: what must
        # wait until the person asks for it is this scene (open_scene checks that it was not on the page)
        worst = 0.0
        for i in np.linspace(0, len(sig["t_s"]) - 1, 20).astype(int):
            d = seek(page, int(i))
            shown = json.loads(d["values"])
            assert int(d["index"]) == i
            for k in ("t_s", "omega_rad_s", "torque_nm", "i_a_a", "i_b_a", "i_c_a", "temp_winding_c", "v_dc_v", "voltage_use"):
                assert shown[k] == float(sig[k][i]), (k, i)
            worst = max(worst, abs(float(d["angleDeg"]) - math.degrees(sig["theta_m_rad"][i])))
        assert worst <= 1.0 and d["rotor"] == "node" and d["missing"] == ""
        # frames stamped 50 ms before the click: the first step must not go back to sample -1
        page.evaluate("() => { const f = window.requestAnimationFrame.bind(window); window.requestAnimationFrame = (g) => f((t) => g(t - 50)); }")
        page.get_by_role("button", name="Play", exact=True).click()
        page.wait_for_timeout(1200)
        d = page.locator(".twin-scene").evaluate("e => ({...e.dataset})")
        assert page.errors == []
        # from the moment the scene is opened; the app's own tab icon is another matter (AI-N87)
        outside = [u for u in seen[len(before):] if not u.startswith((url, url.replace("http", "ws"), "data:", "blob:"))]
        assert outside == [], outside
        browser.close()
    print(json.dumps({"V1_worst_angle_deg": worst, "V4_outside_requests": 0}))


def test_v3_without_webgl_a_still_image_and_the_same_values(url):
    sig = expected()
    with sync_playwright() as p:
        browser, page, *_ = open_scene(p, url, args=NO_GL)
        d = seek(page, 100)
        assert d["mode"] == "still" and json.loads(d["values"])["omega_rad_s"] == float(sig["omega_rad_s"][100])
        assert page.locator(".twin-still").evaluate("e => e.complete && e.naturalWidth > 0") and page.locator(".twin-gl").is_hidden()
        assert "no WebGL" in page.locator(".twin-msg").inner_text() and page.errors == []
        browser.close()


def test_v3_reduced_motion_never_animates_and_390_px_fits(url):
    with sync_playwright() as p:
        browser, page, *_ = open_scene(p, url, reduced_motion="reduce", viewport={"width": 390, "height": 844})
        a = page.locator(".twin-scene").evaluate("e => e.dataset.index")
        page.wait_for_timeout(1000)
        assert page.locator(".twin-scene").evaluate("e => e.dataset.index") == a == "0"
        assert "Reduced motion" in page.locator(".twin-msg").inner_text()
        box = page.locator(".twin-scene").evaluate("e => [e.scrollWidth, e.clientWidth, e.getBoundingClientRect().right]")
        assert box[0] <= box[1] + 1 and box[2] <= 390 and page.errors == []
        browser.close()


@pytest.mark.skipif(not cbridge.available()[0], reason=cbridge.available()[1])
def test_a_fault_is_named_and_a_trip_reaches_the_screen(url):
    with sync_playwright() as p:
        browser, page, *_ = open_scene(p, url, fault="Open phase")
        last = int(page.locator(".twin-seek").get_attribute("max"))
        d = json.loads(seek(page, last)["values"])
        assert d["state"] == "TRIPPED" and d["fault"] == "Open phase" and json.loads(seek(page, 0)["values"])["fault"] == ""
        assert page.errors == []
        browser.close()
