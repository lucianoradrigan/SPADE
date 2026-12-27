"""``gate_report.{json,md}`` from the checks. The text says what was not executed before the verdict."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

GATES = {0: "Gate 0 — the twin", 1: "Gate 1 — the controller in simulation", 2: "Gate 2 — the code", 3: "Gate 3 — software and processor in the loop", 4: "Gate 4 — safety and bring-up"}
MARK = {"pass": "pass", "fail": "**FAIL**", "not_executed": "not executed", "estimated": "estimated, does not count"}
MEANING = {"GO — SIMULATION ONLY": "every simulation check passed. It says nothing about a real motor.", "INCOMPLETE": "at least one check was not executed.", "NO-GO": "at least one check failed."}


def markdown(report: dict, command: str = "") -> str:
    v, ch = report["verdicts"], report["checks"]
    out = [f"# Go/no-go report — {report['topology']}", "", "**SIMULATED.** There is no verdict here that allows a motor to be energized.", "",
           "| Verdict | Result | Meaning |", "|---|---|---|", f"| Simulation | **{v['simulation']}** | {MEANING[v['simulation']]} |", f"| Bring-up | **{v['bring_up']}** | {MEANING[v['bring_up']]} |", "",
           f"Artifact `{report['artifact']}` · profile `{report['profile']}` · {report['written_utc']}" + (f" · `{command}`" if command else ""), "", f"**DC bus:** {report['bus']['text']}.", ""]
    missing = [c for c in ch if c["status"] in ("not_executed", "estimated")]
    if missing:
        out += ["**Not executed or only estimated:** " + "; ".join(f"{c['id']} ({c['text']})" for c in missing) + ".", ""]
    for g, title in GATES.items():
        rows = [c for c in ch if c["gate"] == g]
        if rows:
            out += [f"## {title}", "", "| ID | Check | Value | Limit | Status | Evidence |", "|---|---|---|---|---|---|"]
            out += [f"| {c['id']} | {c['text']} | {c['value']} | {c['limit']} | {MARK[c['status']]} | {('`' + c['evidence'] + '`' + (' ' + c['sha256'][:12] if c['sha256'] else '')) if c['evidence'] else '—'} |" for c in rows] + [""]
    return "\n".join(out) + "\n"


def write(report: dict, out, command: str = "") -> tuple[Path, Path]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    report = {**report, "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "command": command}
    j, m = out / "gate_report.json", out / "gate_report.md"
    j.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    m.write_text(markdown(report, command), encoding="utf-8", newline="\n")
    return j, m
