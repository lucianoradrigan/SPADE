"""W3 (2026-12-27): the engine in the browser. Criteria K2 and the browser part of K7 (criteria.md, 5.11).

    python -m experiments.motor_twin.w3_browser        (needs gcc and a Chrome; no server, no GPU)"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os

import numpy as np

from driveflow.twin import randomize
from driveflow.twin.plant.twin_plant import PERIOD_S
from driveflow.twin.testbench import engine, runner
from driveflow.viz.components.testbench_scene import WASM, module
from experiments.motor_twin import common
from experiments.motor_twin.w1_engine import FAULT_CYCLE, config_of, foc

CHROME = os.environ.get("SPADE_CHROME", "/opt/google/chrome/chrome")
SECONDS = 10.0
PAGE = """async ({ js, wasm, layout, jobs }) => {
  const bytes = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  const m = await import(URL.createObjectURL(new Blob([js], { type: "text/javascript" })));
  const waiting = {}, e = m.startEngine((r) => { if (r.type === "error") throw new Error(r.message); (waiting[r.type] || (() => {}))(r); });
  const ask = (msg, answer) => new Promise((ok) => { waiting[answer] = ok; e.send(msg); });
  await ask({ type: "init", wasm: bytes(wasm).buffer, config: bytes(jobs[0].config), layout }, "ready");
  const out = [];
  for (const j of jobs) {
    if (j.bench) { await ask({ type: "load", config: bytes(j.config), commands: j.commands, periods: j.periods }, "loaded"); const r = await ask({ type: "bench", n: j.bench }, "bench"); out.push({ ms: r.ms, worker: e.worker }); continue; }
    await ask({ type: "load", config: bytes(j.config), commands: j.commands, periods: j.periods }, "loaded");
    const s = await ask({ type: "state" }, "state"); let t = ""; for (const b of s.bytes) t += String.fromCharCode(b);
    out.push({ hash: s.hash, state: btoa(t) });
  }
  e.stop();
  return out;
}"""


def in_browser(jobs: list[dict]) -> tuple[list[dict], str]:
    """Runs the jobs in Chrome's Web Worker with the committed ``testbench.wasm``."""
    from playwright.sync_api import sync_playwright

    b64 = lambda b: base64.b64encode(b).decode()
    data = {"js": module("engine.js"), "wasm": b64(WASM.read_bytes()), "layout": engine.layout(), "jobs": [{**j, "config": b64(j["config"])} for j in jobs]}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None)
        page = b.new_page()
        page.set_default_timeout(600_000)
        r, version = page.evaluate(PAGE, data), b.version
        b.close()
    return r, version


def k2_job(art: dict, cond, i: int, alignment: bool = False) -> dict:
    """10 s with noise; bus with its resistor in the odd ones; the cycle of faults at 5 s. With ``alignment`` (X1) the bench
    starts without power, looks for the angle and then runs; the fault comes at 8 s."""
    kind, odd = FAULT_CYCLE[(i // 2) % len(FAULT_CYCLE)], bool(i % 2)
    c = config_of(art, cond, i, bus="one_quadrant" if odd else "stiff", resistor=odd, load_type="opposing", start_running=not alignment, topology=("T1", "T2", "T3")[i % 3])
    at = lambda s: int(round(s / PERIOD_S))
    commands = [[0, engine.COMMANDS["setpoint"], float(cond.omega_ref_rad_s[i]), 0.0, 0.0], [at(cond.t_load_s[i]), engine.COMMANDS["load"], float(cond.load_nm[i]), 1.0, 0.0]]
    if alignment:
        c.alignment, commands[1][0] = 1, at(7)
        commands += [[0, engine.COMMANDS["power"], 1.0, 0.0, 0.0], [at(1.5), engine.COMMANDS["run"], 0.0, 0.0, 0.0]]
    if kind:
        commands.append([at(8 if alignment else 5), engine.COMMANDS["fault"], float(engine.FAULTS.index(kind)), randomize.config()["fault_severity"][kind]["severity"], float(i % 3)])
    return {"config": engine.config_bytes(c), "commands": sorted(commands), "periods": at(SECONDS), "fault": kind or "none", "_c": c}


def k2(n: int = 20) -> tuple[dict, str]:
    art, cond = foc(), randomize.conditions("validation", range(n))
    jobs, rows = [k2_job(art, cond, i) for i in range(n)] + [k2_job(art, cond, i, True) for i in range(n // 2)], []
    configs = [j.pop("_c") for j in jobs]
    got, version = in_browser(jobs)
    for i, (j, c, g) in enumerate(zip(jobs, configs, got)):
        b = engine.Bench(c)
        for m in j["commands"]:
            b.schedule(*m)
        b.run_periods(j["periods"])
        mine, theirs = np.frombuffer(b.state(), np.uint8), np.frombuffer(base64.b64decode(g["state"]), np.uint8)
        rows.append({"index": i % n, "alignment": bool(c.alignment), "angle_known": bool(b.read()["angle_known"]), "fault": j["fault"], "phase": b.phase, "bytes": len(mine), "different_bytes": int((mine != theirs).sum()) if len(mine) == len(theirs) else -1, "hash": b.hash(), "same_hash": b.hash() == g["hash"]})
    return {"rows": rows, "same": sum(r["different_bytes"] == 0 and r["same_hash"] for r in rows), "pass": all(r["different_bytes"] == 0 and r["same_hash"] for r in rows)}, version


def k7(seconds: float = 3600.0) -> dict:
    """One hour of the bench at 200 rad/s and 60 N m, two boards, noise and the record, in the Worker."""
    s, at = runner.setup(topology="T2"), lambda t: int(round(t / PERIOD_S))
    c = engine.COMMANDS
    commands = [[0, c["power"], 1, 0, 0], [at(2), c["setpoint"], 200, 0, 0], [at(2), c["load"], 60, 1, 0], [at(2), c["run"], 0, 0, 0]]
    load = os.getloadavg()[0]
    (r,), version = in_browser([{"config": engine.config_bytes(runner.configure(s)), "commands": commands, "periods": at(4), "bench": at(seconds)}])
    wall = r["ms"] / 1000
    return {"simulated_s": seconds, "wall_s": wall, "times_real": seconds / wall, "worker": r["worker"], "machine_load": load, "cores": os.cpu_count(), "browser": version, "pass": seconds / wall >= 50 and wall * 3600 / seconds <= 60}


def table(r: dict) -> str:
    a, b = r["K2"], r["K7"]
    return f"""| ID | Measured | Limit | Result |
|---|---|---|---|
| K2 | {a['same']} of {len(a['rows'])} conditions with the same {a['rows'][0]['bytes']} bytes of state after {SECONDS:g} s | {len(a['rows'])} of {len(a['rows'])} | {common.verdict(a['pass'])} |
| K7, browser | {b['times_real']:.0f} times real time; 1 h of motor in {b['wall_s'] * 3600 / b['simulated_s']:.1f} s, with a machine load of {b['machine_load']:.0f} on {b['cores']} cores | 50 times; 60 s | {common.verdict(b['pass'])} |

Chrome {b['browser']}, in a Web Worker, with the committed `testbench.wasm` ({WASM.stat().st_size} bytes, SHA-256 {r['wasm_sha256'][:12]}…). K2 has noise, the three topologies and the cycle of faults at 5 s; {sum(x['alignment'] for x in a['rows'])} of its conditions are repeated with the start with alignment of X1 ({sum(x['angle_known'] for x in a['rows'])} find the angle); {sum(x['phase'] == 'tripped' for x in a['rows'])} of its runs end tripped, as they should. The state is compared byte by byte without the one pointer of the controller."""


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    k, version = k2()
    r = {"K2": k, "K7": k7(), "wasm_sha256": hashlib.sha256(WASM.read_bytes()).hexdigest(), "engine_sha256": engine.sources_sha256(), "browser": version, "wasm_info": json.loads(WASM.with_suffix(".json").read_text(encoding="utf-8"))}
    common.write("w3_browser", "W3: the engine in the browser", r, table(r), "python -m experiments.motor_twin.w3_browser")


if __name__ == "__main__":
    main()
