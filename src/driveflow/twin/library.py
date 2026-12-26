"""The controller artifacts this installation has: those of the repository and those of the workspace.
All of them are candidates; there is no promoted controller."""

from __future__ import annotations

from pathlib import Path

from driveflow.twin.profile import REPO_ROOT

SHIPPED = REPO_ROOT / "configs" / "motor_twin" / "artifacts"
WORKSPACE = REPO_ROOT / "workspace" / "motor_twin"


def folders() -> list[Path]:
    """Folders with a ``manifest.json``, the shipped ones first."""
    found = sorted(p.parent for p in SHIPPED.glob("*/manifest.json"))
    if WORKSPACE.is_dir():
        found += sorted(p.parent for depth in ("*", "*/*") for p in WORKSPACE.glob(f"{depth}/manifest.json"))
    return found


def name(folder: Path) -> str:
    """Short name used in jobs and in the GUI, relative to the repository."""
    return folder.relative_to(REPO_ROOT).as_posix()


def find(text: str) -> Path:
    """The folder of a name or of an artifact id. Only known folders: a job cannot read anywhere else."""
    import json

    for f in folders():
        if text and text in (name(f), f.name):
            return f
    for f in folders():
        try:
            if json.loads((f / "manifest.json").read_text(encoding="utf-8")).get("id") == text:
                return f
        except (OSError, ValueError):
            continue
    raise KeyError(f"there is no artifact {text!r} in this installation")
