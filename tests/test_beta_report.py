"""C7 (round 2026-12-01): the beta tester report. The zip holds exactly the listed files, never the user's files,
SPADE's database, environment variables or personal paths, and says so in MANIFEST.md."""

import json
import os
import socket
import zipfile
from pathlib import Path

import pytest

from driveflow import beta_report, doctor


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def report(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "spade.db").write_text("PRIVATE CONVERSATION", encoding="utf-8")
    (ws / "runs").mkdir()
    (ws / "runs" / "my_datasheet.pdf").write_text("USER FILE", encoding="utf-8")
    (ws / "worker.log").write_text("\n".join(f"line {i} {Path.home()}/secret/dir" for i in range(300)) + "\n", encoding="utf-8")
    monkeypatch.setenv("SPADE_WORKSPACE", str(ws))
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{_closed_port()}")
    monkeypatch.setenv("SPADE_TEST_SECRET_VARIABLE", "TOKEN-123")
    out = beta_report.collect(tmp_path / "out" / "r.zip", skip_smoke=True, skip_assistant=False)  # Ollama down: turn "not run"
    return zipfile.ZipFile(out)


def test_exactly_the_listed_files(report):
    assert sorted(report.namelist()) == sorted(["MANIFEST.md", "doctor.json", "version.json", "smoke.txt", "assistant_turn.json", "logs/worker.log", "collector.log"])


def test_nothing_private(report):
    blob = "\n".join(report.read(n).decode("utf-8") for n in report.namelist())
    for secret in ("PRIVATE CONVERSATION", "USER FILE", "my_datasheet.pdf", "TOKEN-123", "SPADE_TEST_SECRET_VARIABLE", str(Path.home())):
        assert secret not in blob, secret
    assert "~/secret/dir" in report.read("logs/worker.log").decode("utf-8")
    assert len(report.read("logs/worker.log").decode("utf-8").splitlines()) == 200


def test_contents_are_what_they_say(report):
    rep = json.loads(report.read("doctor.json"))
    assert rep["tool"] == "spade doctor" and {c["name"] for c in rep["checks"]} >= {"python", "spade package", "workspace"}
    turn = json.loads(report.read("assistant_turn.json"))
    assert turn["run"] is False and "RuntimeUnavailable" in turn["reason"]
    assert report.read("smoke.txt").decode("utf-8").startswith("not run")
    manifest = report.read("MANIFEST.md").decode("utf-8")
    assert "## Never included" in manifest and "spade.db" in manifest and "environment variables" in manifest and "simulated" in manifest


def test_anonymizer_paths_and_names(monkeypatch):
    monkeypatch.setattr(beta_report.getpass, "getuser", lambda: "alice")
    monkeypatch.setattr(beta_report.socket, "gethostname", lambda: "alice-laptop")
    a = beta_report.Anonymizer(extra={"/data/alice/SPADE": "<SPADE>"})
    out = a("/data/alice/SPADE/src x alice@alice-laptop aliceberg C:\\data\\alice\\SPADE\\y")
    assert out == "<SPADE>/src x <user>@<host> aliceberg C:<SPADE>\\y"


def test_spade_doctor_report_is_the_same_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{_closed_port()}")
    assert doctor.main(["--report", "--out", str(tmp_path / "x.zip"), "--skip-smoke", "--skip-assistant"]) == 0
    assert zipfile.ZipFile(tmp_path / "x.zip").read("assistant_turn.json")
