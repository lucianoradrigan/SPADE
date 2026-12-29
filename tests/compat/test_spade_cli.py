"""C2 (round 2026-12-01, decision D9): the `spade` command — gui, doctor, mcp — on Linux, Windows and macOS, from a
folder whose name has spaces and non-ASCII characters, and on Windows through cmd and PowerShell (lesson of the
2026-11-15 Windows failure). Marked compat: the CI smoke job runs it on the three operating systems."""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from driveflow import spade_cli

pytestmark = pytest.mark.compat
ROOT = Path(__file__).resolve().parents[2]
WEIRD = "SPADE prueba ñandú Ω"


def _spade() -> str:
    exe = shutil.which("spade")
    if exe is None:
        if os.environ.get("CI"):
            pytest.fail("the spade command is not installed (pip install -e .)")
        pytest.skip("the spade command is not installed in this environment (reinstall: uv pip install -e .)")
    return exe


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def weird_dir(tmp_path):
    d = tmp_path / WEIRD
    d.mkdir()
    return d


def _env(weird_dir):
    return {**os.environ, "SPADE_WORKSPACE": str(weird_dir / "work space ñ"), "OLLAMA_HOST": f"127.0.0.1:{_free_port()}", "TF_CPP_MIN_LOG_LEVEL": "3"}


def test_gui_command_is_an_argument_list_with_the_packaged_app():
    cmd = spade_cli.gui_command(8599, "127.0.0.1", False)
    assert cmd[:4] == [sys.executable, "-m", "streamlit", "run"] and Path(cmd[4]).is_file() and Path(cmd[4]).name == "app.py"
    assert cmd[cmd.index("--server.headless") + 1] == "true" and cmd[cmd.index("--server.address") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--server.showEmailPrompt") + 1] == "false"          # AI-N95: a first-time user is not asked for an e-mail


def test_version_and_help():
    out = subprocess.run([sys.executable, "-m", "driveflow.spade_cli", "--version"], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.returncode == 0 and out.stdout.startswith("spade ")
    out = subprocess.run([sys.executable, "-m", "driveflow.spade_cli"], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.returncode == 2 and "gui" in out.stdout and "doctor" in out.stdout and "mcp" in out.stdout


def _doctor_json(cmd, cwd, env):
    out = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=300)
    rep = json.loads(out.stdout.decode("utf-8"))
    by = {c["name"]: c for c in rep["checks"]}
    assert by["workspace"]["status"] == "OK" and WEIRD in by["workspace"]["detail"], by["workspace"]
    assert by["assistant"]["status"] == "WARN"
    return rep


def test_spade_doctor_from_a_folder_with_spaces_and_non_ascii(weird_dir):
    _doctor_json([_spade(), "doctor", "--json"], weird_dir, _env(weird_dir))


@pytest.mark.skipif(sys.platform != "win32", reason="cmd and PowerShell exist on Windows only")
@pytest.mark.parametrize("shell", ["cmd", "powershell"])
def test_spade_doctor_through_windows_shells(weird_dir, shell):
    _spade()
    cmd = ["cmd", "/d", "/c", "spade doctor --json"] if shell == "cmd" else ["powershell", "-NoProfile", "-NonInteractive", "-Command", "spade doctor --json"]
    _doctor_json(cmd, weird_dir, _env(weird_dir))


def test_spade_gui_answers_its_health_endpoint(weird_dir):
    port = _free_port()
    proc = subprocess.Popen([_spade(), "gui", "--port", str(port)], cwd=weird_dir, env=_env(weird_dir), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline, ok = time.time() + 180, False
        while time.time() < deadline and not ok:
            assert proc.poll() is None, f"spade gui exited with {proc.returncode}"
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=2) as r:
                    ok = r.status == 200 and r.read().decode().strip() == "ok"
            except OSError:
                time.sleep(1)
        assert ok, "no health answer from spade gui"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
