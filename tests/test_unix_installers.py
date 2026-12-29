"""The .deb and .pkg installers' pieces that can be checked without building them. The installers themselves are built,
installed and started by .github/workflows/installers.yml."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIX = ROOT / "packaging" / "unix"


def _load(path):
    spec = importlib.util.spec_from_file_location(f"_pkg_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _build(folder, commit, files):
    for name, text in {**files, "packaging/unix/BUILD_INFO.json": json.dumps({"version": "1", "commit": commit})}.items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return folder


def test_an_update_refreshes_the_program_and_keeps_the_users_work(tmp_path):
    launch = _load(UNIX / "launch.py")
    home = tmp_path / "home"
    one = _build(tmp_path / "one", "a" * 40, {"src/old_page.py": "1", "src/app.py": "1", "configs/x.yaml": "shipped 1", "configs/y.yaml": "1"})
    repo = launch.prepare(one, home)
    assert (repo / "src" / "app.py").read_text(encoding="utf-8") == "1"
    (repo / "workspace").mkdir()
    (repo / "workspace" / "run.json").write_text("mine", encoding="utf-8")
    (repo / "configs" / "x.yaml").write_text("changed by me", encoding="utf-8")
    assert launch.prepare(one, home) == repo and (repo / "configs" / "x.yaml").read_text(encoding="utf-8") == "changed by me"

    two = _build(tmp_path / "two", "b" * 40, {"src/app.py": "2", "configs/x.yaml": "shipped 2", "configs/y.yaml": "2"})
    launch.prepare(two, home)
    assert (repo / "src" / "app.py").read_text(encoding="utf-8") == "2" and not (repo / "src" / "old_page.py").exists()
    assert (repo / "workspace" / "run.json").read_text(encoding="utf-8") == "mine"
    assert (repo / "configs" / "x.yaml").read_text(encoding="utf-8") == "shipped 2"
    kept = home / "changed_before_update" / "aaaaaaa"
    assert [p.relative_to(kept).as_posix() for p in kept.rglob("*") if p.is_file()] == ["configs/x.yaml"]
    assert (kept / "configs" / "x.yaml").read_text(encoding="utf-8") == "changed by me"


def test_an_interrupted_copy_is_repeated(tmp_path):
    launch = _load(UNIX / "launch.py")
    one = _build(tmp_path / "one", "a" * 40, {"src/app.py": "1"})
    repo = launch.prepare(one, tmp_path / "home")
    (repo / "packaging" / "unix" / "BUILD_INFO.json").unlink()
    (repo / "src" / "app.py").unlink()
    launch.prepare(one, tmp_path / "home")
    assert (repo / "src" / "app.py").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="the Linux and macOS launcher")
def test_the_users_folder(monkeypatch, tmp_path):
    launch = _load(UNIX / "launch.py")
    monkeypatch.setenv("SPADE_HOME", str(tmp_path / "x"))
    assert launch.user_home() == tmp_path / "x"
    monkeypatch.delenv("SPADE_HOME")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(launch.sys, "platform", "linux")
    assert launch.user_home() == tmp_path / "data" / "SPADE"


def test_the_bundled_python_is_pinned_for_every_target():
    build = _load(UNIX / "build_installer.py")
    assert len(build.TARGETS) == 3 and all(len(t[1]) == 64 for t in build.TARGETS.values())
    assert build.package_version() in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_the_launchers_point_at_files_that_exist():
    assert "/opt/spade/SPADE/packaging/unix/launch.py" in (UNIX / "spade.sh").read_text(encoding="utf-8")
    assert "/SPADE/packaging/unix/launch.py" in (UNIX / "spade_macos.sh").read_text(encoding="utf-8")
    assert "Exec=/usr/bin/spade" in (UNIX / "spade.desktop").read_text(encoding="utf-8")
    assert (ROOT / "packaging" / "launch_app.py").exists()


def test_the_windows_update_removes_the_old_program_folders():
    iss = (ROOT / "packaging" / "windows" / "spade.iss").read_text(encoding="utf-8")
    block = iss.split("[InstallDelete]")[1].split("[Files]")[0]
    assert "{app}\\python" in block and "{app}\\SPADE\\src" in block and "workspace" not in block


def test_the_installed_app_starts_without_asking_for_an_email(monkeypatch, tmp_path):
    """AI-N95: Streamlit's first-run question kept the interface from starting in a terminal window."""
    app = _load(ROOT / "packaging" / "launch_app.py")
    started = []

    class Child:
        def __init__(self, cmd, **kw):
            started.append(cmd)

        def wait(self):
            return 0

        def terminate(self):
            pass

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SPADE_NO_BROWSER", raising=False)
    monkeypatch.setattr(app.subprocess, "Popen", Child)
    monkeypatch.setattr(app, "port_in_use", lambda port: False)
    monkeypatch.setattr(app.signal, "signal", lambda *a: None)
    assert app.main(tmp_path, tmp_path / "BUILD_INFO.json") == 0
    worker, gui = started
    assert "driveflow.jobs.worker" in worker
    assert gui[gui.index("--server.showEmailPrompt") + 1] == "false" and gui[gui.index("--server.headless") + 1] == "false"
