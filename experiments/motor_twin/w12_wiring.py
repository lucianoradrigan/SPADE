"""The wiring of the boards of the test bench (2026-12-28). Criteria K23 and K24 (criteria.md, 5.17). SIMULATED.

    python -m experiments.motor_twin.w12_wiring        (needs gcc and Chrome with a GPU)"""

from __future__ import annotations

import json

from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.testbench import engine, runner
from experiments.motor_twin import common

PATH = REPO_ROOT / "docs" / "audit" / "motor_twin" / "w12_wiring.json"
# for one board: the distance, in mm, of each wire to the plug it enters, and of each plug to the surface of the model of the board
DISTANCES = """(id) => { const w = window.__tb.world, e = w.wiring.ends(id);
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], on = (a, u, s, v, t) => [0, 1, 2].map((i) => a[i] + s * u[i] + t * v[i]);
  const near = (p, a, b, c) => { const u = sub(b, a), v = sub(c, a), q = sub(p, a), uu = dot(u, u), uv = dot(u, v), vv = dot(v, v), qu = dot(q, u), qv = dot(q, v), d = uu * vv - uv * uv, clip = (x) => Math.max(0, Math.min(1, x)), all = [];
    if (d > 0) { const s = (vv * qu - uv * qv) / d, t = (uu * qv - uv * qu) / d; if (s >= 0 && t >= 0 && s + t <= 1) return Math.hypot(...sub(p, on(a, u, s, v, t))); }
    for (const [o, k] of [[a, u], [a, v], [b, sub(c, b)]]) { const l = dot(k, k); all.push(Math.hypot(...sub(p, on(o, k, l ? clip(dot(sub(p, o), k) / l) : 0, k, 0)))); } return Math.min(...all); };
  const corners = (root) => { const out = []; root.updateWorldMatrix(true, true); root.traverse((o) => { if (!o.isMesh) return; const p = o.geometry.attributes.position, x = o.geometry.index, V = o.position.clone(); for (let i = 0; i < (x ? x.count : p.count); i++) out.push(V.fromBufferAttribute(p, x ? x.getX(i) : i).applyMatrix4(o.matrixWorld).toArray()); }); return out; };
  const least = (p, t) => { let m = 1e9; for (let i = 0; i < t.length; i += 3) m = Math.min(m, near(p, t[i], t[i + 1], t[i + 2])); return 1000 * m; };
  const plugs = corners(e.plugs), wires = e.wires.map(([x, y, z]) => least(e.bench.localToWorld(e.bench.position.clone().set(x, y, z)).toArray(), plugs)); if (id === 'drive') return { wires, plugs: {} };
  const model = corners(e.into.children[0]), at = e.into.position.clone(), out = {};
  for (const f of e.fittings) out[f.name] = f.contacts.map(([r, u, o]) => least(e.into.localToWorld(at.clone().set(r, o, -u)).toArray(), model));
  return { wires, plugs: out }; }"""
SEEN = """() => { window.__cables = []; const f = () => { const w = window.__tb.world, b = Object.entries(w.board().places).filter(([, p]) => p.visible).map(([k]) => k), c = w.wiring.seen().filter((k) => k !== 'drive');
  window.__cables.push(b.length === 1 && c.length === 1 && b[0] === c[0]); window.__raf = requestAnimationFrame(f); }; f(); }"""


def measure(play, url: str, args) -> dict:
    from experiments.motor_twin.w4_bench import Page
    from experiments.motor_twin.w8_boards import FRAMES, fps

    page, names, out = Page(play, url, 1920, 1080, args=args), tuple(runner.BOARDS), {}
    p, choose = page.page, lambda b: page.page.locator(".tb select[data-board]").select_option(b)
    page.start(mode="s1")
    page.root.scroll_into_view_if_needed()
    p.wait_for_timeout(2000)
    known, distances = len(page.errors), {"drive": p.evaluate(DISTANCES, "drive")}
    for b in names:
        choose(b)
        p.wait_for_timeout(900)
        distances[b] = p.evaluate(DISTANCES, b)
        out[b] = fps(p.evaluate(FRAMES, 8000))
    cdp = p.context.new_cdp_session(p)

    def memory():
        p.wait_for_timeout(1200)
        cdp.send("HeapProfiler.collectGarbage")
        return {"heap_mb": cdp.send("Runtime.getHeapUsage")["usedSize"] / 1e6, **p.evaluate("() => window.__tb.world.board().memory")}

    choose("c2000")
    before = memory()
    p.evaluate(SEEN)
    p.evaluate(f"() => {{ window.__times = ({FRAMES})(20 * 900); }}")
    for i in range(20):
        choose(names[(i + 1) % 3])
        p.wait_for_timeout(850)
    out["during 20 changes"] = fps(p.evaluate("() => window.__times"))
    seen = p.evaluate("() => { cancelAnimationFrame(window.__raf); return window.__cables; }")
    choose("c2000")
    after = memory()
    page.do("save")
    p.wait_for_function("() => window.__tb.S.saved")
    run, hashes = p.evaluate("() => { const { S } = window.__tb; return { setup: S.setup(), commands: S.saved.commands, periods: S.saved.periods, state_hash: S.saved.hash }; }"), {}
    for b in names:
        p.evaluate("([r, id]) => window.__tb.open({ ...r, setup: { ...r.setup, board: id }, id, name: id, state_hash: 'x' })", [run, b])
        p.wait_for_selector('.tb[data-loaded="different"]')                             # 'x' is not a hash: the new one is read here
        p.evaluate("() => { window.__tb.S.saved = null; window.__tb.act.save(); }")
        p.wait_for_function("() => window.__tb.S.saved")
        hashes[b] = p.evaluate("() => window.__tb.S.saved.hash")
    r = {"renderer": page.root.get_attribute("data-gpu"), "low_quality": page.root.evaluate("e => e.__bench.world.isLow()"), "fps": out, "memory": {"before": before, "after": after}, "console_errors": page.errors[known:],
         "distances_mm": distances, "frames_seen": len(seen), "frames_with_other_cables": seen.count(False), "hash": run["state_hash"], "hashes": hashes}
    page.browser.close()
    return r


def main() -> None:
    from playwright.sync_api import sync_playwright

    from experiments.motor_twin.w4_bench import server
    from experiments.motor_twin.w8_boards import MODES

    with server() as url, sync_playwright() as play:
        d = {name: measure(play, url, args) for name, args in MODES.items()}
    wires = {n: max(max(x["wires"]) for x in r["distances_mm"].values()) for n, r in d.items()}
    plugs = {n: max(v for x in r["distances_mm"].values() for c in x["plugs"].values() for v in c) for n, r in d.items()}
    ok = {"K23": all(wires[n] <= 1 and plugs[n] <= 1 and r["frames_with_other_cables"] == 0 and r["frames_seen"] > 100 for n, r in d.items()),
          "K24": all("SwiftShader" not in (r["renderer"] or "") and not r["low_quality"] and all(f["median"] >= 50 for f in r["fps"].values()) and all(r["memory"]["after"][k] == r["memory"]["before"][k] for k in ("geometries", "textures"))
                     and r["memory"]["after"]["heap_mb"] <= 1.1 * r["memory"]["before"]["heap_mb"] and not r["console_errors"] and set(r["hashes"].values()) == {r["hash"]} for r in d.values())}
    rows = []
    for n, r in d.items():
        a, b, count = r["memory"]["before"], r["memory"]["after"], sum(len(x["wires"]) for x in r["distances_mm"].values())
        rows += [f"| K23, {n} | {count} wires, at most {wires[n]:.2f} mm from their connector; {sum(len(c) for x in r['distances_mm'].values() for c in x['plugs'].values())} places of a connector, at most {plugs[n]:.2f} mm from the board; {r['frames_with_other_cables']} of {r['frames_seen']} frames with the cables of another board | ≤ 1 mm; 0 |",
                 f"| K24, {n} | " + "; ".join(f"{k} {f['median']:.1f} (5th percentile {f['p5']:.1f})" for k, f in r["fps"].items()) + f" frames/s; geometries {a['geometries']} → {b['geometries']}, textures {a['textures']} → {b['textures']}; heap {a['heap_mb']:.1f} → {b['heap_mb']:.1f} MB; {len(r['console_errors'])} errors; {len(set(r['hashes'].values()) | {r['hash']})} different hash(es) | median ≥ 50; same; ≤ +10 %; 0; 1 |"]
    text = "\n".join(["# W12: the wiring of the boards, K23 and K24", "", f"**SIMULATED.** Command: `python -m experiments.motor_twin.w12_wiring` · code at `{common.commit()}` · data: [`{PATH.name}`]({PATH.name})", "",
                      *[f"- {k}: {common.verdict(v)}" for k, v in ok.items()], "", "| ID and graphics mode | Measured | Limit |", "|---|---|---|", *rows, "",
                      "The wiring is a drawing. No wire has a pin or a signal, and it is not a guide to connect a real board.", ""])
    PATH.with_suffix(".md").write_text(text, encoding="utf-8")
    PATH.write_text(json.dumps({"label": "SIMULATED", "engine_sha256": engine.sources_sha256(), "code": common.commit(), **{k: {"pass": v} for k, v in ok.items()}, "modes": d}, indent=1), encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
