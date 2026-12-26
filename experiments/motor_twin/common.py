"""Shared helpers of the motor twin evidence scripts: write docs/audit/motor_twin/<name>.{json,md}."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "audit" / "motor_twin"
HEAVY = Path("/mnt/datos/spade/motor_twin")


def commit() -> str:
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src/driveflow/twin", "configs/motor_twin"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return head + ("+uncommitted" if dirty else "")


def write(name: str, title: str, data: dict, body: str, command: str) -> None:
    data = {"task": name, "label": "SIMULATED", "command": command, "commit": commit(), "written": datetime.now(timezone.utc).isoformat(timespec="seconds"), **data}
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False, default=lambda v: v.item() if hasattr(v, "item") and getattr(v, "ndim", 0) == 0 else v.tolist()) + "\n", encoding="utf-8")
    (OUT / f"{name}.md").write_text(f"# {title}\n\n**SIMULATED.** Command: `{command}` · code at `{data['commit']}` · data: [`{name}.json`]({name}.json)\n\n{body.strip()}\n", encoding="utf-8")
    print(body.strip())
    print(f"\nwritten: docs/audit/motor_twin/{name}.md", file=sys.stderr)


def verdict(ok: bool) -> str:
    return "**pass**" if ok else "**FAIL**"
