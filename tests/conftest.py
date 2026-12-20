"""Suite-wide fixtures.

Every test gets its own SPADE workspace (driveflow.runs.store.workspace_root reads
$SPADE_WORKSPACE), so pages that persist runs or jobs never write into the repository's
./workspace and tests never see each other's records."""

import pytest


@pytest.fixture(autouse=True)
def _isolated_spade_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "spade_workspace"))


def pytest_addoption(parser):
    parser.addoption("--run-llm", action="store_true", default=False,
                     help="run the @pytest.mark.llm tests against the local Ollama (assistant, phase 1)")
    parser.addoption("--run-browser", action="store_true", default=False,
                     help="run the @pytest.mark.browser tests (a real Chromium through Playwright; CI job gui-browser, task C3)")


def pytest_collection_modifyitems(config, items):
    """@pytest.mark.llm tests need a real local model runtime: skipped unless --run-llm (B4).
    @pytest.mark.browser tests need a browser (Playwright + Chromium): skipped unless --run-browser (C3, 2026-12-01)."""
    for marker, option, reason in (("llm", "--run-llm", "needs the local model runtime; run with --run-llm"),
                                   ("browser", "--run-browser", "needs a browser (python -m playwright install chromium); run with --run-browser")):
        if config.getoption(option):
            continue
        skip = pytest.mark.skip(reason=reason)
        for item in items:
            if marker in item.keywords:
                item.add_marker(skip)


@pytest.fixture(autouse=True)
def _model_path_for_scripted_tests(request, monkeypatch):
    """Round 2026-12-20: the assistant answers a direct simulation request by itself (direct.py, guard direct_proposal), with
    no model call. The tests written before it script the model for such requests to test something else (providers, the
    CLI, F6 context sentences); they keep the model path. A test marked @pytest.mark.direct_proposal gets the real path."""
    if request.node.get_closest_marker("direct_proposal"):
        return
    try:
        from driveflow.assistant import direct
    except ImportError:
        return
    monkeypatch.setattr(direct, "plan", lambda text, state: None)
