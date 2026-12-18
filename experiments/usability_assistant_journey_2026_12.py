"""Round 2026-12-18 T3: the assistant journey with the real local model, in a real browser (Playwright, Chrome).

The rest of the usability review (`experiments/usability_audit_2026_12.py`) runs with Ollama unreachable. This journey
needs the model (`qwen3.5:9b` through the local Ollama, the whole model on the GPU) and runs once, after the GPU
measurements. Everything SPADE produces is simulated.

Steps, timed, each with a screenshot:
1. a simulation asked in natural language (Spanish), with a value relative to the rating;
2. "How do I compare two experiments?" (a usage question);
3. a theory question;
4. when the assistant asks back, the answers a user would give (at most two);
5. the Run button (the confirmation), then the queued job processed;
6. the run found on Experiment Runs.

    python experiments/usability_assistant_journey_2026_12.py --out <dir>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from tests.browser import test_gui_cross_os as B  # noqa: E402

TURNS = [
    ("nl_simulation", "Quiero simular el motor DC estándar con un PI a la mitad de su velocidad nominal durante 0,5 s."),
    ("how_do_i", "How do I compare two experiments?"),
    ("theory", "¿Por qué un controlador PI puede tener sobrepaso?"),
]


def _messages(page) -> int:
    return page.locator("[data-testid='stChatMessage']").count()


def _last_message(page) -> str:
    loc = page.locator("[data-testid='stChatMessage']")
    return loc.nth(loc.count() - 1).inner_text() if loc.count() else ""


def turn(page, text: str, wait_s: int = 240) -> dict:
    n0 = _messages(page)
    box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
    box.fill(text)
    t0 = time.time()
    box.press("Enter")
    while time.time() - t0 < wait_s:
        if _messages(page) >= n0 + 2:
            break
        page.wait_for_timeout(300)
    seen = time.time() - t0
    B._settle(page, timeout=wait_s)
    return {"user": text, "answer_on_screen_s": round(seen, 1), "settled_s": round(time.time() - t0, 1),
            "answer": _last_message(page)[:1500], "exceptions": B._exceptions(page)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ws = Path(tempfile.mkdtemp(prefix="spade_usab_asst_"))
    env = {**os.environ, "SPADE_WORKSPACE": str(ws), "TF_CPP_MIN_LOG_LEVEL": "3"}
    exe = shutil.which("spade")
    port = str(B._free_port())
    cmd = [exe, "gui", "--port", port] if exe else [sys.executable, "-m", "driveflow.spade_cli", "gui", "--port", port]
    proc, base = B._start(cmd, env)
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    kw = {"executable_path": B.CHROME} if Path(B.CHROME).exists() else {}
    browser = pw.chromium.launch(args=["--no-sandbox"], **kw)
    res = {"started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "steps": []}
    t_all = time.time()
    clicks = 0
    try:
        page = browser.new_context(viewport={"width": 1440, "height": 1300}).new_page()
        page.set_default_timeout(180000)
        page.goto(base + "/", wait_until="domcontentloaded")
        B._settle(page)
        page.goto(base + "/assistant", wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid='stChatInputTextArea'], textarea", timeout=120000)
        B._settle(page)
        for name, text in TURNS:
            r = turn(page, text)
            r["step"] = name
            page.screenshot(path=str(out / f"assistant_journey_{name}.png"), full_page=True)
            res["steps"].append(r)
            print(name, r["answer_on_screen_s"], flush=True)
        # the draft from turn 1 is still the proposal only if the later turns did not change it; propose it again if needed
        run_btn = B._button(page, "Run")
        # what a user would answer when the assistant asks back, at most twice
        for k, text in enumerate(["Vuelve a proponer la simulación del motor DC a la mitad de la velocidad nominal.", "Sí, 150 rad/s."]):
            if not B._button(page, "Run").is_disabled():
                break
            r = turn(page, text)
            r["step"] = f"answer_back_{k + 1}"
            res["steps"].append(r)
            page.screenshot(path=str(out / f"assistant_journey_answer_back_{k + 1}.png"), full_page=True)
        t0 = time.time()
        run_btn = B._button(page, "Run")
        res["turns_until_proposal"] = sum(1 for x in res["steps"] if "user" in x)
        res["run_enabled"] = not run_btn.is_disabled()
        if res["run_enabled"]:
            run_btn.click()
            clicks += 1
            B._settle(page, timeout=300)
            proc_btn = page.get_by_role("button", name=re.compile("Process queued jobs here"))
            if proc_btn.count():
                proc_btn.first.click()
                clicks += 1
                B._settle(page, timeout=600)
        res["steps"].append({"step": "confirm_and_process", "s": round(time.time() - t0, 1), "exceptions": B._exceptions(page),
                             "jobs_text": next((ln for ln in B._main_text(page).splitlines() if re.search(r"job|queued|running|done|completed", ln, re.I)), "")[:300]})
        page.screenshot(path=str(out / "assistant_journey_confirmed.png"), full_page=True)
        page.goto(base + "/experiment_runs", wait_until="domcontentloaded")
        page.wait_for_function("() => { const m = document.querySelector(\"[data-testid='stMain']\"); return m && m.innerText.trim().length > 40; }",
                               timeout=180000)
        B._settle(page)
        txt = B._main_text(page)
        res["runs_page_lists_a_run"] = bool(re.search(r"dc_perm_ex|DC motor|assistant", txt, re.I)) and not re.search(r"no runs yet", txt, re.I)
        res["runs_page_excerpt"] = txt[:800]
        page.screenshot(path=str(out / "assistant_journey_runs.png"), full_page=True)
        clicks += 1
    except Exception as exc:  # noqa: BLE001
        res["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
    finally:
        res["seconds"] = round(time.time() - t_all, 1)
        res["clicks"] = clicks
        browser.close()
        pw.stop()
        B._stop(proc)
        (out / "assistant_journey.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
