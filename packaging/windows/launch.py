"""Starts SPADE from the Windows installer (packaging/windows). Run by the "SPADE" shortcut with the bundled Python.

The installed tree is a SPADE checkout (<app>/SPADE) plus an embedded Python (<app>/python) whose python312._pth puts
<app>/SPADE/src on the path, so the repository-relative paths (configs/, data/, workspace/) resolve exactly as in a clone.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "packaging"))   # the embedded Python does not add the script's folder

import launch_app  # noqa: E402

if __name__ == "__main__":
    sys.exit(launch_app.main(REPO, REPO / "packaging" / "windows" / "BUILD_INFO.json"))
