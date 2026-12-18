"""Round 2026-12-18 T3: usability audit of the GUI in a real browser (Playwright, Chromium). Evidence only: it changes nothing.

**Parts:**
- `sweep`: each of the 18 pages, recording:
  - time to render;
  - screenshots at 1440 px and 390 px;
  - exceptions;
  - the SIMULATED label;
  - forbidden words ("live", "production ready", "hardware verified");
  - numeric controls whose label has no unit;
  - images without alt text;
  - keyboard focus: Tab ×12, with the visible-focus style recorded;
  - horizontal overflow at 390 px;
  - the simulation action, timed, with the AI label after it.
- `journeys`: scripted user paths, each with time, clicks, errors and one screenshot per step:
  - first simulation (DC motor);
  - diagnosis;
  - comparing two runs;
  - PMSM and buck;
  - the Assistant without Ollama.

The assistant journey with the model and the clean-install journey are run separately (see `usability_2026-12.md`).

Playwright is not a SPADE dependency. This script runs with an interpreter that has it, as `scripts/release_gates.py` does.

    python experiments/usability_audit_2026_12.py --out docs/audit/usability/raw [--parts sweep journeys]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from tests.browser import test_gui_cross_os as B  # noqa: E402

FORBIDDEN = re.compile(r"\blive\b|production[- ]ready|hardware[- ]verified", re.I)
UNIT = re.compile(r"\((?:[^)]*)\)|\[[^\]]*\]|\b(?:rad/s|rpm|min⁻¹|N·m|Nm|V|A|Ω|ohm|H|mH|µH|F|µF|s|ms|µs|Hz|kHz|W|kW|%|kg·m²|Wb|°C|pu)\b")
DIMENSIONLESS = re.compile(r"seed|weight|fraction|ratio|count|number of|pole pairs|epochs|batch|horizon|steps|windows|samples|index|top|rank|"
                           r"\bD[0-2]\b|shift|level|severity|percent|episodes|repetitions|runs|points|n_", re.I)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Run:
    def __init__(self, out: Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        ws = Path(tempfile.mkdtemp(prefix="spade_usab_"))
        # Ollama is pointed at a closed port: the page sweep and the "no Ollama" journey; the system service is untouched
        self.env = {**os.environ, "SPADE_WORKSPACE": str(ws), "TF_CPP_MIN_LOG_LEVEL": "3", "OLLAMA_HOST": f"127.0.0.1:{free_port()}"}
        exe = shutil.which("spade")
        port = str(free_port())
        cmd = [exe, "gui", "--port", port] if exe else [sys.executable, "-m", "driveflow.spade_cli", "gui", "--port", port]
        self.proc, self.base = B._start(cmd, self.env)
        from playwright.sync_api import sync_playwright

        self.pw = sync_playwright().start()
        kw = {"executable_path": B.CHROME} if Path(B.CHROME).exists() else {}
        self.browser = self.pw.chromium.launch(args=["--no-sandbox"], **kw)

    def close(self):
        self.browser.close()
        self.pw.stop()
        B._stop(self.proc)

    def page(self, name: str, width: int = 1440, reduced: bool = False):
        ctx = self.browser.new_context(viewport={"width": width, "height": 1100 if width > 500 else 844},
                                       reduced_motion="reduce" if reduced else "no-preference")
        page = ctx.new_page()
        page.set_default_timeout(180000)
        t0 = time.time()
        page.goto(self.base + "/", wait_until="domcontentloaded")
        B._settle(page)
        if name != "overview":
            page.goto(f"{self.base}/{name}", wait_until="domcontentloaded")
        page.wait_for_function("() => { const m = document.querySelector(\"[data-testid='stMain']\"); return m && m.innerText.trim().length > 40; }",
                               timeout=180000)
        B._settle(page)
        return page, time.time() - t0

    def shot(self, page, name: str) -> str:
        p = self.out / f"{name}.png"
        page.screenshot(path=str(p), full_page=True)
        return p.name


def numeric_labels(page) -> list:
    js = """() => [...document.querySelectorAll("[data-testid='stNumberInput'], [data-testid='stSlider']")].map(w => {
        const l = w.querySelector("[data-testid='stWidgetLabel']"); return l ? l.innerText.trim() : '(no label)'; })"""
    return page.evaluate(js)


def images_without_alt(page) -> list:
    return page.evaluate("""() => [...document.querySelectorAll("[data-testid='stMain'] img")].filter(i => !(i.alt || '').trim())
                            .map(i => (i.src || '').slice(0, 80))""")


def focus_walk(page, n: int = 12) -> list:
    out = []
    page.evaluate("() => { const m = document.querySelector(\"[data-testid='stMain']\"); if (m) m.focus(); }")
    for _ in range(n):
        page.keyboard.press("Tab")
        out.append(page.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return {tag: 'body'};
            const s = getComputedStyle(e); const r = e.getBoundingClientRect();
            return {tag: e.tagName.toLowerCase(), name: (e.getAttribute('aria-label') || e.innerText || e.value || '').trim().slice(0, 50),
                    outline: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0, shadow: s.boxShadow !== 'none',
                    visible: r.width > 0 && r.height > 0}; }"""))
    return out


def overflow_x(page) -> bool:
    return page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 2")


def sweep(run: Run) -> list:
    res = []
    for name, action in B.ACTIONS.items():
        for attempt in (1, 2):
            try:
                res.append(sweep_page(run, name, action))
                break
            except Exception as exc:  # noqa: BLE001 - evidence: a page that does not answer is itself a finding
                print(name, "attempt", attempt, "failed:", type(exc).__name__, str(exc)[:160], flush=True)
                if attempt == 2:
                    res.append({"page": name, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
                time.sleep(30)
    return res


def sweep_page(run: Run, name: str, action) -> dict:
    if True:
        rec = {"page": name}
        page, rec["render_s"] = run.page(name)
        text = B._main_text(page)
        rec.update({"exceptions": B._exceptions(page), "simulated_label": "simulated" in text.lower(),
                    "forbidden": sorted(set(m.group(0) for m in FORBIDDEN.finditer(text))),
                    "numeric_without_unit": [lb for lb in numeric_labels(page) if not UNIT.search(lb) and not DIMENSIONLESS.search(lb)],
                    "images_without_alt": images_without_alt(page), "screenshot": run.shot(page, f"page_{name}_1440")})
        rec["focus"] = focus_walk(page)
        if action:
            tab, button = action if isinstance(action, tuple) else (None, action)
            try:
                if tab:
                    page.get_by_role("tab", name=tab).click()
                    B._settle(page)
                t0 = time.time()
                B._button(page, button).click()
                B._settle(page, timeout=600)
                rec["action"] = {"button": button, "seconds": round(time.time() - t0, 1), "exceptions": B._exceptions(page)}
                after = B._main_text(page)
                rec["action"]["simulated_after"] = "simulated" in after.lower()
                rec["action"]["ai_label_after"] = B.SUGGESTION in after
                rec["action"]["forbidden_after"] = sorted(set(m.group(0) for m in FORBIDDEN.finditer(after)))
                rec["action"]["screenshot"] = run.shot(page, f"page_{name}_after_action")
            except Exception as exc:  # noqa: BLE001 - evidence, not a test
                rec["action"] = {"button": button, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        page.context.close()
        mob, _ = run.page(name, width=390, reduced=True)
        rec["mobile_390"] = {"overflow_x": overflow_x(mob), "screenshot": run.shot(mob, f"page_{name}_390"),
                             "exceptions": B._exceptions(mob)}
        mob.context.close()
        print(name, json.dumps({k: rec[k] for k in ("render_s", "simulated_label", "forbidden", "numeric_without_unit")}, ensure_ascii=False), flush=True)
        return rec


class Journey:
    def __init__(self, run: Run, name: str):
        self.run, self.name, self.steps, self.clicks, self.errors, self.t0 = run, name, [], 0, [], time.time()

    def step(self, page, what: str):
        self.steps.append({"step": what, "t_s": round(time.time() - self.t0, 1), "screenshot": self.run.shot(page, f"j_{self.name}_{len(self.steps):02d}"),
                           "exceptions": B._exceptions(page)})
        self.errors += B._exceptions(page)

    def click(self, page, locator):
        try:
            locator.click(timeout=60000)
        except Exception:  # noqa: BLE001 - an overlay (sidebar resize handle) can intercept a real click; a user's click lands
            locator.scroll_into_view_if_needed(timeout=60000)
            locator.evaluate("e => e.click()")
        self.clicks += 1
        B._settle(page, timeout=600)

    def result(self, **extra) -> dict:
        return {"journey": self.name, "seconds": round(time.time() - self.t0, 1), "clicks": self.clicks, "errors": self.errors, "steps": self.steps, **extra}


def _set_number(page, label: str, value) -> bool:
    """A number input by its label; a slider (slider_with_custom) is set through its "Custom value" box."""
    box = page.locator("[data-testid='stNumberInput']").filter(has_text=label)
    if box.count() == 0:
        sl = page.locator("[data-testid='stSlider']").filter(has_text=label)
        if sl.count() == 0:
            return False
        # the "Custom value" checkbox right after this slider
        cb = sl.first.locator("xpath=following::label[contains(., 'Custom value')][1]")
        cb.click()
        B._settle(page)
        box = page.locator("[data-testid='stNumberInput']").filter(has_text=f"{label} (custom)")
        if box.count() == 0:
            return False
    inp = box.first.locator("input")
    inp.fill(str(value))
    inp.press("Enter")
    B._settle(page)
    return True


def journeys(run: Run) -> list:
    out = []
    for fn in (j_first_simulation, j_diagnosis, j_pmsm_buck, j_compare, j_no_ollama):
        try:
            out += fn(run)
        except Exception as exc:  # noqa: BLE001 - a journey that breaks is itself evidence
            out.append({"journey": fn.__name__, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
    return out


def j_first_simulation(run: Run) -> list:
    out = []
    # 2. first simulation: DC motor with PI, change load and speed, read the result
    j = Journey(run, "first_simulation")
    page, _ = run.page("dc_motor")
    j.step(page, "DC Motor page opened")
    visible_before = numeric_labels(page)
    # the load is in the "Parameters" tab, inside the collapsed "Advanced: plant, load, supply, limits" expander
    j.click(page, page.get_by_role("tab", name="Parameters"))
    adv = page.locator("[data-testid='stExpander'] summary").filter(has_text="Advanced: plant, load")
    if adv.count():
        j.click(page, adv.first)
    labels = [lb for lb in numeric_labels(page) if lb]
    speed = next((lb for lb in labels if re.search(r"speed|ω|omega|reference", lb, re.I)), None)
    load = next((lb for lb in labels if re.search(r"load|torque", lb, re.I)), None)
    found = {"speed_control": speed, "load_control": load}
    if speed:
        found["speed_set"] = _set_number(page, speed.split("\n")[0], 120)
        j.clicks += 1
    if load:
        found["load_set"] = _set_number(page, load.split("\n")[0], 0.5)
        j.clicks += 1
    j.step(page, "speed and load set")
    j.click(page, B._button(page, "Run simulation"))
    j.step(page, "simulation run, result shown")
    found["result_mentions_settling"] = bool(re.search(r"settl|establec", B._main_text(page), re.I))
    out.append(j.result(controls=found, numeric_labels=labels,
                        load_visible_without_opening_advanced=any(re.search(r"load", lb, re.I) for lb in visible_before)))
    page.context.close()
    return out


def j_diagnosis(run: Run) -> list:
    out = []
    # 3. diagnosis: a fault, the AI suggestion, then the out-of-envelope box
    j = Journey(run, "diagnosis")
    page, _ = run.page("ai_diagnostics")
    j.step(page, "AI Diagnostics opened")
    fault = page.locator("[data-testid='stSelectbox']").filter(has_text="Fault condition").first
    opts = []
    if fault.count():
        j.click(page, fault.locator("input").first)
        opts = [o.inner_text() for o in page.locator("[role='option']").all()][:12]
        pick = next((o for o in opts if re.search(r"fault|open|short|bearing|demag|race|ball|cage", o, re.I) and not re.search(r"healthy", o, re.I)), None)
        if pick:
            j.click(page, page.get_by_role("option", name=pick).first)
    j.step(page, "fault chosen")
    j.click(page, B._button(page, "Generate"))
    txt = B._main_text(page)
    j.step(page, "suggestion shown")
    diag = {"fault_options": opts, "ai_label": B.SUGGESTION in txt, "outside_box_default": B.OUTSIDE in txt}
    # out of the trained envelope: 350 rad/s through "Custom value"
    diag["speed_350_set"] = _set_number(page, "Speed setpoint ω_ref (rad/s)", 350)
    j.clicks += 2
    j.click(page, B._button(page, "Generate"))
    txt = B._main_text(page)
    j.step(page, "350 rad/s: out-of-envelope box")
    diag["outside_box_at_350"] = B.OUTSIDE in txt and "no diagnosis" in txt
    diag["prediction_hidden_at_350"] = "Classifier output" not in txt
    out.append(j.result(**diag))
    page.context.close()
    return out


def j_pmsm_buck(run: Run) -> list:
    out = []
    # 6. PMSM and buck
    for name, button in (("pmsm", "Generate PMSM cloud"), ("dcdc_converters", "Generate Buck scenario")):
        j = Journey(run, f"{name}_simulation")
        page, _ = run.page(name)
        j.step(page, f"{name} opened")
        j.click(page, B._button(page, button))
        j.step(page, "result shown")
        out.append(j.result(simulated="simulated" in B._main_text(page).lower()))
        page.context.close()
    return out


def j_compare(run: Run) -> list:
    out = []
    # 5. compare two runs in Experiment Runs (two jobs queued and processed by the page's local worker)
    j = Journey(run, "compare_runs")
    page, _ = run.page("experiment_runs")
    j.step(page, "Experiment Runs opened")
    queued = 0
    new = page.locator("[data-testid='stExpander'] summary").filter(has_text="New experiment")
    if new.count():
        j.click(page, new.first)
    for _ in range(2):
        try:
            j.click(page, B._button(page, "Queue experiment"))
            queued += 1
        except Exception as exc:  # noqa: BLE001
            j.errors.append(f"queue: {exc}"[:200])
    j.step(page, f"{queued} jobs queued")
    worker = None
    for label in ("Start local worker", "Process queued jobs"):
        b = B._button(page, label)
        if b.count():
            worker = label
            j.click(page, b)
            break
    deadline = time.time() + 900
    while time.time() < deadline and not re.search(r"\b0 running · 0 queued", B._main_text(page), re.I):
        page.wait_for_timeout(5000)
        page.reload()
        B._settle(page)
    j.step(page, "jobs finished (or timed out)")
    ms = page.get_by_label("Runs to compare (first = baseline)")
    compared = False
    if ms.count():
        try:
            box = page.locator("[data-testid='stMultiSelect']").filter(has_text="Runs to compare").first.locator("input").first
            for _ in range(2):
                j.click(page, box)
                page.keyboard.press("ArrowDown")
                page.keyboard.press("Enter")
                B._settle(page, timeout=600)
            page.keyboard.press("Escape")
            B._settle(page, timeout=600)
            j.step(page, "comparison")
            compared = True
        except Exception as exc:  # noqa: BLE001
            j.errors.append(f"compare: {exc}"[:200])
    j.step(page, "two runs selected for comparison")
    txt = B._main_text(page)
    out.append(j.result(worker_button=worker, compared=compared, all_done=bool(re.search(r"\b0 running · 0 queued", txt, re.I)),
                        comparison_shown=bool(re.search(r"baseline", txt, re.I)) and "Select at least two runs" not in txt))
    page.context.close()
    return out


def j_no_ollama(run: Run) -> list:
    out = []
    # 7. the Assistant without Ollama: it warns, the rest works
    j = Journey(run, "assistant_without_ollama")
    page, _ = run.page("assistant")
    j.step(page, "Assistant opened with Ollama unreachable")
    txt = B._main_text(page)
    warn = bool(re.search(r"ollama|not reachable|not running|unavailable|no model", txt, re.I))
    page2, _ = run.page("dc_motor")
    j.click(page2, B._button(page2, "Run simulation"))
    j.step(page2, "a simulation still runs")
    out.append(j.result(warns=warn, warning_excerpt=next((ln for ln in txt.splitlines() if re.search(r"ollama", ln, re.I)), "")[:200],
                        rest_works=not B._exceptions(page2)))
    page.context.close()
    page2.context.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs/audit/usability/raw"))
    ap.add_argument("--parts", nargs="+", default=["sweep", "journeys"])
    a = ap.parse_args()
    run = Run(Path(a.out))
    data = {"base": "spade gui, Ollama unreachable (OLLAMA_HOST on a closed port)", "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        if "sweep" in a.parts:
            data["sweep"] = sweep(run)
        if "journeys" in a.parts:
            try:
                data["journeys"] = journeys(run)
            except Exception as exc:  # noqa: BLE001
                data["journeys_error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
    finally:
        run.close()
        (Path(a.out) / "audit.json").write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
