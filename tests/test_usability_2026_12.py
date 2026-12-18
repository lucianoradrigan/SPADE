"""Round 2026-12-18 T3: the small corrections of the usability review (docs/audit/usability/usability_2026-12.md), each
with its test."""

import pytest

from driveflow.assistant.cli import start_hint


@pytest.mark.parametrize("system,expected,absent", [
    ("Linux", "systemctl start ollama", None),
    ("Darwin", "open the Ollama app", "systemctl"),
    ("Windows", "open the Ollama app", "systemctl"),
])
def test_u1_the_start_hint_fits_the_users_system(system, expected, absent):
    h = start_hint(system)
    assert expected in h and (absent is None or absent not in h)


def test_u1_the_runtime_error_is_short_and_has_no_raw_python_error():
    from driveflow.assistant.core import llm

    c = llm.OllamaClient({"base_url": "http://127.0.0.1:9", "model": {"tag": "qwen3.5:9b"}, "timeout_s": 2})
    with pytest.raises(llm.RuntimeUnavailable) as e:
        c.check()
    msg = str(e.value)
    assert "connection refused" in msg and "urlopen" not in msg and "Errno" not in msg and "systemctl" not in msg


def test_u2_the_assistant_status_is_in_plain_words():
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "src/driveflow/viz/views/assistant.py").read_text(encoding="utf-8")
    assert "experimental: it does not meet its own benchmarks yet" in src
    assert 'f" · status: {status}"' not in src  # the internal "F1.1 round-3 rule" wording is only in the help text


def test_u3_the_sidebar_version_is_the_checkout_version():
    import tomllib
    from pathlib import Path

    from driveflow.viz.adapters.workspace import workspace_status

    root = Path(__file__).resolve().parents[1]
    expected = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert workspace_status()["version"] == expected


def test_u4_spade_gui_keeps_streamlits_running_indicator():
    """U4 reverted: toolbarMode=minimal hid the "Running…" status widget (measured: seen in 0 of 40 samples during a
    Monitoring pass, 37 of 40 with the default)."""
    from driveflow.spade_cli import gui_command

    assert "--client.toolbarMode" not in gui_command(8501, "127.0.0.1", False)


def test_u5_the_dc_motor_page_says_where_the_load_torque_is():
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    app = Path(__file__).resolve().parents[1] / "src/driveflow/viz/app.py"
    at = AppTest.from_file(str(app), default_timeout=300)
    at.run()
    at.switch_page("app_pages/dc_motor.py").run()
    assert not at.exception
    captions = " ".join(c.value for c in at.caption)
    assert "Load torque" in captions and "Parameters" in captions and "Advanced" in captions
    assert any(n.label == "Extra load torque (N·m)" for n in at.number_input)
