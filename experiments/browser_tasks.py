"""Plan 2026-12-19 F7.2 / round 2026-12-20: the interface checks of the user tasks, in a real browser with the real model.

For every task of a bank whose ``expect`` has ``open_page`` or ``dock``:

1. the task's first turn is typed in the Assistant page of a fresh SPADE GUI (the configured model, as a user runs it);
2. ``open_page`` holds when an "Open in the page" button of the answer opens the expected page configured by the
   assistant ("Configured by the assistant", the page's URL), with no exception and nothing launched;
3. ``dock`` holds when, on that page, the floating panel (F5) is visible and shows the example (its text has
   "SIMULATED" and more than a title).

Writes ``{task: {"open_page": bool, "dock": bool, "detail": str}}`` for ``run_tasks.py score --browser``, and one
screenshot per task. Everything is simulated; nothing is launched by these steps.

    python experiments/browser_tasks.py --tasks tests/assistant/tasks/tasks_b.json --out <dir>/browser_b.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path.cwd()  # the arm's worktree (its own code), as run_tasks.py: run this script from that checkout
CHROME = "/usr/bin/google-chrome"
OPEN_BTN = re.compile(r"^(Abrir en la página|Open in the page)\b")
CONFIGURED = "() => { const m = document.querySelector(\"[data-testid='stMain']\"); return m && m.innerText.includes('Configured by the assistant'); }"


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _settle(page, timeout=300):
    page.wait_for_selector("[data-testid='stApp']", timeout=90000)
    page.wait_for_timeout(1000)
    t0, quiet = time.time(), 0.0
    while time.time() - t0 < timeout:
        busy = page.locator("[data-testid='stStatusWidget']").count() > 0 or page.locator("[data-testid='stSpinner']").count() > 0
        quiet = 0.0 if busy else quiet + 0.5
        if quiet >= 2.0:
            return
        page.wait_for_timeout(500)


def _main(page) -> str:
    return page.locator("[data-testid='stMain']").first.inner_text()


def check(browser, base: str, task: dict, shots: Path) -> dict:
    expected = task["expect"].get("open_page") or task["expect"].get("usage_card") or task["expect"].get("example_buttons")
    ctx = browser.new_context(viewport={"width": 1440, "height": 1500})
    page = ctx.new_page()
    page.set_default_timeout(120000)
    out = {"open_page": False, "dock": False, "detail": ""}
    try:
        page.goto(base + "/", wait_until="domcontentloaded")
        _settle(page)
        page.goto(base + "/assistant", wait_until="domcontentloaded")
        _settle(page)
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill(task["turns"][0])
        box.press("Enter")
        t0 = time.time()
        btn = None
        while time.time() - t0 < 150:
            cands = page.get_by_role("button", name=OPEN_BTN)
            if cands.count() > 0:
                btn = cands.first
                break
            page.wait_for_timeout(1000)
        _settle(page)
        if btn is None:
            out["detail"] = "no 'Open in the page' button in the answer"
            page.screenshot(path=str(shots / f"{task['id']}_answer.png"), full_page=True)
            return out
        btn.click()
        page.wait_for_function(CONFIGURED, timeout=120000)
        _settle(page)
        url_ok = expected in (None, "any") or f"/{expected}" in page.url
        exc = page.locator("[data-testid='stException']").count()
        out["open_page"] = bool(url_ok and not exc)
        out["detail"] = f"url {page.url.split('/')[-1]}; exceptions {exc}"
        dock = page.locator(".spade-dock").first
        try:
            dock.wait_for(state="visible", timeout=60000)
            txt = dock.inner_text()
            out["dock"] = "SIMULATED" in txt and len(txt.strip()) > 60
            out["detail"] += f"; dock {len(txt.strip())} chars"
        except Exception as exc_dock:  # noqa: BLE001 -- recorded as a failed check
            out["detail"] += f"; dock not visible ({type(exc_dock).__name__})"
        page.screenshot(path=str(shots / f"{task['id']}_page.png"), full_page=False)
    except Exception as exc_any:  # noqa: BLE001 -- recorded as a failed check
        out["detail"] += f"; error {type(exc_any).__name__}: {str(exc_any)[:200]}"
    finally:
        ctx.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    tasks = [t for t in json.loads(Path(a.tasks).read_text(encoding="utf-8"))["tasks"] if {"open_page", "dock"} & set(t["expect"])]
    out = Path(a.out)
    shots = out.with_suffix("")
    shots.mkdir(parents=True, exist_ok=True)
    port = _port()
    env = {**os.environ, "SPADE_WORKSPACE": tempfile.mkdtemp(prefix="spade_browser_tasks_"), "PYTHONPATH": "src:."}
    log = open(shots / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "src/driveflow/viz/app.py", "--server.headless", "true",
                             "--server.port", str(port), "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false"],
                            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(240):
            try:
                with urllib.request.urlopen(base + "/_stcore/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(1)
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            kw = {"executable_path": CHROME} if Path(CHROME).exists() else {}
            browser = pw.chromium.launch(args=["--no-sandbox"], **kw)
            results = {}
            for t in tasks:
                results[t["id"]] = check(browser, base, t, shots)
                print(t["id"], results[t["id"]], flush=True)
                out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
            browser.close()
    finally:
        import signal

        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=20)
        except Exception:  # noqa: BLE001
            os.killpg(proc.pid, signal.SIGKILL)


if __name__ == "__main__":
    main()
