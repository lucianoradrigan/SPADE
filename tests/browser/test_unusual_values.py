"""The assistant's panel in a real browser when the values are unusual (criterion R6 of docs/audit/realistic_values/criteria.md)."""

import os
from pathlib import Path

import pytest

from tests.browser.test_gui_cross_os import _button, _dock, _exceptions, _settle, browser, env, examples_gui  # noqa: F401


def _open(b, base, page_name, width=1440):
    ctx = b.new_context(viewport={"width": width, "height": 900})
    page = ctx.new_page()
    page.set_default_timeout(60000)
    page.goto(base + "/", wait_until="domcontentloaded")
    _settle(page)
    page.goto(f"{base}/{page_name}", wait_until="domcontentloaded")
    _settle(page)
    return page


def _type(page, label, value):
    box = page.get_by_label(label, exact=True).first
    box.fill(value)
    box.press("Enter")
    _settle(page)


def _shot(page, name):
    if os.environ.get("SPADE_BROWSER_SHOTS"):
        page.screenshot(path=str(Path(os.environ["SPADE_BROWSER_SHOTS"]) / name))


R_S = "Stator resistance r_s (Ω)"


def test_the_assistant_appears_and_its_suggestion_is_taken(browser, examples_gui):  # noqa: F811
    page = _open(browser, examples_gui, "pmsm")
    try:
        assert not _dock(page).count() or not _dock(page).is_visible()
        _type(page, R_S, "50")
        dock = _dock(page)
        dock.locator(".dock-apply").wait_for(state="visible")
        text = dock.inner_text()
        assert "not very realistic" in text and "usual: 1 to 60 %" in text and "50 Ω → " in text
        _shot(page, "unusual_pmsm.png")
        assert _button(page, "Generate PMSM cloud").is_enabled()
        dock.locator(".dock-apply").click()
        page.wait_for_function("() => { const e = document.querySelector(\"input[aria-label='Stator resistance r_s (Ω)']\"); return e && parseFloat(e.value) < 1; }")
        _settle(page)
        assert not _exceptions(page) and (not _dock(page).count() or not _dock(page).is_visible())
    finally:
        page.context.close()


def test_keeping_the_values_lets_them_run_and_the_panel_stays_away(browser, examples_gui):  # noqa: F811
    page = _open(browser, examples_gui, "dcdc_converters")
    try:
        page.get_by_text("Plant parameters").first.click()
        _type(page, "Inductance L (µH)", "1")
        dock = _dock(page)
        dock.locator(".dock-keep").wait_for(state="visible")
        _shot(page, "unusual_buck.png")
        dock.locator(".dock-keep").click()
        dock.locator(".dock-panel").wait_for(state="hidden")
        _button(page, "Generate Buck scenario").click()
        _settle(page)
        assert not _exceptions(page) and page.get_by_label("Inductance L (µH)", exact=True).first.input_value().startswith("1")
        assert not _dock(page).count() or not _dock(page).is_visible()
        _type(page, "Inductance L (µH)", "2")                     # another unusual value: the assistant speaks again
        _dock(page).locator(".dock-keep").wait_for(state="visible")
    finally:
        page.context.close()


@pytest.mark.parametrize("width", [390])
def test_the_panel_fits_a_small_screen(browser, examples_gui, width):  # noqa: F811
    page = _open(browser, examples_gui, "pmsm", width)
    try:
        _type(page, R_S, "50")
        _dock(page).locator(".dock-apply").wait_for(state="visible")
        box = _dock(page).locator(".dock-panel").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width
        for b in (".dock-apply", ".dock-keep"):
            inner = _dock(page).locator(b).bounding_box()
            assert inner["y"] + inner["height"] <= box["y"] + box["height"] + 1
        _shot(page, "unusual_390.png")
    finally:
        page.context.close()
