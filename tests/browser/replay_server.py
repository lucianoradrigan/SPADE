"""Test helper (C3, round 2026-12-01): the SPADE interface with the assistant on a recorded cassette (ReplayClient),
so a whole assistant turn can run in a real browser on a CI runner without Ollama or a GPU.

    python tests/browser/replay_server.py <cassette.json> <port>

Same app and same command line as `spade gui` (driveflow.spade_cli.gui_command); the only difference is the client the
Assistant page builds, set in this process before Streamlit starts (the page's CLIENT_FACTORY hook, used by the
AppTest tests too). Nothing in SPADE's code is changed for this."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from driveflow import spade_cli  # noqa: E402
from driveflow.assistant.core import llm  # noqa: E402
import driveflow.viz.views.assistant as page  # noqa: E402

cassette, port = sys.argv[1], int(sys.argv[2])
page.CLIENT_FACTORY = lambda: llm.ReplayClient(cassette, strict=False)
page.STREAM_DELAY_S = 0
# round 2026-12-20: the cassettes script the model for direct simulation requests; SPADE's own direct path (direct.py,
# which answers such a request without a model call) is turned off here, as for the scripted unit tests (tests/conftest.py)
from driveflow.assistant import direct  # noqa: E402

direct.plan = lambda text, state: None

from streamlit.web import cli as stcli  # noqa: E402

cmd = spade_cli.gui_command(port, "127.0.0.1", browser=False)
sys.argv = ["streamlit", *cmd[cmd.index("run"):]]
sys.exit(stcli.main())
