"""Starts SPADE from the Linux (.deb) and macOS (.pkg) installers. Run with the bundled Python.

The installed program is read-only (/opt/spade, SPADE.app), and SPADE writes its workspace, datasets and runs next to
its sources. So the source tree is copied once to the user's own folder, and SPADE runs from there:

    Linux   $XDG_DATA_HOME/SPADE/SPADE (~/.local/share/SPADE/SPADE)
    macOS   ~/Library/Application Support/SPADE/SPADE

When another build is installed the program files are refreshed: src/ is replaced (a page removed from SPADE must not
stay behind, AI-N59) and the other shipped files are overwritten. Everything the user created (workspace/, data/,
new runs under configs/) is kept, and a shipped file that the user changed is first copied to
changed_before_update/<commit>/ in the same folder.

    launch.py                    the app in this window
    launch.py doctor|mcp|gui ... the `spade` command (driveflow.spade_cli)
    launch.py --prepare          only the copy; prints the folder
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SHIPPED = Path(__file__).resolve().parents[2]
BUILD_INFO = Path("packaging") / "unix" / "BUILD_INFO.json"


def user_home() -> Path:
    """The folder that holds the user's copy ($SPADE_HOME when set)."""
    if os.environ.get("SPADE_HOME"):
        return Path(os.environ["SPADE_HOME"])
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "SPADE"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "SPADE"


def _read(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def keep_changed(home: Path) -> list[str]:
    """Copies aside the shipped files that the user changed since the last copy."""
    manifest = home / "shipped_files.json"
    if not manifest.exists():
        return []
    old = json.loads(manifest.read_text(encoding="utf-8"))
    changed = [f for f, sha in old["files"].items() if (home / "SPADE" / f).is_file() and _sha(home / "SPADE" / f) != sha]
    for f in changed:
        dest = home / "changed_before_update" / old["commit"][:7] / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(home / "SPADE" / f, dest)
    if changed:
        print(f"{len(changed)} program file(s) you had changed were kept in {home / 'changed_before_update'}", flush=True)
    return changed


def prepare(shipped: Path, home: Path) -> Path:
    """The user's copy of ``shipped``, made or refreshed when the installed build changed. BUILD_INFO.json is written
    last, so an interrupted copy is repeated."""
    repo = home / "SPADE"
    if _read(repo / BUILD_INFO) == _read(shipped / BUILD_INFO) and (repo / BUILD_INFO).exists():
        return repo
    print(f"Preparing SPADE in {repo} (only the first time and after an update) ...", flush=True)
    if (repo / BUILD_INFO).exists():
        keep_changed(home)
    (repo / BUILD_INFO).unlink(missing_ok=True)
    if (repo / "src").exists():
        shutil.rmtree(repo / "src")
    skip = shipped / BUILD_INFO
    shutil.copytree(shipped, repo, dirs_exist_ok=True, symlinks=True, copy_function=shutil.copyfile,
                    ignore=lambda d, names: [n for n in names if Path(d) / n == skip])
    files = {p.relative_to(shipped).as_posix(): _sha(p) for p in shipped.rglob("*") if p.is_file() and p != skip}
    commit = json.loads(skip.read_text(encoding="utf-8"))["commit"]
    (home / "shipped_files.json").write_text(json.dumps({"commit": commit, "files": files}), encoding="utf-8")
    (repo / BUILD_INFO).write_bytes(skip.read_bytes())
    return repo


def main(argv: list[str]) -> int:
    home = user_home()
    repo = prepare(SHIPPED, home)
    if argv == ["--prepare"]:
        print(repo)
        return 0
    env = {"PYTHONPATH": str(repo / "src"), "PYTHONNOUSERSITE": "1", "PYTHONPYCACHEPREFIX": str(home / "pycache")}
    if argv:
        return subprocess.call([sys.executable, "-m", "driveflow.spade_cli", *argv], env={**os.environ, **env, "PYTHONUTF8": "1"})
    sys.path.insert(0, str(repo / "packaging"))
    import launch_app

    return launch_app.main(repo, repo / BUILD_INFO, env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
