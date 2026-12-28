"""S-34: are the simulated points of the PMSM page really drawn? Counts them in pictures of the page, in Chrome, with the card and without it.

    PYTHONPATH=src:. python experiments/gui_pmsm_points.py --url http://127.0.0.1:8765 [--tries 6] [--dense]
"""

from __future__ import annotations

import argparse
import io
import json
import time


def points(png: bytes) -> int:
    """Pixels with the blue or violet of the two sets of points, inside the axes."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    h, w, _ = a.shape
    a = a[int(h * 0.18):int(h * 0.85), int(w * 0.1):int(w * 0.95)]
    return int(((a[..., 2] > a[..., 0] + 45) & (a[..., 2] > 120)).sum())


def main() -> None:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", required=True)
    ap.add_argument("--tries", type=int, default=6)
    ap.add_argument("--dense", action="store_true", help="the most points that the page allows")
    args = ap.parse_args()
    out = {}
    with sync_playwright() as pw:
        for card, flags in (("card", ["--ignore-gpu-blocklist", "--enable-gpu"]), ("no card", ["--disable-gpu"])):
            b = pw.chromium.launch(channel="chrome", args=flags)
            row, seconds = [], []
            for _ in range(args.tries):  # a new page each time: the button stays off until a control changes
                page = b.new_page(viewport={"width": 1920, "height": 960}, color_scheme="dark")
                page.set_default_timeout(60000)
                page.goto(args.url)  # the root first (repository convention)
                page.get_by_text("Engineering workflow", exact=True).wait_for()
                page.locator('[data-testid="stSidebarNavLink"]').filter(has_text="PMSM").click()
                go = page.get_by_role("button", name="Generate PMSM cloud")
                go.wait_for()
                if args.dense:
                    for name, key in (("Current-magnitude steps", "End"), ("Trajectory sample density", "Home")):
                        page.get_by_role("slider", name=name).press(key)
                        page.wait_for_timeout(1500)
                t = time.monotonic()
                go.click()
                plot = page.locator(".js-plotly-plot").first
                plot.wait_for()
                seconds.append(round(time.monotonic() - t, 1))
                page.wait_for_timeout(2500)
                plot.scroll_into_view_if_needed()
                row.append(points(plot.screenshot()))
            gl = "() => { const x = document.createElement('canvas').getContext('webgl'), e = x && x.getExtension('WEBGL_debug_renderer_info'); return e ? x.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'none'; }"
            out[card] = {"webgl": page.evaluate(gl), "pixels": row, "without_points": sum(n < 300 for n in row), "seconds_to_the_plot": seconds,
                         "traces": page.evaluate("() => document.querySelector('.js-plotly-plot')._fullData.map(t => [t.type, t.x.length])")}
            b.close()
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
