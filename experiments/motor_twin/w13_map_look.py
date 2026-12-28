"""The look of the map of the motor (2026-12-28). Criterion K25 (criteria.md, 5.18). SIMULATED.

    python -m experiments.motor_twin.w13_map_look        (needs gcc and Chrome with a GPU)"""

from __future__ import annotations

import json

from driveflow.twin import randomize
from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.testbench import engine
from experiments.motor_twin import common

PATH = REPO_ROOT / "docs" / "audit" / "motor_twin" / "w13_map_look.json"
BACKGROUND = ("#0b1525", "#16253b")                                                      # the two ends of what is behind the motor (bench.css)
KINDS = ("healthy", "mechanical_ripple", "current_offset")
# n frames after the change: the number, the place on the scale and highest minus lowest of the wave drawn, for the stator and the shaft
READ = """(n) => new Promise((ok) => { const m = window.__tb.map, out = [], f = () => { const q = m.now(), d = m.drawn(); out.push([q.stator, q.rotor, m.place(q.stator), m.place(q.rotor), ...d]); out.length < n ? setTimeout(f, 60) : ok(out); }; f(); })"""


def luminance(colour: str) -> float:
    c = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return sum(k * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for k, x in zip((0.2126, 0.7152, 0.0722), c))


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def main() -> None:
    from playwright.sync_api import sync_playwright

    from experiments.motor_twin.w4_bench import Page, server

    severity = randomize.config()["fault_severity"]
    with server() as url, sync_playwright() as play:
        page = Page(play, url)
        p = page.page
        p.locator('.tb button[data-map="pulsation"]').click()
        page.start()
        page.put("setpoint", 200), page.put("load", 60)
        p.wait_for_function("() => window.__tb.S.v.omega > 199")
        rows = {}
        for kind in KINDS:
            p.evaluate("([c, s]) => window.__tb.act.command('fault', c, s, 0)", [engine.FAULTS.index(kind) if kind != "healthy" else 0, severity[kind]["severity"] if kind != "healthy" else 0])
            p.wait_for_timeout(2500)
            rows[kind] = p.evaluate(READ, 30)
        colours, errors = p.evaluate("() => window.__tb.map.colors()"), [e for e in page.errors if "404" not in e]
        page.browser.close()
    ratios = {m: [min(contrast(c, b) for b in BACKGROUND) for c in v] for m, v in colours.items()}
    middle = {k: [sorted(r[i] for r in v)[len(v) // 2] for i in range(4)] for k, v in rows.items()}
    wave = max(abs(r[4 + i] - r[i]) / r[i] for v in rows.values() for r in v for i in (0, 1))
    apart = {k: max(middle[k][2] - middle["healthy"][2], middle[k][3] - middle["healthy"][3]) for k in KINDS[1:]}
    top = max(max(r[2], r[3]) for v in rows.values() for r in v)
    ok = {"K25": min(min(v) for v in ratios.values()) >= 3 and min(apart.values()) >= 0.15 and top < 1 and wave <= 0.01 and not errors}
    text = "\n".join(["# W13: the look of the map of the motor, K25", "", f"**SIMULATED.** Command: `python -m experiments.motor_twin.w13_map_look` · code at `{common.commit()}` · data: [`{PATH.name}`]({PATH.name})", "",
                      f"- K25: {common.verdict(ok['K25'])}", "", "| Measured | Value | Limit |", "|---|---|---|",
                      *[f"| Contrast of the scale of {m} with the background: low end, middle, high end | {', '.join(f'{x:.1f}' for x in v)} | ≥ 3 |" for m, v in ratios.items()],
                      *[f"| Pulsation, {k.replace('_', ' ')}: stator, shaft (median of 30 readings) | {v[0]:.1f}, {v[1]:.1f} N·m; place on the scale {v[2]:.2f}, {v[3]:.2f}" + (f"; {apart[k]:.2f} over the healthy one | ≥ 0.15; < 1 |" if k in apart else " | < 1 |") for k, v in middle.items()],
                      f"| Largest difference between the wave drawn and the number beside it | {100 * wave:.2f} % | ≤ 1 % |", "",
                      "The colour is lit so that the shape of the motor can be seen: the number and the mark on the scale are what gives the value.", ""])
    PATH.with_suffix(".md").write_text(text, encoding="utf-8")
    PATH.write_text(json.dumps({"label": "SIMULATED", "engine_sha256": engine.sources_sha256(), "code": common.commit(), "K25": {"pass": ok["K25"]}, "contrast": ratios, "median": middle, "over_healthy": apart, "wave_error": wave, "errors": errors, "readings": rows}, indent=1), encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
