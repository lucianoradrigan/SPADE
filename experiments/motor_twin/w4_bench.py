"""W4 (2026-12-27): the test bench as a person uses it. Criteria K8 to K12 (criteria.md, 5.11). SIMULATED.

    python -m experiments.motor_twin.w4_bench --only k8 k9 k11 k12      (about two minutes; needs gcc and Chrome with a GPU)
    python -m experiments.motor_twin.w4_bench --only k10                (ten minutes of clock)

Each criterion writes its own part; the last call joins the parts it finds in the evidence file."""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import socket
import subprocess
import sys
import time
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlparse

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.testbench import engine, runner
from driveflow.viz.adapters import testbench_adapter as adapter
from experiments.motor_twin import common
from experiments.motor_twin.w1_engine import config_of, foc

CHROME = os.environ.get("SPADE_CHROME", "/opt/google/chrome/chrome")
GPU = ["--use-angle=vulkan", "--enable-features=Vulkan", "--ignore-gpu-blocklist", "--enable-gpu"]
SEED = 20261227
PHASE_TEXT = ["OFF", "CHARGING", "READY", "RUNNING", "STOPPING", "TRIPPED", "E-STOP"]
EVIDENCE = REPO_ROOT / "docs" / "audit" / "motor_twin" / "w4_bench.json"


# ---------------------------------------------------------------------------------------------- the page
@contextlib.contextmanager
def server():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "PYTHONPATH": f"{REPO_ROOT / 'src'}{os.pathsep}{REPO_ROOT}", "CUDA_VISIBLE_DEVICES": "-1"}
    p = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "src/driveflow/viz/app.py", "--server.headless", "true", "--server.address", "127.0.0.1", "--server.port", str(port), "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false"], cwd=REPO_ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            with contextlib.suppress(OSError):
                if urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=2).status == 200:
                    break
            time.sleep(0.5)
        yield f"http://127.0.0.1:{port}"
    finally:
        p.terminate()
        p.wait(20)


class Page:
    """The bench in Chrome, operated through its own controls."""

    def __init__(self, play, url: str, width: int = 1500, height: int = 1100, args=GPU, **context):
        self.browser = play.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None, args=[*args, "--js-flags=--expose-gc", "--enable-precise-memory-info"])
        self.page = self.browser.new_context(viewport={"width": width, "height": height}, **context).new_page()
        self.page.set_default_timeout(30_000)
        self.requests, self.errors = [], []
        self.page.on("request", lambda r: self.requests.append(r.url))
        self.page.on("websocket", lambda w: self.requests.append(w.url))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.errors.append(f"page: {e}"))
        self.page.goto(url, wait_until="load")
        if width < 800:                                   # the menu is closed on a phone
            self.page.goto(url + "/motor_twin", wait_until="load")
        else:
            self.page.get_by_role("link", name="Motor Twin").first.click(timeout=60_000)
        self.page.wait_for_selector('.tb[data-ready="1"][data-engine]', timeout=90_000)
        self.root = self.page.locator(".tb")

    def values(self) -> dict:
        return json.loads(self.root.get_attribute("data-values") or "{}")

    def do(self, name: str) -> None:
        self.page.locator(f'.tb [data-do="{name}"]').click()

    def choose(self, field: str, value: str) -> None:
        self.page.locator(f'.tb [data-set="{field}"]').evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('change')); }", value)

    def put(self, name: str, value: float) -> None:
        self.page.locator(f'.tb [data-live="{name}"]').evaluate("(e, v) => { e.value = v; e.dispatchEvent(new Event('input')); }", str(value))

    def rate(self, r) -> None:
        self.page.locator(f'.tb [data-rate="{r:g}"]').click()

    def until(self, what: str, timeout: float = 30_000) -> dict:
        self.page.wait_for_function(f"() => {{ const t = window.__tb; return t && ((v, S) => {what})(t.S.v, t.S); }}", timeout=timeout)
        return self.values()

    def hook(self) -> None:
        self.root.evaluate("e => { window.__tb = e.__bench; }")

    def start(self, **setup) -> None:
        self.hook()
        for k, v in setup.items():
            self.choose(k, v)
        self.do("power")
        self.until("v && v.phase === 2")
        self.do("run")
        self.until("v.phase === 3")

    def record(self) -> dict:
        """Set-up, commands and periods of the run, as *Save run* sends them."""
        self.root.evaluate("e => { e.__bench.S.saved = null; }")
        self.do("save")
        self.until("Boolean(S.saved)")
        return self.root.evaluate("e => ({ setup: e.__bench.S.applied, commands: e.__bench.S.saved.commands, periods: e.__bench.S.saved.periods, state_hash: e.__bench.S.saved.hash })")

    def close(self) -> None:
        self.browser.close()


# ---------------------------------------------------------------------------------------------- K8
def fixed(x: float, n: int) -> str:
    """As ``toFixed`` of the browser: an exact tie goes away from zero (Python's format goes to the even digit)."""
    s = str(Decimal(float(x)).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP))
    return f"{0:.{n}f}" if float(s) == 0 else s


def clock(t: float) -> str:
    h, m = math.floor(t / 3600), math.floor(t / 60) % 60
    s = t - 3600 * h - 60 * m
    fine = t < 600 and s % 1 > 0
    return f"{h}:{m:02d}:" + (f"{s:.2f}".zfill(5) if fine else f"{s:.0f}".zfill(2))


def expected(v: dict, s: dict) -> dict:
    """What the page must say for the values of the native engine."""
    trips = lambda k: ", ".join(cbridge.trip_names(int(v[k]))).replace("_", " ")
    wh = lambda k: f"{fixed(v[k] / 3600, 1)} Wh"
    unit = "N·m" if s["control"] == "torque" else "rad/s"
    names = {f["code"]: f["name"] for f in adapter._faults()}
    rows = {"Time": clock(round(v["t"] * 1e4) / 1e4), "Speed": f"{fixed(v['omega'], 1)} rad/s", "Reference": f"{fixed(v['reference'], 1)} {unit}", "Shaft torque (rigid, derived)": f"{fixed(v['torque_shaft'], 1)} N·m", "Load torque": f"{fixed(v['load'], 1)} N·m",
            "Phase currents a / b / c": " / ".join(fixed(v[f"i_{p}"], 0) for p in "abc") + " A", "Bus voltage": f"{fixed(v['v_dc'], 1)} V", "Winding (uncalibrated)": f"{fixed(v['t_winding'], 1)} °C", "Housing (uncalibrated)": f"{fixed(v['t_housing'], 1)} °C", "Resistor (assumed)": f"{fixed(v['t_resistor'], 1)} °C",
            "Energy from the source": wh("e_source"), "Returned by braking": wh("e_returned"), "Burnt in the resistor": wh("e_resistor"), "Active trip": trips("trips") or "none", "Fault injected": names[int(v["fault"])] if v["fault"] else "none", "Turns": fixed(v["turns"], 1)}
    phase = int(v["phase"])
    screens = {"speed": fixed(v["omega"], 0), "reference": fixed(v["reference"], 0), "bus": fixed(v["v_dc"], 0), "torque": fixed(v["torque_meter"], 1), "state": PHASE_TEXT[phase], "source_a": fixed(v["p_motor"] / v["v_dc"] if v["v_dc"] > 1 else 0.0, 0), "cause": (trips("first_trip") or trips("trips")) if phase == 5 else ""}
    return {"rows": rows, "screens": screens, "angle": 2 * math.pi * (v["turns"] % 1.0)}


def compare(shown: dict, v: dict, s: dict) -> dict:
    e = expected(v, s)
    wrong = {k: [shown[part].get(k), t] for part in ("rows", "screens") for k, t in e[part].items() if shown[part].get(k) != t}
    if shown["screens"]["k"] != shown["k"]:
        wrong["instant of the screens"] = [shown["screens"]["k"], shown["k"]]
    d = math.degrees(abs((shown["angle"] - e["angle"] + math.pi) % (2 * math.pi) - math.pi))
    return {"k": shown["k"], "wrong": wrong, "angle_error_deg": d}


def k8_run(page: Page, name: str, setup: dict, during) -> dict:
    page.start(**setup)
    during(page)
    seen = []
    page.rate(0.01)
    for _ in range(10):                                   # playing in slow motion
        page.page.wait_for_timeout(230)
        seen.append({**page.values(), "how": "slow motion"})
    page.do("play")
    record = page.record()
    line = page.page.locator(".tb-line")
    box = line.bounding_box()
    for x in np.random.default_rng([SEED, len(name)]).uniform(0.03, 0.97, 10):   # past instants, with the timeline
        before = page.values()["k"]
        line.click(position={"x": 52 + float(x) * (box["width"] - 62), "y": 50})
        page.page.wait_for_function("(k) => { const t = window.__tb, d = JSON.parse(t.root.dataset.values); return t.S.review && d.k !== k && d.k === t.S.v.k; }", arg=before)
        page.page.wait_for_timeout(250)
        seen.append({**page.values(), "how": "timeline"})
    s = runner.setup(**{k: v for k, v in record["setup"].items() if k in runner.SETUP})
    b = engine.Bench(runner.configure(s))
    for c in record["commands"]:
        b.schedule(*c)
    rows = []
    for shown in sorted(seen, key=lambda x: x["k"]):
        b.run_periods(int(shown["k"]) - b.k)
        rows.append({"how": shown["how"], **compare(shown, b.read(), s)})
    b.run_periods(record["periods"] - b.k)
    return {"run": name, "instants": rows, "seconds": record["periods"] * 1e-4, "same_final_state": b.hash() == record["state_hash"]}


def k8(play, url: str) -> dict:
    def by_hand(p):
        p.put("setpoint", 180); p.put("load", 90); p.page.wait_for_timeout(2500)

    def braking(p):
        p.rate(10); p.page.wait_for_timeout(4500)

    def fault(p):
        p.rate(1); p.page.wait_for_timeout(1500)
        p.page.locator('.tb [data-fault="kind"]').evaluate("e => { e.value = 1; e.dispatchEvent(new Event('change')); }")
        p.page.locator('.tb [data-do="inject"]').evaluate("e => e.click()"); p.page.wait_for_timeout(700)

    runs = []
    for name, setup, during in (("by hand, T1", {"topology": "T1"}, by_hand), ("S5 with the braking resistor, T2", {"topology": "T2", "mode": "s5"}, braking), ("open phase in S1, T3", {"topology": "T3", "mode": "s1"}, fault)):
        page = Page(play, url)
        runs.append(k8_run(page, name, setup, during))
        page.close()
    rows = [i for r in runs for i in r["instants"]]
    slow = max(i["angle_error_deg"] for i in rows)
    return {"runs": runs, "instants": len(rows), "with_wrong_text": sum(bool(i["wrong"]) for i in rows), "angle_error_max_deg": slow, "same_final_state": all(r["same_final_state"] for r in runs), "pass": bool(len(rows) == 60 and not any(i["wrong"] for i in rows) and slow <= 0.1)}


# ---------------------------------------------------------------------------------------------- K9, K10, K12
def load_of_machine() -> dict:
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip() if os.path.exists("/usr/bin/nvidia-smi") else "unknown"
    return {"load_average_1min": os.getloadavg()[0], "cores": os.cpu_count(), "gpu": gpu}


def k9(play, url: str, seconds: float = 30.0) -> dict:
    machine = load_of_machine()
    page = Page(play, url, 1920, 1080)
    page.start(topology="T3", mode="s1")
    page.page.wait_for_timeout(3000)
    page.root.scroll_into_view_if_needed()
    times = np.array(page.page.evaluate("(ms) => new Promise((ok) => { const t = [], f = (n) => { t.push(n); n - t[0] < ms ? requestAnimationFrame(f) : ok(t); }; requestAnimationFrame(f); })", 1000 * seconds))
    fps = 1000.0 / np.diff(times)
    size = page.root.evaluate("e => { const c = e.querySelector('.tb-gl'); return [c.width, c.height]; }")
    r = {"median_fps": float(np.median(fps)), "p5_fps": float(np.percentile(fps, 5)), "frames": len(fps), "seconds": seconds, "renderer": page.root.get_attribute("data-gpu"), "canvas_px": size, "low_quality": page.root.evaluate("e => e.__bench.world.isLow()"), "machine": machine}
    page.close()
    return {**r, "pass": bool(r["median_fps"] >= 50 and r["p5_fps"] >= 30 and "SwiftShader" not in (r["renderer"] or "") and not r["low_quality"])}


def k10(play, url: str, minutes: int = 10) -> dict:
    machine = load_of_machine()
    page = Page(play, url, 1920, 1080)
    page.start(topology="T3", mode="s5", minutes="1440")
    page.rate(60)
    cdp, heap, start = page.page.context.new_cdp_session(page.page), [], time.time()
    known = len(page.errors)
    for m in range(1, minutes + 1):
        page.page.wait_for_timeout(max(0.0, 1000 * (start + 60 * m - time.time())))
        cdp.send("HeapProfiler.collectGarbage")
        heap.append(cdp.send("Runtime.getHeapUsage")["usedSize"] / 1e6)
        print(f"minute {m}: {heap[-1]:.1f} MB", flush=True)
    v = page.values()
    r = {"heap_mb": heap, "growth_2_to_10": heap[-1] / heap[1] - 1, "simulated_h": v["k"] * 1e-4 / 3600, "console_errors": page.errors[known:], "phase": PHASE_TEXT[int(v["phase"])], "machine": machine}
    page.close()
    return {**r, "pass": bool(r["growth_2_to_10"] <= 0.10 and not r["console_errors"])}


def k12(play, url: str) -> dict:
    page = Page(play, url)
    page.start(topology="T3")
    page.put("setpoint", 150)
    for v in page.page.locator(".tb [data-view]").all():
        v.click()
    page.page.locator(".tb select[data-board]").select_option("c2000")
    page.page.get_by_role("button", name="Show the code running").click()
    page.page.wait_for_selector(".tb-card pre mark")
    page.do("zoom")
    page.page.wait_for_timeout(1500)
    hosts = sorted({urlparse(u).hostname for u in page.requests if urlparse(u).scheme in ("http", "https", "ws", "wss")})
    outside = [u for u in page.requests if urlparse(u).scheme in ("http", "https", "ws", "wss") and urlparse(u).hostname not in ("127.0.0.1", "localhost")]
    page.close()
    return {"requests": len(page.requests), "hosts": hosts, "outside": outside, "pass": not outside and len(page.requests) > 20}


# ---------------------------------------------------------------------------------------------- K11
def k11(n: int = 100) -> dict:
    """Load at 0.3 s and the emergency stop at a random instant of the next second; then what does and does not start it again."""
    art, cond = foc(), randomize.conditions("validation", list(range(n)))
    at, rows = np.random.default_rng(SEED).integers(3001, 13000, n), []
    for i in range(n):
        b = engine.Bench(config_of(art, cond, i, bus="one_quadrant", resistor=True, topology=("T1", "T2", "T3")[i % 3], load_type="opposing", start_running=True))
        w, load = float(cond.omega_ref_rad_s[i]), float(cond.load_nm[i])
        b.command("setpoint", w)
        b.schedule(3000, engine.COMMANDS["load"], load, engine.LOAD_TYPES["opposing"], 0.0)
        b.run_periods(int(at[i]))
        on = b.read()["gates"] == 1 and b.phase == "running"
        b.command("estop")
        b.run_periods(1)
        opened = b.read()["gates"] == 0 and b.phase == "estop"
        b.command("run"); b.run(0.05)
        without_rearm = b.phase == "estop" and b.read()["gates"] == 0
        b.command("rearm"); b.run(0.05)
        without_run = b.phase in ("ready", "precharge") and b.read()["gates"] == 0
        b.run(1.5)
        b.command("run"); b.run(0.01)
        started = b.phase == "running"
        b.run(2.0)
        rows.append({"i": i, "stop_k": int(at[i]), "speed": w, "load": load, "was_running": on, "open_next_period": opened, "stays_without_rearm": without_rearm, "stays_without_run": without_run, "starts": started, "trips_after": b.trips(), "phase": b.phase, "speed_after": b.read()["omega"]})
    ok = [r["was_running"] and r["open_next_period"] and r["stays_without_rearm"] and r["stays_without_run"] and r["starts"] and not r["trips_after"] for r in rows]
    return {"conditions": n, "good": sum(ok), "bad": [r for r, o in zip(rows, ok) if not o], "pass": all(ok)}


# ---------------------------------------------------------------------------------------------- the report
def table(d: dict) -> str:
    out = ["| ID | Measured | Limit | Result |", "|---|---|---|---|"]
    if "K8" in d:
        r = d["K8"]
        out.append(f"| K8 | {r['instants'] - r['with_wrong_text']} of {r['instants']} instants with every text equal to the native engine; rotor angle, at most {r['angle_error_max_deg']:.2g}° apart | all; ≤ 0.1° | {common.verdict(r['pass'])} |")
    if "K9" in d:
        r = d["K9"]
        out.append(f"| K9 | median {r['median_fps']:.1f} frames/s, 5th percentile {r['p5_fps']:.1f} | ≥ 50; ≥ 30 | {common.verdict(r['pass'])} |")
    if "K10" in d:
        r = d["K10"]
        out.append(f"| K10 | heap {100 * r['growth_2_to_10']:+.1f} % from minute 2 to minute 10; {len(r['console_errors'])} errors in the console | ≤ +10 %; 0 | {common.verdict(r['pass'])} |")
    if "K11" in d:
        r = d["K11"]
        out.append(f"| K11 | {r['good']} of {r['conditions']} conditions: open in the next period, still without rearm and without run, 0 trips after | all | {common.verdict(r['pass'])} |")
    if "K12" in d:
        r = d["K12"]
        out.append(f"| K12 | {len(r['outside'])} of {r['requests']} requests outside this computer | 0 | {common.verdict(r['pass'])} |")
    notes = ["", "K8 replays in the native engine the commands the page recorded, up to the instant shown, and writes the texts again in Python. In the first measurement one text of 60 differed (125 and 124 for a reference of exactly 124.5): the checker rounded a tie to the even digit and the browser away from zero. The checker was corrected, not the page or the limit, and everything was measured again. Ten instants of each run are of the slow motion (1:100) while it plays and ten of the timeline."]
    if "K9" in d:
        m = d["K9"]["machine"]
        notes.append(f"K9 ran on {d['K9']['renderer']}, canvas of {d['K9']['canvas_px'][0]}×{d['K9']['canvas_px'][1]}, high quality; load average {m['load_average_1min']:.1f} on {m['cores']} cores.")
    if "K10" in d:
        notes.append(f"K10 simulated {d['K10']['simulated_h']:.1f} h of S5 on three boards. Heap after collection, by minute: {', '.join(f'{h:.1f}' for h in d['K10']['heap_mb'])} MB.")
    return "\n".join(out + notes)


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--only", nargs="+", default=["k8", "k9", "k11", "k12"], choices=["k8", "k9", "k10", "k11", "k12"])
    only, new = a.parse_args().only, {}
    if "k11" in only:
        new["K11"] = k11()
    if set(only) - {"k11"}:
        from playwright.sync_api import sync_playwright

        with server() as url, sync_playwright() as play:
            for name in [n for n in only if n != "k11"]:
                new[name.upper()] = {"k8": k8, "k9": k9, "k10": k10, "k12": k12}[name](play, url)
                print(name, new[name.upper()]["pass"], flush=True)
    old = json.loads(EVIDENCE.read_text(encoding="utf-8")) if EVIDENCE.is_file() else {}
    same = old.get("engine_sha256") == engine.sources_sha256()
    d = {**({k: v for k, v in old.items() if k.startswith("K")} if same else {}), **new, "engine_sha256": engine.sources_sha256()}
    d = {k: d[k] for k in sorted(d, key=lambda k: (not k.startswith("K"), int(k[1:]) if k.startswith("K") else 0))}
    common.write("w4_bench", "W4: the test bench in the browser", d, table(d), "python -m experiments.motor_twin.w4_bench --only " + " ".join(only))


if __name__ == "__main__":
    main()
