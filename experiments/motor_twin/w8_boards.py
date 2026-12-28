"""The change of board in the test bench (2026-12-27). Criteria K14 to K17 (criteria.md, 5.14). SIMULATED.

    python -m experiments.motor_twin.w8_boards        (about three minutes; needs gcc and Chrome with a GPU)"""

from __future__ import annotations

import json

import numpy as np
from playwright.sync_api import sync_playwright

from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.testbench import engine, runner
from experiments.motor_twin import common
from experiments.motor_twin.w4_bench import GPU, Page, load_of_machine, server

MODES = {"chosen by Chrome": ["--ignore-gpu-blocklist", "--enable-gpu"], "Vulkan": GPU}
BOARDS = ("c2000", "esp32s3", "rpi5")
FRAMES = "(ms) => new Promise((ok) => { const t = [], f = (n) => { t.push(n); n - t[0] < ms ? requestAnimationFrame(f) : ok(t); }; requestAnimationFrame(f); })"
MISSING = """(n) => new Promise((ok) => { const w = window.__tb.world, gl = window.__tb.root.querySelector('.tb-gl'), k = document.createElement('canvas'); k.width = 160; k.height = 90;
  const g = k.getContext('2d', { willReadFrequently: true }), F = [], draw = w.render;
  w.render = () => { draw(); g.drawImage(gl, 0, 0, 160, 90); F.push(g.getImageData(0, 0, 160, 90).data.slice()); if (F.length < n) return; w.render = draw;
    const usual = F[0].map((_, i) => { const a = []; for (let j = 0; j < n; j += Math.floor(n / 15)) a.push(F[j][i]); a.sort((x, y) => x - y); return a[a.length >> 1]; });
    ok(F.map((f) => { let s = 0; for (let i = 0; i < f.length; i += 4) if (Math.abs(f[i] - usual[i]) + Math.abs(f[i + 1] - usual[i + 1]) + Math.abs(f[i + 2] - usual[i + 2]) > 45) s++; return s / 14400; }).filter((x) => x > 0.004).length); }; })"""


def fps(times) -> dict:
    x = 1000.0 / np.diff(times)
    return {"median": float(np.median(x)), "p5": float(np.percentile(x, 5)), "frames": len(x)}


def measure(play, url: str, args) -> dict:
    machine, page = load_of_machine(), Page(play, url, 1920, 1080, args=args)
    choose = lambda b: page.page.locator(".tb select[data-board]").select_option(b)  # noqa: E731
    page.root.evaluate("e => { window.__tb = e.__bench; }")
    page.page.locator('[data-set="topology"]').evaluate("e => { e.value = 'T3'; e.dispatchEvent(new Event('change')); }")
    page.page.locator('.tb [data-view="boards"]').click()
    page.page.wait_for_timeout(1500)
    missing = page.page.evaluate(MISSING, 240)                                        # everything is off: nothing moves in the picture
    page.start(topology="T3", mode="s1")
    page.root.scroll_into_view_if_needed()
    known, out = len(page.errors), {}
    for b in BOARDS:
        choose(b)
        page.page.wait_for_timeout(1500)
        out[b] = fps(page.page.evaluate(FRAMES, 8000))
    cdp = page.page.context.new_cdp_session(page.page)

    def memory():
        page.page.wait_for_timeout(1500)
        cdp.send("HeapProfiler.collectGarbage")
        return {"heap_mb": cdp.send("Runtime.getHeapUsage")["usedSize"] / 1e6, **page.page.evaluate("() => window.__tb.world.board().memory")}

    before = memory()
    page.page.evaluate(f"() => {{ window.__times = ({FRAMES})(20 * 900); }}")
    for i in range(20):
        choose(BOARDS[i % 3])
        page.page.wait_for_timeout(850)
    out["during 20 changes"] = fps(page.page.evaluate("() => window.__times"))
    choose("rpi5")
    after = memory()
    size = page.root.evaluate("e => { const c = e.querySelector('.tb-gl'); return [c.width, c.height]; }")
    page.do("save")
    page.page.wait_for_function("() => window.__tb.S.saved")
    run = page.page.evaluate("() => { const { S } = window.__tb; return { setup: S.setup(), commands: S.saved.commands, periods: S.saved.periods, state_hash: S.saved.hash }; }")
    hashes = {}
    for b in BOARDS:
        page.page.evaluate("([r, id]) => window.__tb.open({ ...r, id, name: id, state_hash: 'x' })", [run, f"again-{b}"])
        choose(b)
        page.page.wait_for_selector('.tb[data-loaded="different"]')                   # 'x' is not a hash: the page compares, and here the new one is read
        page.page.evaluate("() => { window.__tb.S.saved = null; window.__tb.act.save(); }")
        page.page.wait_for_function("() => window.__tb.S.saved")
        hashes[b] = page.page.evaluate("() => window.__tb.S.saved.hash")
    s = runner.setup(**{k: v for k, v in run["setup"].items() if k in runner.SETUP})
    native = runner.reproduce({**run, "setup": s, "engine_sha256": engine.sources_sha256()})["status"] == "reproduced on this computer"
    r = {"renderer": page.root.get_attribute("data-gpu"), "canvas_px": size, "low_quality": page.root.evaluate("e => e.__bench.world.isLow()"), "machine": machine, "fps": out, "memory": {"before": before, "after": after}, "console_errors": page.errors[known:],
         "seconds": run["periods"] * 1e-4, "hash": run["state_hash"], "hashes": hashes, "native_same": native, "missing": missing}
    page.close()
    return r


def main():
    with server() as url, sync_playwright() as play:
        d = {name: measure(play, url, args) for name, args in MODES.items()}
    out, rows = {"modes": d}, []
    real = all("SwiftShader" not in (r["renderer"] or "") and not r["low_quality"] for r in d.values())
    out["K14"] = {"pass": bool(real and all(f["median"] >= 50 for r in d.values() for f in r["fps"].values()))}
    out["K15"] = {"pass": all(r["memory"]["after"][k] == r["memory"]["before"][k] for r in d.values() for k in ("geometries", "textures")) and all(r["memory"]["after"]["heap_mb"] <= 1.1 * r["memory"]["before"]["heap_mb"] and not r["console_errors"] for r in d.values())}
    out["K16"] = {"pass": all(r["native_same"] and set(r["hashes"].values()) == {r["hash"]} for r in d.values())}
    out["K17"] = {"pass": all(r["missing"] == 0 for r in d.values())}
    for name, r in d.items():
        m = r["memory"]
        rows += [f"| K14, {name} | " + "; ".join(f"{k} {f['median']:.1f} (5th percentile {f['p5']:.1f})" for k, f in r["fps"].items()) + " frames/s | median ≥ 50 |",
                 f"| K15, {name} | geometries {m['before']['geometries']} → {m['after']['geometries']}, textures {m['before']['textures']} → {m['after']['textures']}, heap {m['before']['heap_mb']:.1f} → {m['after']['heap_mb']:.1f} MB, {len(r['console_errors'])} errors | same; ≤ +10 %; 0 |",
                 f"| K16, {name} | {r['seconds']:.1f} s of simulation: {len(set(r['hashes'].values()) | {r['hash']})} different hash(es) with the three boards; native engine {'the same' if r['native_same'] else 'DIFFERENT'} | 1; the same |", f"| K17, {name} | {r['missing']} of 240 frames | 0 |"]
    r = next(iter(d.values()))
    text = "\n".join(["# W8: the change of board in the test bench, K14 to K17", "", f"**SIMULATED.** Command: `python -m experiments.motor_twin.w8_boards` · code at `{common.commit()}` · data: [`w8_boards.json`](w8_boards.json)", "", *[f"- {k}: {common.verdict(out[k]['pass'])}" for k in ("K14", "K15", "K16", "K17")], "",
                      "| ID and graphics mode | Measured | Limit |", "|---|---|---|", *rows, "", *[f"- {n}: {x['renderer']}, canvas {x['canvas_px'][0]}×{x['canvas_px'][1]}, high quality." for n, x in d.items()], "- The board is a choice of the view: nothing is sent to the engine when it changes inside the same set-up.", ""])
    path = REPO_ROOT / "docs" / "audit" / "motor_twin" / "w8_boards.md"
    path.write_text(text, encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps({"label": "SIMULATED", "engine_sha256": engine.sources_sha256(), "code": common.commit(), **out}, indent=1), encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
