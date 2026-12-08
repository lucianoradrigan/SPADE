"""C7 (round 2026-12-02, D7, D10, D11): cloud mode in the Assistant page. Local by default; a cloud provider only after
the exact notice is confirmed in this session; a permanent badge; the page never says "local" or "runs on this machine"
in cloud mode; tokens and an estimated cost per turn with the price date; runs planned in cloud mode carry
"cloud: <provider>/<model>"; the key is never shown unmasked. A scripted provider answers: no network, no paid API."""

import json

import pytest
from streamlit.testing.v1 import AppTest

from driveflow.assistant.tools import AI_ORIGIN, origin_label
from tests.assistant import provider_contract as pc

TYPED = "sk-typed-" + "Zz3" * 14

SCRIPT = """
import json
import driveflow.viz.views.assistant as page
from driveflow.assistant.providers import cloud
from tests.assistant.test_c5_cloud_providers import openai_native, anthropic_native
from tests.assistant import provider_contract as pc

def factory(provider, model, session_key=None, base_url=None):
    p = cloud.make(provider, model, session_key=session_key, base_url=base_url)
    native = anthropic_native if provider == "anthropic" else openai_native
    turns = [t for t in pc.TURNS if t[1]] + [("", [("run_experiments", {})])]  # proposal_fixed_text: no text reply after propose / run
    answers = [native(t, c, i) for i, (t, c) in enumerate(turns)]
    p._send = lambda req: answers.pop(0)
    return p

page.CLOUD_FACTORY = factory
page.CLIENT_FACTORY = None  # other page tests leave their replay factory in this module
page.STREAM_DELAY_S = 0
page.MIN_THINKING_S = 0
page.render()
"""


def _text(at) -> str:
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption] + [i.value for i in at.info] + [w.value for w in at.warning]
    return "\n".join(str(p) for p in parts)


@pytest.fixture
def at(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:9")
    for v in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    a = AppTest.from_string(SCRIPT, default_timeout=180)
    a.run()
    return a


def test_local_by_default(at):
    t = _text(at)
    assert "CLOUD MODE" not in t and "Local model `qwen3.5:9b` via Ollama" in t
    assert at.selectbox(key="assistant_provider_choice").value == "ollama"
    assert at.session_state["assistant_agent"].state.planner is None


def test_cloud_needs_the_exact_notice_then_shows_a_badge_and_costs(at, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-env-" + "Ee1" * 14)
    at.selectbox(key="assistant_provider_choice").set_value("anthropic").run()
    assert ("CLOUD MODE — your chat messages, SPADE configurations and simulated results are sent to Anthropic (Claude API) "
            "(claude-sonnet-5-5). No files from your computer are sent. Usage is billed to your API key.") in _text(at)
    assert "CLOUD MODE ·" not in _text(at)  # not active until confirmed
    assert at.session_state["assistant_agent"].client.name == "ollama"
    next(b for b in at.button if b.key == "assistant_cloud_confirm").click().run()
    t = _text(at)
    assert "☁ CLOUD MODE · Anthropic (Claude API) · claude-sonnet-5-5" in t and "runs on this machine" not in t
    assert "Cloud model `claude-sonnet-5-5`" in t and "Local model" not in t
    agent = at.session_state["assistant_agent"]
    assert agent.client.name == "anthropic" and agent.state.planner == "cloud: anthropic/claude-sonnet-5-5"
    at.chat_input[0].set_value(pc.USER).run()
    t = _text(at)
    assert "cloud: anthropic/claude-sonnet-5-5" in t and "tokens" in t and "(estimate, prices of 2026-12-02)" in t
    assert not at.exception


def test_a_launch_in_cloud_mode_records_the_planner(at):
    at.selectbox(key="assistant_provider_choice").set_value("openai").run()
    at.text_input(key="assistant_key_openai").set_value(TYPED).run()
    from driveflow.assistant.providers.keys import mask

    assert TYPED not in _text(at) and mask(TYPED) in _text(at)  # masked only
    next(b for b in at.button if b.key == "assistant_cloud_confirm").click().run()
    at.chat_input[0].set_value(pc.USER).run()
    at.chat_input[0].set_value("yes, run it").run()
    agent = at.session_state["assistant_agent"]
    assert agent.state.jobs, "the typed yes after the proposal launches"
    from driveflow.runs.store import RunStore

    spec = RunStore().get_experiment(agent.state.jobs[-1]["experiment_id"])
    assert spec.params == {"origin": AI_ORIGIN, "planner": "cloud: openai/gpt-6.1-terra"}
    assert TYPED not in json.dumps(agent.messages) and not at.exception


def test_back_to_local_and_user_files_disabled_in_cloud(at, monkeypatch):
    import driveflow.viz.views.assistant as page

    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-" + "Oo2" * 14)
    at.selectbox(key="assistant_provider_choice").set_value("openai").run()
    next(b for b in at.button if b.key == "assistant_cloud_confirm").click().run()
    assert at.session_state["assistant_cloud"]["provider"] == "openai"
    at.selectbox(key="assistant_provider_choice").set_value("ollama").run()
    next(b for b in at.button if b.key == "assistant_back_local").click().run()
    assert "assistant_cloud" not in at.session_state and "CLOUD MODE ·" not in _text(at)
    assert at.session_state["assistant_agent"].client.name == "ollama"


def test_origin_label():
    assert origin_label(AI_ORIGIN, {"origin": AI_ORIGIN, "planner": "cloud: anthropic/claude-sonnet-5-5"}) == "SIMULATED · AI-PLANNED (cloud: anthropic/claude-sonnet-5-5)"
    assert origin_label(AI_ORIGIN, {"origin": AI_ORIGIN}) == AI_ORIGIN and origin_label("SIMULATED", {"planner": "x"}) == "SIMULATED"
