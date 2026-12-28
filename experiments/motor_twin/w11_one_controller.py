"""One controller at a time and the map of the motor (2026-12-28). Criteria K19 to K22 (criteria.md, 5.16). SIMULATED.

    python -m experiments.motor_twin.w11_one_controller [detector|browser|report]        (needs gcc and Chrome with a GPU)

`detector` measures K20 and `browser` K19, K21 and K22; they can run at the same time. `report` writes the .md and the .json."""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import concurrent.futures as cf
import json

import numpy as np

from driveflow.twin import randomize
from driveflow.twin.plant.faults import KINDS
from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.testbench import engine, runner
from driveflow.twin.train.detector import wilson
from experiments.motor_twin import common, w9_detector_current as w9
from experiments.motor_twin.w1_engine import config_of, foc

PATH = REPO_ROOT / "docs" / "audit" / "motor_twin" / "w11_one_controller.json"
SEEDS, BANDS, SETS = range(19000, 19210), (3, 4, 5), ("one", "T2")          # over 10 A: 10–15, 15–20 and 20–30 A
MAPS = ("temperature", "torque", "pulsation")


# ---------------------------------------------------------------------------------------------- K20
def bench(row: dict, art: dict, topology: str) -> engine.Bench:
    b = engine.Bench(config_of(art, randomize.to_conditions([row]), topology=topology, start_running=True, options={"det_iq_min": 0.0}))
    b.command("setpoint", row["omega"])
    b.command("load", row["load"])
    return b


def episode(seed: int) -> dict:
    art, cfg = foc(), randomize.config()
    row, out = w9.machine(seed, BANDS[seed % 3], cfg, art["profile"].si()), {}
    for t in SETS:
        b = bench(row, art, t)
        healthy, at, faults = w9.windows(b, w9.HEALTHY), b.k, {}
        for kind in sorted(KINDS):
            f = bench(row, art, t)
            f.run_periods(at)
            f.fault(kind, cfg["fault_severity"][kind]["severity"], seed % 3)
            w = w9.windows(f, w9.AFTER)
            faults[kind] = {"detected": any(s > 1 for _, s in w), "windows": len(w)}
        out[t] = {"windows": len(healthy), "over": sum(s > 1 for _, s in healthy), "faults": faults}
    return out


def detector() -> dict:
    with cf.ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(episode, SEEDS, chunksize=2))
    out = {}
    for t in SETS:
        r = [x[t] for x in rows]
        full = {k: [x["faults"][k] for x in r if x["faults"][k]["detected"] or x["faults"][k]["windows"] == w9.AFTER] for k in sorted(KINDS)}
        n, over = sum(x["windows"] for x in r), sum(x["over"] for x in r)
        out[t] = {"machines": len(r), "windows": n, "over": over, "false_alarm": wilson(over, n), "detection": {k: {**wilson(sum(f["detected"] for f in v), len(v)), "of": len(v)} for k, v in full.items() if v}}
    return out


# ---------------------------------------------------------------------------------------------- K19, K21 and K22
SEEN = "() => { window.__seen = []; const f = () => { window.__seen.push(Object.values(window.__tb.world.board().places).filter((p) => p.visible).length); window.__raf = requestAnimationFrame(f); }; f(); }"
AROUND = """async ([faults, each]) => { const t = window.__tb, wait = (ms) => new Promise((r) => setTimeout(r, ms)), out = {};
  for (const [name, code, severity] of faults) { t.act.command('fault', code, severity, 0); await wait(300); out[name] = [];
    for (let i = 0; i < each; i++) { await wait(35); const v = t.S.v; out[name].push([v.k, t.torqueAround(v, t.map_motor).total, v.torque, v.phase]); }
    t.act.command('fault', 0); await wait(150); if (t.S.v.phase === 5) { t.act.command('rearm'); await wait(200); t.act.command('run'); await wait(2500); } }
  return out; }"""


def measure(play, url: str, args) -> dict:
    from experiments.motor_twin.w4_bench import Page, load_of_machine
    from experiments.motor_twin.w8_boards import FRAMES, fps

    machine, page = load_of_machine(), Page(play, url, 1920, 1080, args=args)
    p, choose = page.page, lambda b: page.page.locator(".tb select[data-board]").select_option(b)
    view = lambda m: p.locator(f'.tb button[data-map="{m}"]').click()  # noqa: E731
    page.start(mode="s1")
    page.root.scroll_into_view_if_needed()
    p.wait_for_timeout(3000)
    known, out = len(page.errors), {}
    p.evaluate("m => { window.__tb.map_motor = m; }", {k: foc()["profile"].si()[k] for k in ("l_d", "l_q", "pole_pairs")})
    for m in MAPS:
        view(m)
        p.wait_for_timeout(300)
        out[m] = fps(p.evaluate(FRAMES, 8000))
    cdp = p.context.new_cdp_session(p)

    def memory():
        p.wait_for_timeout(1200)
        cdp.send("HeapProfiler.collectGarbage")
        return {"heap_mb": cdp.send("Runtime.getHeapUsage")["usedSize"] / 1e6, "scene": p.evaluate("() => window.__tb.world.board().memory"), "map": p.evaluate("() => window.__tb.map.memory()")}

    for b in ("esp32s3", "rpi5", "c2000"):                                             # each board has been seen once
        choose(b)
        p.wait_for_timeout(900)
    before = memory()
    p.evaluate(SEEN)
    p.evaluate(f"() => {{ window.__times = ({FRAMES})(20 * 900); }}")
    names = tuple(runner.BOARDS)
    for i in range(20):
        choose(names[(i + 1) % 3])
        view(MAPS[i % 3])
        p.wait_for_timeout(800)
    out["during 20 changes"] = fps(p.evaluate("() => window.__times"))
    seen = p.evaluate("() => { cancelAnimationFrame(window.__raf); return window.__seen; }")
    choose("c2000")
    view(MAPS[0])
    p.wait_for_timeout(900)
    after = memory()
    page.do("save")
    p.wait_for_function("() => window.__tb.S.saved")
    run = p.evaluate("() => { const { S } = window.__tb; return { setup: S.setup(), commands: S.saved.commands, periods: S.saved.periods, state_hash: S.saved.hash }; }")
    faults = [["healthy", 0, 0], *[[k, engine.FAULTS.index(k), randomize.config()["fault_severity"][k]["severity"]] for k in sorted(KINDS) if k != "open_phase"], ["open_phase", 1, 1]]
    around = p.evaluate(AROUND, [faults, 30])
    hashes = {}
    for b in names:                                                                     # the same run, with each board as the controller from the beginning
        p.evaluate("([r, id]) => window.__tb.open({ ...r, setup: { ...r.setup, board: id }, id, name: id, state_hash: 'x' })", [run, b])
        p.wait_for_selector('.tb[data-loaded="different"]')                             # 'x' is not a hash: the new one is read here
        p.evaluate("() => { window.__tb.S.saved = null; window.__tb.act.save(); }")
        p.wait_for_function("() => window.__tb.S.saved")
        hashes[b] = [p.evaluate("() => window.__tb.S.board"), p.evaluate("() => window.__tb.S.saved.hash")]
    s = runner.setup(**{k: v for k, v in run["setup"].items() if k in runner.SETUP})
    native = runner.reproduce({**run, "setup": s, "engine_sha256": engine.sources_sha256()})["status"] == "reproduced on this computer"
    size = page.root.evaluate("e => ['.tb-gl', '.tb-map-gl'].map((q) => { const c = e.querySelector(q); return [c.width, c.height]; })")
    r = {"renderer": page.root.get_attribute("data-gpu"), "canvas_px": size, "low_quality": page.root.evaluate("e => e.__bench.world.isLow()"), "machine": machine, "fps": out, "memory": {"before": before, "after": after}, "console_errors": page.errors[known:],
         "seconds": run["periods"] * 1e-4, "hash": run["state_hash"], "hashes": hashes, "native_same": native, "visible": {"frames": len(seen), "least": min(seen), "most": max(seen)},
         "around": {k: {"instants": len({x[0] for x in v}), "largest_difference_nm": max(abs(x[1] - x[2]) for x in v), "largest_torque_nm": max(abs(x[2]) for x in v)} for k, v in around.items()}}
    page.browser.close()
    return r


def browser() -> dict:
    from playwright.sync_api import sync_playwright

    from experiments.motor_twin.w4_bench import server
    from experiments.motor_twin.w8_boards import MODES

    with server() as url, sync_playwright() as play:
        return {name: measure(play, url, args) for name, args in MODES.items()}


# ---------------------------------------------------------------------------------------------- the report
def report() -> None:
    d, k20 = (json.loads(part(n).read_text(encoding="utf-8")) for n in ("browser", "detector"))
    one, two, instants = k20["one"], k20["T2"], [sum(a["instants"] for a in r["around"].values()) for r in d.values()]
    same = lambda r, w: all(r["memory"]["after"][w][k] == r["memory"]["before"][w][k] for k in ("geometries", "textures"))  # noqa: E731
    gaps = {k: abs(one["detection"][k]["rate"] - two["detection"][k]["rate"]) for k in one["detection"]}
    ok = {
        "K19": all(r["native_same"] and all(v == [b, r["hash"]] for b, v in r["hashes"].items()) and r["visible"]["least"] == r["visible"]["most"] == 1 for r in d.values()),
        "K20": bool(one["false_alarm"]["rate"] <= 0.02 and abs(one["false_alarm"]["rate"] - two["false_alarm"]["rate"]) <= 0.005 and max(gaps.values()) <= 0.03),
        "K21": bool(min(instants) >= 200 and all(a["largest_difference_nm"] <= 0.1 for r in d.values() for a in r["around"].values())),
        "K22": bool(all("SwiftShader" not in (r["renderer"] or "") and not r["low_quality"] and all(f["median"] >= 50 for f in r["fps"].values()) and same(r, "scene") and same(r, "map") and r["memory"]["after"]["heap_mb"] <= 1.1 * r["memory"]["before"]["heap_mb"] and not r["console_errors"] for r in d.values())),
    }
    pc = lambda w: f"{100 * w['rate']:.1f} % [{100 * w['low']:.1f}–{100 * w['high']:.1f}]"  # noqa: E731
    rows = []
    for name, r in d.items():
        m = r["memory"]
        rows += [f"| K19, {name} | {r['seconds']:.1f} s of simulation: {len({v[1] for v in r['hashes'].values()} | {r['hash']})} different hash(es) with the three boards; native engine {'the same' if r['native_same'] else 'DIFFERENT'}; boards visible in {r['visible']['frames']} frames: from {r['visible']['least']} to {r['visible']['most']} | 1; the same; 1 |",
                 f"| K21, {name} | {sum(a['instants'] for a in r['around'].values())} instants, largest difference {max(a['largest_difference_nm'] for a in r['around'].values()):.2g} N·m | ≥ 200; ≤ 0.1 N·m |",
                 f"| K22, {name} | " + "; ".join(f"{k} {f['median']:.1f} (5th percentile {f['p5']:.1f})" for k, f in r["fps"].items()) + f" frames/s; geometries {m['before']['scene']['geometries']} → {m['after']['scene']['geometries']}, in the map {m['before']['map']['geometries']} → {m['after']['map']['geometries']}; heap {m['before']['heap_mb']:.1f} → {m['after']['heap_mb']:.1f} MB; {len(r['console_errors'])} errors | median ≥ 50; same; ≤ +10 %; 0 |"]
    text = "\n".join(["# W11: one controller at a time and the map of the motor, K19 to K22", "", f"**SIMULATED.** Command: `python -m experiments.motor_twin.w11_one_controller` (`detector`, `browser`, `report`) · code at `{common.commit()}` · data: [`{PATH.name}`]({PATH.name})", "",
                      *[f"- {k}: {common.verdict(v)}" for k, v in ok.items()], "", "| ID and graphics mode | Measured | Limit |", "|---|---|---|", *rows, "",
                      f"## K20: the detector on the chip of the control, against T2 ({one['machines']} machines of `tuning`, 10 to 30 A)", "", "| | One board | T2 | Limit |", "|---|---|---|---|",
                      f"| Healthy windows over 1 | {pc(one['false_alarm'])} of {one['windows']} | {pc(two['false_alarm'])} of {two['windows']} | ≤ 2 %; ≤ 0.5 points apart |",
                      *[f"| Detected: {k.replace('_', ' ')} | {pc(one['detection'][k])} of {one['detection'][k]['of']} | {pc(two['detection'][k])} of {two['detection'][k]['of']} | ≤ 3 points apart |" for k in one["detection"]], "",
                      "- That a board has time for all of it in 100 µs is **assumed**: nothing here measures it.", "- `tuning` is a partition for design. This compares two arrangements of the same detector; it is not a new measurement of the limit of 10 A (K18).",
                      "- The third map is the pulsation of the torque. It is not a vibration level: the twin does not model vibration.", ""])
    PATH.with_suffix(".md").write_text(text, encoding="utf-8")
    PATH.write_text(json.dumps({"label": "SIMULATED", "engine_sha256": engine.sources_sha256(), "code": common.commit(), **{k: {"pass": v} for k, v in ok.items()}, "modes": d, "detector": k20}, indent=1), encoding="utf-8")
    print(text)


def part(name: str):
    folder = REPO_ROOT / "workspace"
    folder.mkdir(exist_ok=True)
    return folder / f"w11_{name}.json"


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("what", nargs="*", default=["detector", "browser", "report"])
    for w in a.parse_args().what:
        if w == "report":
            report()
        else:
            part(w).write_text(json.dumps({"detector": detector, "browser": browser}[w]()), encoding="utf-8")


if __name__ == "__main__":
    main()
