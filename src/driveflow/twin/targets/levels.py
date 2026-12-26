"""Support level of a board: computed from evidence files, never declared.

    Described -> Host-tested -> Cross-compiled -> Emulated -> Board-measured

A level counts only when every level below it (among those the card lists) has a passing evidence file
made with the present C sources. Evidence lives in ``docs/audit/motor_twin/evidence/<target>_<level>.json``."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import yaml

from driveflow.twin.export.artifact import _commit, core_sha256
from driveflow.twin.profile import REPO_ROOT

CARDS = REPO_ROOT / "configs" / "motor_twin" / "targets"
EVIDENCE = REPO_ROOT / "docs" / "audit" / "motor_twin" / "evidence"
LEVELS = ("Described", "Host-tested", "Cross-compiled", "Emulated", "Board-measured")
STATES = ("ok", "partial", "missing")
FILES = {"c2000": "c2000_f28379d.yaml", "esp32s3": "esp32s3.yaml", "rpi5": "rpi5.yaml"}


class CardError(ValueError):
    pass


def card(target: str) -> dict:
    d = yaml.safe_load((CARDS / FILES[target]).read_text(encoding="utf-8"))
    if d.get("schema") != "spade.motor_twin.target/1" or d.get("id") != target:
        raise CardError(f"{target}: bad schema or id")
    for name, fact in d["facts"].items():
        if "value" not in fact or not fact.get("source"):
            raise CardError(f"{target}: the fact {name!r} has no source")
    for i in d["interfaces"]:
        if i["state"] not in STATES:
            raise CardError(f"{target}: interface state must be one of {STATES}")
    if [x for x in d["levels"] if x not in LEVELS] or "level" in d:
        raise CardError(f"{target}: the card lists the applicable levels; the reached one is computed")
    return d


def evidence_path(target: str, level: str, folder: Path = EVIDENCE) -> Path:
    return folder / f"{target}_{level.lower().replace('-', '_')}.json"


def write_evidence(target: str, level: str, passed: bool, data: dict, command: str, folder: Path = EVIDENCE) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = evidence_path(target, level, folder)
    head = {"target": target, "level": level, "pass": bool(passed), "label": "SIMULATED", "core_sha256": core_sha256(), "commit": _commit(), "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "command": command}
    path.write_text(json.dumps({**head, **data}, indent=1) + "\n", encoding="utf-8", newline="\n")
    return path


def level(target: str, folder: Path = EVIDENCE) -> dict:
    """``{"level", "steps"}``; each step has its state and the reason when it does not count."""
    steps, reached, open_ = [{"level": "Described", "ok": True, "reason": "board card"}], "Described", True
    for name in [x for x in LEVELS if x in card(target)["levels"]][1:]:
        path, ok, reason = evidence_path(target, name, folder), False, "not executed"
        if path.is_file():
            try:
                d = json.loads(path.read_text(encoding="utf-8"))
                if d.get("target") != target or d.get("level") != name:
                    reason = "the evidence is of another board or level"
                elif d.get("core_sha256") != core_sha256():
                    reason = "the C sources changed after this evidence"
                elif d.get("pass") is not True:
                    reason = "the check failed"
                else:
                    ok, reason = True, d.get("summary", "")
            except json.JSONDecodeError:
                reason = "the evidence file cannot be read"
        steps.append({"level": name, "ok": ok, "reason": reason, "evidence": path.name if path.is_file() else None})
        open_ = open_ and ok
        if open_:
            reached = name
    return {"target": target, "level": reached, "steps": steps}
