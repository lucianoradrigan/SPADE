"""MT11: the Motor Twin page in a real browser: open, simulate, compare, targets and report, at 1400 and 390 px.

    pytest tests/browser/test_motor_twin_page.py --run-browser"""

import pytest

from driveflow.twin import cbridge
from tests.browser.test_motor_twin_scene import CHROME, env, url  # noqa: F401  (fixtures)

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

pytestmark = pytest.mark.browser


@pytest.mark.parametrize("size", [(1400, 1000), (390, 844)], ids=["desktop", "390px"])
def test_open_simulate_compare_and_read_the_report(url, size):  # noqa: F811
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:  # no Playwright browser of this version: the system Chrome
            browser = p.chromium.launch(executable_path=CHROME)
        page = browser.new_context(viewport={"width": size[0], "height": size[1]}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url, wait_until="domcontentloaded")
        page.goto(url + "/motor_twin", wait_until="domcontentloaded")

        def clean(step):
            assert page.locator('[data-testid="stException"]').count() == 0, step
            wide = page.locator('[data-testid="stMain"]').evaluate("e => e.scrollWidth - e.clientWidth")
            assert wide <= 1, (step, wide)

        page.locator('.tb[data-ready="1"]').wait_for(timeout=90_000)      # the bench is the first tab
        clean("test bench")
        page.get_by_role("tab", name="Simulate").click()
        page.get_by_role("button", name="Run motor twin").wait_for(timeout=90_000)
        clean("open")
        page.get_by_role("button", name="Run motor twin").click()
        page.get_by_text("Show the 3D scene").wait_for(timeout=90_000)
        page.locator(".js-plotly-plot:visible").first.wait_for(timeout=60_000)
        clean("simulate")
        page.get_by_role("tab", name="Compare").click()
        page.get_by_role("button", name="Compare controllers").wait_for(timeout=30_000)
        page.get_by_text("Boards", exact=True).locator("visible=true").first.click()
        if cbridge.available()[0]:
            page.get_by_role("button", name="Compare boards").click(timeout=30_000)
            page.locator('[role="tabpanel"]:visible .js-plotly-plot').first.wait_for(timeout=90_000)
        else:                    # Windows, or no gcc: the page says so
            page.get_by_text("Not available here").locator("visible=true").first.wait_for(timeout=30_000)
        clean("compare")
        page.get_by_role("tab", name="Targets").click()
        page.get_by_text("Raspberry Pi 5").locator("visible=true").first.wait_for(timeout=30_000)
        clean("targets")
        page.get_by_role("tab", name="Gate report").click()
        page.get_by_text("INCOMPLETE").locator("visible=true").first.wait_for(timeout=60_000)
        clean("gate")
        assert errors == []
        browser.close()
