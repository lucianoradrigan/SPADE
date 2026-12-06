"""C1 (round 2026-12-01): `spade doctor` answers OK / WARN / FAIL with an action per line, and never turns a missing
assistant into a failure. These tests need no network: Ollama is pointed at a closed port or faked."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from driveflow import doctor

ROOT = Path(__file__).resolve().parents[1]


def _closed_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]  # closed again when the block ends


def test_without_ollama_the_assistant_warns_and_nothing_fails(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{_closed_port()}")
    checks = doctor.check_ollama(timeout=1.0)
    assert [c.status for c in checks] == ["WARN"]
    assert checks[0].detail.startswith("assistant unavailable") and "ollama.com" in checks[0].action


def test_missing_model_and_digest_mismatch_give_the_exact_command(monkeypatch):
    from driveflow.assistant.config import load_config

    tag, pinned = load_config()["model"]["tag"], load_config()["model"]["digest"]
    answers = {"/api/version": {"version": "0.0-test"}, "/api/tags": {"models": []}}
    monkeypatch.setattr(doctor, "_get_json", lambda url, timeout: answers[url[url.index("/api"):]])
    checks = doctor.check_ollama()
    assert [c.status for c in checks] == ["OK", "WARN"] and checks[1].action == f"Download it: ollama pull {tag}"
    answers["/api/tags"] = {"models": [{"name": tag, "digest": "0" * 64}]}
    checks = doctor.check_ollama()
    assert checks[1].status == "WARN" and f"ollama pull {tag}" in checks[1].action and "differs from the pinned" in checks[1].detail
    answers["/api/tags"] = {"models": [{"name": tag, "digest": pinned}]}
    assert [c.status for c in doctor.check_ollama()] == ["OK", "OK"]


def test_a_stale_install_is_a_warning_with_the_reinstall_command(monkeypatch):
    """The 'v0.1.0' case: an old editable install whose metadata predates the source tree."""
    monkeypatch.setattr(doctor, "_installed_version", lambda d: "0.1.0" if d == "driveflow" else "1.0")
    monkeypatch.setattr(doctor, "_source_version", lambda: "0.2.2")
    c = doctor.check_package()
    assert c.status == "WARN" and "0.1.0" in c.detail and "0.2.2" in c.detail and "uv pip install -e" in c.action


def test_not_installed_is_a_failure(monkeypatch):
    monkeypatch.setattr(doctor, "_installed_version", lambda d: None)
    assert doctor.check_package().status == "FAIL"
    assert doctor.check_distributions().status == "FAIL"


@pytest.mark.parametrize("version,status", [((3, 11), "OK"), ((3, 12), "OK"), ((3, 13), "FAIL"), ((3, 10), "FAIL")])
def test_python_versions(monkeypatch, version, status):
    monkeypatch.setattr(sys, "version_info", (*version, 0, "final", 0))
    assert doctor.check_python().status == status


def test_unknown_hardware_is_not_an_error():
    ram, gpu = doctor.check_hardware(ram_gb=None, gpus=None, detect=False)
    assert ram.status == gpu.status == "OK" and "unknown" in ram.detail


def test_below_the_requirements_is_a_warning():
    low_ram = doctor.REQUIREMENTS["ram_gb_min"] - 1
    small = [{"name": "test GPU", "vram_gb": doctor.REQUIREMENTS["vram_gb_recommended"] - 1}]
    ram, gpu = doctor.check_hardware(ram_gb=low_ram, gpus=small, detect=False)
    assert ram.status == gpu.status == "WARN" and "docs/HARDWARE.md" in ram.detail


def test_an_unwritable_workspace_fails(monkeypatch, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("SPADE_WORKSPACE", str(blocker / "ws"))  # a path below a regular file cannot be created
    c = doctor.check_workspace()
    assert c.status == "FAIL" and "SPADE_WORKSPACE" in c.action


def test_a_busy_port_is_a_warning_with_another_port():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        c = doctor.check_port(port)
    assert c.status == "WARN" and f"--port {port + 1}" in c.action


def test_json_output_and_exit_code(tmp_path):
    """The whole command, as a user (or the beta kit) runs it: valid JSON, one entry per check, exit 0 without FAIL."""
    env = {**__import__("os").environ, "OLLAMA_HOST": f"127.0.0.1:{_closed_port()}", "SPADE_WORKSPACE": str(tmp_path / "ws"),
           "PYTHONPATH": str(ROOT / "src") + __import__("os").pathsep + str(ROOT)}
    out = subprocess.run([sys.executable, "-m", "driveflow.doctor", "--json", "--port", str(_closed_port())], capture_output=True, text=True,
                         encoding="utf-8", env=env, timeout=120)
    rep = json.loads(out.stdout)
    by = {c["name"]: c for c in rep["checks"]}
    assert by["assistant"]["status"] == "WARN" and "assistant unavailable" in by["assistant"]["detail"]
    for name in ("operating system", "python", "dependencies", "workspace", "gui port"):
        assert by[name]["status"] == "OK", by[name]
    assert all(set(c) == {"name", "status", "detail", "action", "data"} and c["status"] in doctor.STATUSES for c in rep["checks"])
    assert (out.returncode == 0) == (rep["summary"]["overall"] != "FAIL")


def test_text_output_has_one_action_per_problem():
    checks = [doctor.Check("a", "OK", "fine"), doctor.Check("b", "WARN", "meh", "do this"), doctor.Check("c", "FAIL", "bad", "do that")]
    text = doctor.format_text(checks)
    assert "[WARN] b" in text and "-> do this" in text and "-> do that" in text and "1 OK, 1 WARN, 1 FAIL -> FAIL" in text


@pytest.mark.parametrize("ram,shown", [(15.96, "15.96 GB"), (15.999, "15.99 GB"), (12.0, "12.0 GB"), (15.94, "15.9 GB")])
def test_ai_n53_ram_just_below_the_limit_is_not_printed_as_the_limit(ram, shown):
    """AI-N53 (found by the β5/β6-CI-proxy on windows-latest, 2026-12-06): "16.0 GB, below the 16 GB" contradicted itself."""
    from driveflow import doctor

    c = next(c for c in doctor.check_hardware(ram_gb=ram, gpus=None, detect=False) if c.name == "ram")
    assert c.status == "WARN" and c.detail.startswith(f"{shown}, below the 16 GB") and "16.0 GB, below" not in c.detail
