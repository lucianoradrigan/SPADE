"""AI-N87: started with the plain `streamlit run`, the app asks nothing of the outside: no icon font, no usage statistics.

    pytest tests/browser/test_offline_load.py --run-browser"""

import sys

import pytest

from tests.browser.test_gui_cross_os import CHROME, _free_port, _start, _stop, env  # noqa: F401  (fixture)

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

pytestmark = pytest.mark.browser


def test_no_request_leaves_the_computer_on_any_page(env):  # noqa: F811
    from driveflow.viz.app import PAGES

    proc, url = _start([sys.executable, "-m", "streamlit", "run", "src/driveflow/viz/app.py", "--server.headless", "true", "--server.port", str(_free_port())], env)
    seen = []
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch()
            except Exception:  # no Playwright browser of this version: the system Chrome
                browser = p.chromium.launch(executable_path=CHROME)
            page = browser.new_page()
            page.on("request", lambda r: seen.append(r.url))
            for path in ["", *(item[0].rsplit("/", 1)[-1][:-3] for items in PAGES.values() for item in items)]:
                page.goto(f"{url}/{path}", wait_until="domcontentloaded")
                page.locator('[data-testid="stAppViewContainer"] h1, [data-testid="stMain"] .spade-page-title, [data-testid="stMain"] h2').first.wait_for(timeout=90_000)
                page.wait_for_timeout(700)
            icon = page.locator("link[rel~='icon']").first.get_attribute("href")
            browser.close()
    finally:
        _stop(proc)
    outside = sorted({u for u in seen if not u.startswith((url, url.replace("http", "ws"), "data:", "blob:"))})
    assert len(seen) > 50 and outside == [], outside
    assert "/media/" in icon or icon.startswith("data:"), icon
