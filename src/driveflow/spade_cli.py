"""The ``spade`` command (round 2026-12-01, task C2, decision D9).

    spade gui [--port 8501] [--host 127.0.0.1] [--browser]   # the graphical interface (Streamlit)
    spade doctor [--json] [--port 8501]                       # checks this computer (driveflow.doctor)
    spade mcp                                                 # the MCP server over stdio (driveflow.assistant.mcp_server)
    spade --version

The existing ways keep working (``streamlit run src/driveflow/viz/app.py``, ``python -m driveflow.assistant.mcp_server``,
``python scripts/smoke_test.py``). No argument goes through a shell: paths with spaces or non-ASCII characters are
passed as they are, on Linux, macOS and Windows (PowerShell and cmd). Every file this module reads is opened as UTF-8.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent / "viz" / "app.py"


def _version() -> str:
    from driveflow.doctor import _installed_version, _source_version

    return _source_version() or _installed_version("driveflow") or "unknown"


def gui_command(port: int, host: str, browser: bool) -> list[str]:
    """The Streamlit command `spade gui` runs (a list: no shell, no quoting problems)."""
    return [sys.executable, "-m", "streamlit", "run", str(APP), "--server.port", str(port), "--server.address", host,
            "--server.headless", "false" if browser else "true", "--server.showEmailPrompt", "false",  # AI-N95
            "--browser.gatherUsageStats", "false"]
    # usability 2026-12 (U4, reverted): "--client.toolbarMode minimal" hides Streamlit's "Deploy" button but also its
    # "Running…" status indicator, the user's only sign that a long simulation is still working (and the browser
    # tests' settle signal); Deploy stays until a way to hide only it exists (docs/BACKLOG_STAGE3.md B9)


def stale_pages_warning(viz_dir: Path = APP.parent, windows: bool | None = None) -> str | None:
    """AI-N59: a checkout updated with ``git pull`` from v0.3.0 keeps ``viz/pages/__pycache__/`` (git does not remove
    untracked, ignored files). With that folder next to app.py, Streamlit falls back to its old multipage mode and a page
    opened as the first URL shows "Page not found". Returns a warning with the command to remove it, or None. Nothing is
    deleted here: the user decides."""
    pages = viz_dir / "pages"
    if not pages.is_dir():
        return None
    entries = [e for e in pages.iterdir()]
    if any(e.name != "__pycache__" for e in entries):
        return None  # a real page script there is another problem (tests/test_app_pages_folder.py)
    if windows is None:
        windows = sys.platform.startswith("win")
    cmd = f'Remove-Item -Recurse -Force "{pages}"' if windows else f'rm -rf "{pages}"'
    return ("WARNING (AI-N59): the folder\n"
            f"  {pages}\n"
            "is left over from SPADE v0.3.0 (it only holds Python's __pycache__; the pages moved to app_pages/).\n"
            "With it, a page opened by its URL right after the start (for example /assistant) shows \"Page not found\".\n"
            "SPADE does not delete it for you. Remove it, then start `spade gui` again:\n"
            f"  {cmd}\n"
            "(see docs/INSTALL.md, \"Updating with git pull\").")


def _gui(args) -> int:
    cmd = gui_command(args.port, args.host, args.browser)
    warning = stale_pages_warning()
    if warning:
        print(warning, file=sys.stderr, flush=True)
    print(f"SPADE {_version()}: starting the interface at http://{args.host}:{args.port} (Ctrl+C to stop). Everything SPADE shows is simulated.", flush=True)
    try:
        return subprocess.call(cmd)
    except KeyboardInterrupt:
        return 0


def _doctor(rest: list[str]) -> int:
    from driveflow import doctor

    return doctor.main(rest)


def _mcp(args) -> int:
    import os

    from driveflow.assistant import mcp_server

    if getattr(args, "gui_port", None):  # C2: the port in the GUI confirmation links (clients without elicitation)
        os.environ["SPADE_GUI_PORT"] = str(args.gui_port)

    return mcp_server.main()  # it sets UTF-8 on stdin/stdout itself (AI-N45)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a cp1252 console or pipe must not crash on a non-ASCII path (lesson of 2026-11-15)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="spade", description="SPADE: simulation, control and AI diagnosis of electric drives. Everything it produces is simulated.")
    ap.add_argument("--version", action="version", version=f"spade {_version()}")
    sub = ap.add_subparsers(dest="command", metavar="{gui,doctor,mcp}")
    g = sub.add_parser("gui", help="open the graphical interface")
    g.add_argument("--port", type=int, default=8501)
    g.add_argument("--host", default="127.0.0.1", help="address to listen on (default: this computer only)")
    g.add_argument("--browser", action="store_true", help="also open a browser tab")
    sub.add_parser("doctor", help="check this computer (add --json for machine-readable output)", add_help=False)
    m = sub.add_parser("mcp", help="MCP server over stdio, for Claude Desktop / Claude Code and other MCP clients")
    m.add_argument("--gui-port", type=int, default=None, help="port of `spade gui` for confirmation links when the client has no elicitation (default 8501)")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["doctor"]:
        return _doctor(argv[1:])
    args = ap.parse_args(argv)
    if args.command == "gui":
        return _gui(args)
    if args.command == "mcp":
        return _mcp(args)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
