"""Starts an installed SPADE: the job worker in the background and the Streamlit app in this window, which opens the
browser at http://localhost:8501. Closing the window stops both. Used by the launchers of the three installers
(packaging/windows/launch.py, packaging/unix/launch.py)."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import webbrowser
from pathlib import Path

PORT = 8501


def port_in_use(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def _stop(*_):
    raise KeyboardInterrupt


def main(repo: Path, build_info: Path, extra_env: dict | None = None, port: int = PORT) -> int:
    os.chdir(repo)
    if port_in_use(port):
        print(f"SPADE is already running: opening http://localhost:{port}")
        webbrowser.open(f"http://localhost:{port}")
        return 0
    env = dict(os.environ, PYTHONUTF8="1", TF_CPP_MIN_LOG_LEVEL="2", **(extra_env or {}))
    try:
        b = json.loads(build_info.read_text(encoding="utf-8"))
        print(f"SPADE {b['version']} (commit {b['commit'][:7]})")
    except (OSError, ValueError, KeyError):
        pass
    print(f"SPADE is starting. The browser opens at http://localhost:{port} in a few seconds.")
    print("Keep this window open while you use SPADE; close it to stop SPADE.\n", flush=True)
    for name in ("SIGHUP", "SIGTERM"):        # a closed terminal window: stop the worker too
        if hasattr(signal, name) and os.name != "nt":
            signal.signal(getattr(signal, name), _stop)
    headless = "true" if os.environ.get("SPADE_NO_BROWSER") else "false"
    children = [subprocess.Popen([sys.executable, "-m", "driveflow.jobs.worker", "serve"], cwd=repo, env=env)]
    try:
        children.append(subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(repo / "src" / "driveflow" / "viz" / "app.py"), "--server.port", str(port),
             "--server.address", "localhost", "--server.headless", headless, "--server.showEmailPrompt", "false", "--browser.gatherUsageStats", "false"], cwd=repo, env=env))
        return children[-1].wait()
    except KeyboardInterrupt:
        return 0
    finally:
        for c in children:
            c.terminate()
