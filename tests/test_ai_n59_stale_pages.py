"""AI-N59 (2026-12-14): after `git pull` from v0.3.0, an untracked viz/pages/__pycache__/ stays next to app.py and
Streamlit's old multipage mode answers the first URL with "Page not found". `spade gui` warns, with the command to
remove the folder, and deletes nothing."""

from pathlib import Path

from driveflow import spade_cli
from driveflow.spade_cli import stale_pages_warning


def test_no_pages_folder_no_warning(tmp_path):
    assert stale_pages_warning(tmp_path) is None


def test_pages_with_only_pycache_warns_with_the_command_and_deletes_nothing(tmp_path):
    cache = tmp_path / "pages" / "__pycache__"
    cache.mkdir(parents=True)
    (cache / "assistant.cpython-311.pyc").write_bytes(b"\0")
    posix = stale_pages_warning(tmp_path, windows=False)
    win = stale_pages_warning(tmp_path, windows=True)
    assert "AI-N59" in posix and "Page not found" in posix
    assert f'rm -rf "{tmp_path / "pages"}"' in posix
    assert f'Remove-Item -Recurse -Force "{tmp_path / "pages"}"' in win
    assert (cache / "assistant.cpython-311.pyc").exists()  # nothing deleted


def test_empty_pages_folder_warns(tmp_path):
    (tmp_path / "pages").mkdir()
    assert stale_pages_warning(tmp_path, windows=False)


def test_a_page_script_is_not_this_warning(tmp_path):
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "x.py").write_text("", encoding="utf-8")
    assert stale_pages_warning(tmp_path) is None


def test_spade_gui_prints_the_warning_before_starting(tmp_path, monkeypatch, capsys):
    (tmp_path / "pages" / "__pycache__").mkdir(parents=True)
    monkeypatch.setattr(spade_cli, "APP", tmp_path / "app.py")
    monkeypatch.setattr(spade_cli, "stale_pages_warning", lambda viz_dir=tmp_path, windows=None: stale_pages_warning(viz_dir, windows))
    calls = []
    monkeypatch.setattr(spade_cli.subprocess, "call", lambda cmd: calls.append(cmd) or 0)
    assert spade_cli.main(["gui"]) == 0
    assert "AI-N59" in capsys.readouterr().err and calls
    assert (tmp_path / "pages" / "__pycache__").is_dir()


def test_the_repository_itself_has_no_stale_pages_folder_in_git():
    import subprocess

    root = Path(spade_cli.__file__).resolve().parents[2]
    tracked = subprocess.run(["git", "ls-files", "src/driveflow/viz/pages"], cwd=root, capture_output=True, text=True).stdout
    assert tracked.strip() == ""
