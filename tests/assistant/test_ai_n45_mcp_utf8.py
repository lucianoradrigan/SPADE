"""AI-N45 (2026-12-01, found in task C2): the MCP server died on Windows. Python opens a pipe with the locale encoding
(cp1252 on Windows) and the first tool answer with a character outside it ('→' in a search_docs answer) raised
UnicodeEncodeError, so an MCP client on Windows (Claude Desktop launches the server over pipes) lost the server.
Here cp1252 stdio is forced with PYTHONIOENCODING on every OS; the server must answer every request in UTF-8.
Marked compat: it runs on Linux, Windows and macOS in CI."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.compat
ROOT = Path(__file__).resolve().parents[2]

MSGS = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "search_docs", "arguments": {"query": "divergence below R* load resistance"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_docs", "arguments": {"query": "resistencia de carga ñ Ω"}}}]


def _talk(cmd):
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0", "TF_CPP_MIN_LOG_LEVEL": "3",
           "PYTHONPATH": str(ROOT / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")}
    data = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in MSGS).encode("utf-8")
    p = subprocess.run(cmd, input=data, capture_output=True, env=env, timeout=600)
    err = p.stderr.decode("utf-8", "replace")
    assert "UnicodeEncodeError" not in err and "Traceback" not in err, err[-2000:]
    return {d["id"]: d for d in (json.loads(x) for x in p.stdout.decode("utf-8").splitlines() if x.strip())}


def _check(answers):
    assert set(answers) == {1, 2, 3}
    raw = json.dumps(answers[2]["result"]["structuredContent"], ensure_ascii=False)
    assert any(ch in raw for ch in "→Ω≈≤∞"), "the test needs an answer with a character outside cp1252 (the one that crashed)"
    assert json.loads(answers[3]["result"]["content"][0]["text"])["query"] == "resistencia de carga ñ Ω", "the UTF-8 query must come back intact (no mojibake)"


def test_mcp_server_module_answers_in_utf8_on_a_cp1252_pipe():
    _check(_talk([sys.executable, "-m", "driveflow.assistant.mcp_server"]))


def test_spade_mcp_answers_in_utf8_on_a_cp1252_pipe():
    exe = shutil.which("spade")
    if exe is None:
        if os.environ.get("CI"):
            pytest.fail("the spade command is not installed (pip install -e .)")
        pytest.skip("the spade command is not installed in this environment")
    _check(_talk([exe, "mcp"]))
