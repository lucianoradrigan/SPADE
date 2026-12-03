"""Test helper (C9, round 2026-12-02): the SPADE interface where a cloud provider is SIMULATED, so cloud mode can be
exercised in a real browser with no key, no network and no paid API.

    python tests/browser/cloud_replay_server.py <port>

Same app and command line as `spade gui`. The Assistant page's CLOUD_FACTORY hook (the AppTest tests use it too) is set,
before Streamlit starts, to build the real provider class with its `_send` replaced by recorded answers in the
provider's own API format (the C4 contract scenario). Nothing in SPADE's code is changed for this."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from driveflow import spade_cli  # noqa: E402
from driveflow.assistant.providers import cloud  # noqa: E402
import driveflow.viz.views.assistant as page  # noqa: E402
from tests.assistant import provider_contract as pc  # noqa: E402
from tests.assistant.test_c5_cloud_providers import anthropic_native, openai_native  # noqa: E402


def factory(provider, model, session_key=None, base_url=None):
    p = cloud.make(provider, model, session_key=session_key, base_url=base_url)
    native = anthropic_native if provider == "anthropic" else openai_native
    answers = [native(t, c, i) for i, (t, c) in enumerate(pc.TURNS)]
    p._send = lambda req: answers.pop(0)
    return p


page.CLOUD_FACTORY = factory
page.STREAM_DELAY_S = 0
port = int(sys.argv[1])

from streamlit.web import cli as stcli  # noqa: E402

cmd = spade_cli.gui_command(port, "127.0.0.1", browser=False)
sys.argv = ["streamlit", *cmd[cmd.index("run"):]]
sys.exit(stcli.main())
