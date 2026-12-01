"""AI-N47 (2026-12-01, found by the Windows CI of task C2): SPADE read and wrote its text files with the platform's
default encoding. On Windows (cp1252) the documentation the assistant searches, the glossary, the catalog cards, the
audit notices and the run metadata were decoded as mojibake ('→' became 'â†’', 'Ω' became 'Î©'), and writing a
non-ASCII text could fail. Every text read and write in src/driveflow now says encoding="utf-8" (the lesson of the
2026-11-15 Windows failure, CLAUDE.md). Marked compat: CI runs it on Linux, Windows and macOS."""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.compat
ROOT = Path(__file__).resolve().parents[1]
NON_PATH_OPENERS = {"os", "io", "gzip", "zipfile", "tarfile", "urllib", "webbrowser", "Image", "h5py", "z", "zf", "tf"}


def _mode(call, i):
    if len(call.args) > i and isinstance(call.args[i], ast.Constant) and isinstance(call.args[i].value, str):
        return call.args[i].value
    for k in call.keywords:
        if k.arg == "mode":
            return k.value.value if isinstance(k.value, ast.Constant) else None
    return "r" if len(call.args) <= i else None


def _text_io_without_encoding(call) -> bool:
    if any(k.arg == "encoding" or k.arg is None for k in call.keywords):
        return False
    f = call.func
    if isinstance(f, ast.Attribute) and f.attr in ("read_text", "write_text"):
        return True
    if isinstance(f, ast.Name) and f.id == "open":
        m = _mode(call, 1)
        return m is not None and "b" not in m
    if isinstance(f, ast.Attribute) and f.attr == "open" and not (isinstance(f.value, ast.Name) and f.value.id in NON_PATH_OPENERS):
        m = _mode(call, 0)
        return m is not None and "b" not in m
    return False


def test_every_text_read_and_write_in_the_package_names_utf8():
    offenders = []
    for py in sorted((ROOT / "src" / "driveflow").rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        offenders += [f"{py.relative_to(ROOT)}:{n.lineno}" for n in ast.walk(tree) if isinstance(n, ast.Call) and _text_io_without_encoding(n)]
    assert not offenders, "text I/O without encoding=\"utf-8\" (AI-N47):\n" + "\n".join(offenders)


def test_search_docs_keeps_the_documents_characters():
    """On Windows before the fix, this answer came back as cp1252 mojibake (no '→' or '≈' left in it)."""
    import json

    from driveflow.assistant import catalog
    from driveflow.assistant.core.policy import SessionState

    out = catalog.search_docs(SessionState(mode="configuration"), "divergence below R* load resistance")
    blob = json.dumps(out, ensure_ascii=False)
    assert any(ch in blob for ch in "→≈≤Ω"), "the documentation snippets lost their non-ASCII characters"
    assert "â†’" not in blob and "Î©" not in blob, "mojibake in the documentation snippets"
