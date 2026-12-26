"""MT11b: captures of the 3D scene and its still image, from the real page in Chromium.

    python -m experiments.motor_twin.mt11b_scene           # captures to docs/audit/motor_twin/scene/
    python -m experiments.motor_twin.mt11b_scene --still   # also writes assets/motor_twin/still.webp"""

import io
import os
import sys
import tempfile
import time

from PIL import Image
from playwright.sync_api import sync_playwright

from driveflow.viz.components.motor_twin_scene import ASSETS
from experiments.motor_twin import common
from tests.browser import test_motor_twin_scene as bt


def stage(page) -> Image.Image:
    page.wait_for_timeout(900)
    return Image.open(io.BytesIO(page.locator(".twin-scene").screenshot())).convert("RGB")


def main():
    out = common.OUT / "scene"
    out.mkdir(exist_ok=True)
    port = bt._free_port()
    with tempfile.TemporaryDirectory() as ws:
        env = {**os.environ, "SPADE_WORKSPACE": ws, "TF_CPP_MIN_LOG_LEVEL": "3"}
        proc, url = bt._start([sys.executable, "-m", "streamlit", "run", "src/driveflow/viz/app.py", "--server.headless", "true", "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false", "--server.port", str(port)], env)
        try:
            with sync_playwright() as p:
                browser, page, *_ = bt.open_scene(p, url)
                print("errors:", page.errors, page.locator(".twin-scene").evaluate("e => ({...e.dataset, values: ''})"))
                stage(page).save(out / "stopped.webp", quality=80)
                if "--still" in sys.argv:
                    Image.open(io.BytesIO(page.locator(".twin-gl").screenshot())).convert("RGB").save(ASSETS / "still.webp", quality=82)
                bt.seek(page, 350)
                stage(page).save(out / "running.webp", quality=80)
                page.get_by_role("button", name="See inside").click()
                page.get_by_role("button", name="Motor", exact=True).click()
                stage(page).save(out / "inside.webp", quality=80)
                browser.close()
                for fault, name, at in (("Partial demagnetization", "fault", 450), ("Open phase", "tripped", 590)):
                    browser, page, *_ = bt.open_scene(p, url, fault=fault)
                    bt.seek(page, at)
                    stage(page).save(out / f"{name}.webp", quality=80)
                    browser.close()
        finally:
            bt._stop(proc)
    print("written:", sorted(f.name for f in out.iterdir()))


if __name__ == "__main__":
    t = time.time()
    main()
    print(f"{time.time() - t:.0f} s")
