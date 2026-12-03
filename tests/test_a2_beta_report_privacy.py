"""A2 (round 2026-12-02, decision D4): the zip of `spade doctor --report` holds no personal path, user name, computer
name, environment variable or API key, and docs/BETA_TESTING.md and the issue template say where it goes and that the
issue is public. The report is generated for real (smoke test and assistant turn skipped, Ollama pointed at a closed
port); personal values are planted where a careless collector would pick them up."""

import getpass
import os
import socket
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

from driveflow import beta_report

ROOT = Path(__file__).resolve().parents[1]
KEYS = {"ANTHROPIC_API_KEY": "sk-ant-api03-" + "A1b2C3d4" * 6, "OPENAI_API_KEY": "sk-proj-" + "Zz9Yy8Xx" * 6,
        "GEMINI_API_KEY": "AIza" + "Sy0123456789abcdefghijklmnopqrstu", "OPENROUTER_API_KEY": "sk-or-v1-" + "0f" * 32,
        "HF_TOKEN": "hf_" + "q" * 34}


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def blob(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    # a worker log that, by accident, contains a key, the user and host names and the venv path
    leak = f"{KEYS['ANTHROPIC_API_KEY']} {getpass.getuser()}@{socket.gethostname()} {sys.prefix} {KEYS['OPENAI_API_KEY']}"
    (ws / "worker.log").write_text(f"start\n{leak}\nend\n", encoding="utf-8")
    monkeypatch.setenv("SPADE_WORKSPACE", str(ws))
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{_closed_port()}")
    monkeypatch.setenv("SPADE_A2_MARKER_VARIABLE", "marker-value-a2-7f3e")
    for k, v in KEYS.items():
        monkeypatch.setenv(k, v)
    out = beta_report.collect(tmp_path / "r.zip", skip_smoke=True, skip_assistant=True)
    z = zipfile.ZipFile(out)
    return "\n".join(z.read(n).decode("utf-8") for n in z.namelist())


def test_no_api_key_in_the_zip(blob):
    for k, v in KEYS.items():
        assert v not in blob, k
        assert v[:12] not in blob, k  # not even a prefix of it


def test_no_personal_path_user_or_host(blob):
    assert str(Path.home()) not in blob and str(ROOT) not in blob
    if sys.prefix != sys.base_prefix:
        assert sys.prefix not in blob
    for name in (getpass.getuser(), socket.gethostname()):
        if len(name) >= 3:
            assert not any(tok.strip("\"',:;()[]{}") == name for tok in blob.replace("@", " ").replace("/", " ").replace("\\", " ").split()), name


def test_no_environment_variables(blob):
    assert "SPADE_A2_MARKER_VARIABLE" not in blob and "marker-value-a2-7f3e" not in blob
    assert os.environ.get("PATH", "") not in blob
    # the values of the key variables never appear (test_no_api_key_in_the_zip); since C6 (2026-12-02) doctor reports
    # "key present (ANTHROPIC_API_KEY)" for SPADE's own documented key variables, so only those names may appear
    from driveflow.assistant.providers import keys as K

    documented = {v for p in K.load_providers()["providers"].values() for v in p["key_env"]}
    for k in KEYS:
        assert k in documented or k not in blob, k


def test_the_anonymizer_removes_key_shapes_anywhere():
    a = beta_report.Anonymizer()
    for v in KEYS.values():
        assert v not in a(f"error: invalid key {v} (401)")


def test_issue_template_beta_report():
    t = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/beta_report.yml").read_text(encoding="utf-8"))
    assert t["name"] == "Beta report"
    body = t["body"]
    ids = {b.get("id") for b in body}
    assert {"os", "cpu", "ram", "gpu", "spade_version", "task1", "task2", "task3", "task4", "task5", "report_zip"} <= ids
    text = yaml.safe_dump(t)
    assert "public" in text.lower() and "spade doctor --report" in text and "MANIFEST.md" in text
    tasks = (ROOT / "docs/BETA_TESTING.md").read_text(encoding="utf-8")
    assert "beta_report.yml" in tasks or "Beta report" in tasks
    assert "public" in tasks.lower() and "<por definir por Luciano>" not in tasks
