"""C4 (round 2026-12-01): scripts/ci_ollama_plumbing.py checks the connection to Ollama, never the quality. Without a
server it fails with the runtime's own message; the report always says it is not a quality measurement; the pinned
model in configs/assistant.yaml is never touched. The real run is the weekly CI job (validation-scheduled.yml)."""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci_ollama_plumbing.py"


def test_without_a_server_it_fails_and_says_why(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    before = (ROOT / "configs" / "assistant.yaml").read_bytes()
    out = subprocess.run([sys.executable, str(SCRIPT), "--model", "tiny:test", "--out", str(tmp_path / "r.json")], capture_output=True, text=True,
                         encoding="utf-8", env={**os.environ, "OLLAMA_HOST": f"127.0.0.1:{port}", "TF_CPP_MIN_LOG_LEVEL": "3"}, timeout=300)
    rep = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert out.returncode == 1 and rep["ok"] is False and "RuntimeUnavailable" in rep["error"]
    assert "NOT a quality measurement" in rep["what"] and rep["base_url_source"] == "OLLAMA_HOST"
    assert (ROOT / "configs" / "assistant.yaml").read_bytes() == before


def test_the_ci_job_says_connection_not_quality():
    wf = (ROOT / ".github" / "workflows" / "validation-scheduled.yml").read_text(encoding="utf-8")
    job = wf[wf.index("  ollama-plumbing:"):]
    assert "THIS CHECKS THE CONNECTION, NOT THE" in wf and "scripts/ci_ollama_plumbing.py" in job and "qwen3.5:9b" not in job.split("steps:")[1]
