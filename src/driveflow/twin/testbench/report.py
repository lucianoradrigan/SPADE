"""The report of one run of the test bench, and the example runs that come with SPADE. SIMULATED."""

from __future__ import annotations

import functools
import json

from driveflow.twin.testbench import engine, modes, runner

EXAMPLES = engine.RIG.with_name("examples.json")
WH = 1.0 / 3600.0
COMMAND_NAMES = {v: k for k, v in engine.COMMANDS.items()}


@functools.lru_cache(maxsize=1)
def examples() -> list[dict]:
    """Runs to open and operate. ``scripts/build_testbench_examples.py`` computes them with the native engine."""
    return json.loads(EXAMPLES.read_text(encoding="utf-8"))["runs"] if EXAMPLES.is_file() else []


def hms(t: float) -> str:
    return f"{int(t // 3600)}:{int(t // 60) % 60:02d}:{t % 60:05.2f}"


def event_text(e: dict) -> str:
    from driveflow.twin.cbridge import trip_names

    name, a = e["event"].replace("_", " "), e["a"]
    if e["event"] == "trip":
        return f"trip: {', '.join(trip_names(int(a))).replace('_', ' ')}"
    if e["event"] == "fault_injected":
        return f"fault injected: {engine.FAULTS[int(a)].replace('_', ' ')}"
    if e["event"] == "segment":
        return f"segment {int(a) + 1}, cycle {int(e['b']) + 1}"
    if e["event"] in ("setpoint", "load"):
        return f"{name} {a:g}"
    if e["event"] == "angle_found":
        return f"angle found; its true error is {a:.1f}° electrical"
    if e["event"] == "angle_not_found":
        return f"angle not found: {engine.ALIGN_REASONS[int(a)]}"
    if e["event"] == "refused":
        return f"refused: {COMMAND_NAMES.get(int(a), int(a))} while {engine.PHASES[int(e['b'])]}"
    return name


def trips_seen(events: list[dict]) -> str:
    """Every trip of the run. The state at the end is not enough: a rearm clears it."""
    seen = [f"{event_text(e).removeprefix('trip: ')} at {hms(e['t_s'])}" for e in events if e["event"] == "trip"]
    return "; ".join(seen[:5]) + (f"; and {len(seen) - 5} more" if len(seen) > 5 else "") if seen else "none"


ROUTINE = {"segment": "changes of segment", "detector_reference": "references of the detector", "resistor_on": "times the braking resistor came on"}


def _shown(events: list[dict], limit: int = 60) -> tuple[list[dict], str]:
    """A long run repeats the same events in every cycle: the first ones are listed, and after them only what is not routine."""
    if len(events) <= limit:
        return events, ""
    rest = events[limit // 2:]
    left = [e for e in rest if e["event"] in ROUTINE]
    kept = [e for e in rest if e["event"] not in ROUTINE][:limit]
    counts = ", ".join(f"{n} {t}" for k, t in ROUTINE.items() if (n := sum(e["event"] == k for e in left)))
    return events[:limit // 2] + kept, f"\n\nThe run recorded {len(events)} events and the JSON has them all. After the first {limit // 2}, the table leaves out {counts or 'nothing routine'}."


def _value(x, unit: str, n: int = 1) -> str:
    return "–" if x is None else f"{x:.{n}f} {unit}"


def _boards(s: dict) -> str:
    from driveflow.twin.testbench.runner import BOARDS

    if s["topology"] != "one":
        return s["topology"]
    return f"{BOARDS[s.get('board', 'c2000')]} alone: ramp, control, protections and detector. That it does all of it in 100 µs is assumed, not measured"


def markdown(r: dict, title: str = "Test bench run", checked: str = "not checked") -> str:
    """Mode, conditions, energies, temperatures, peaks, trips, events, assumptions and what is not modelled."""
    s, v = r["setup"], r["summary"]
    e, m, ageing = v["energy_j"], modes.get(s["mode"]), s["ageing"]
    conditions = [("Mode", m["title"]), ("Length", f"{hms(v['seconds'])} (h:mm:ss)"), ("Boards", _boards(s)), ("Control", s["control"]), ("Supply", "a capacitor, and a source that absorbs nothing" if s["bus"] == "one_quadrant" else "ideal: it absorbs the braking energy"),
                  ("Braking resistor", "connected" if s["resistor"] and s["bus"] == "one_quadrant" else "not used"), ("Source voltage", f"{100 * s['source']:.0f} % of nominal"), ("Slow ageing", "none" if ageing["kind"] == "none" else f"{ageing['kind'].replace('_', ' ')} to {ageing['final']:g} in {ageing['hours']:g} h ({modes.AGEING_NOTE})"),
                  ("Noise of the sensors", f"seed {s['seed']}" if s["noise"] else "off"), ("Start", "it aligns and searches the index: a study, not in the firmware" if s.get("alignment") else "the absolute angle is assumed known"), ("State at the end", v["phase"])]
    results = [("Highest and lowest speed", f"{_value(v['speed_max_rad_s'], 'rad/s')}, {_value(v['speed_min_rad_s'], 'rad/s')}"), ("Highest current", _value(v["current_peak_a"], "A")), ("Highest torque", _value(v["torque_peak_nm"], "N·m")), ("Highest bus voltage", _value(v["bus_max_v"], "V")),
               ("Highest winding temperature, uncalibrated", _value(v["winding_max_c"], "°C")), ("Highest housing temperature, uncalibrated", _value(v["housing_max_c"], "°C")), ("Highest resistor temperature, assumed", _value(v["resistor_max_c"], "°C")),
               ("Energy from the source", _value(e["source"] * WH, "Wh")), ("Energy returned by braking", _value(e["returned"] * WH, "Wh")), ("Energy burnt in the resistor", _value(e["resistor"] * WH, "Wh")), ("Copper losses", _value(e["copper"] * WH, "Wh")), ("Energy taken by the load", _value(e["load"] * WH, "Wh")),
               ("Trips during the run", trips_seen(r["events"])), ("Trips active at the end", ", ".join(v["trips"]).replace("_", " ") or "none"), ("Windows of the detector", f"{v['detector_windows']}, {v['detector_windows_over']} over 1 (AI SUGGESTION — REQUIRES VERIFICATION)")]
    table = lambda rows: "\n".join(["| | |", "|---|---|", *(f"| {a} | {b} |" for a, b in rows)])
    shown, more = _shown(r["events"])
    segments = "" if not s["segments"] else "\n\n## Segments\n\n| # | Seconds | Value | Load (N·m) | Kind | Ramp (s) |\n|---|---|---|---|---|---|\n" + "\n".join(f"| {i} {g['name']} | {g['s']:g} | {g['speed']:g} | {g['load']:g} | {g['kind']} | {g['ramp_s']:g} |" for i, g in enumerate(s["segments"], 1))
    note = f"\n\n{modes.INSPIRED}" if m["name"].startswith("s") else ""
    return f"""# {title}

**SIMULATED.** No motor, no bench and no board took part.

## Conditions

{table(conditions)}{note}{segments}

## Results

{table(results)}

## Events

| Time (h:mm:ss) | Event |
|---|---|
""" + "\n".join(f"| {hms(x['t_s'])} | {event_text(x)} |" for x in shown) + f"""{more}

## What is assumed

{chr(10).join(f"- {x}" for x in runner.ASSUMED)}

## What is not modelled

{chr(10).join(f"- {x}" for x in runner.NOT_MODELLED)}

## To repeat it

The setup, the seed and the {len(r['commands'])} commands with their period are in the JSON file; `driveflow.twin.testbench.runner.reproduce` runs them again and compares the final state.

- Repetition: {checked}
- Final state: `{r['state_hash']}` after {r['periods']} periods of 100 µs
- Engine: `{r['engine_sha256'][:16]}`; C sources of the controller: `{r['core_sha256'][:16]}`
"""
