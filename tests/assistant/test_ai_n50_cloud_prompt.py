"""AI-N50 (decision of Luciano, 2026-12-03): in cloud mode the system prompt no longer says "running on a local model".

Only that phrase changes, and only in cloud mode. The local-mode prompt must stay byte for byte what it was when the
decision was taken (prompts/system_v1.md at dev a6d9a85, SHA-256 below). No test calls a cloud provider."""

import hashlib

import pytest

from driveflow.assistant import cli
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
from driveflow.assistant.providers import OllamaProvider, ReplayProvider

#: sha256 of prompts/system_v1.md. 2026-12-03 (dev a6d9a85): 246d5810…; 2026-12-07 AI-N55 (theory, "how SPADE works"): e514d4da…; AI-N55 v2 (missing values, decision 4): b87fd9d9…;
#: 2026-12-14 AI-N55 v8 change 2 (Luciano's D4: explain first in 3-5 sentences from the tools, sources last, two style examples): now
LOCAL_PROMPT_SHA256 = "ec9ca40f6d95ca0c745a7432b70ae132ec765f9db0aecc44eef6d90cc153eaf0"


class FakeCloud:
    is_cloud = True
    name = "anthropic"

    def model_id(self):
        return "anthropic/claude-haiku-5-5"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("client", [None, "ollama", "replay"])
def test_the_local_prompt_is_byte_for_byte_unchanged(client):
    c = {"ollama": lambda: OllamaProvider(load_config()), "replay": lambda: ReplayProvider({"format": llm.CASSETTE_FORMAT, "exchanges": []}),
         None: lambda: None}[client]()
    assert _sha(cli.system_prompt(c)) == LOCAL_PROMPT_SHA256
    assert cli.PROMPT_PATH.read_bytes() == cli.system_prompt(c).encode("utf-8")


def test_the_agent_built_for_the_local_model_gets_the_unchanged_prompt():
    a = cli.build_agent(client=OllamaProvider(load_config()), config=load_config())
    assert _sha(a.messages[0]["content"]) == LOCAL_PROMPT_SHA256


def test_in_cloud_mode_only_the_local_phrase_changes():
    local, cloud = cli.system_prompt(), cli.system_prompt(FakeCloud())
    assert cli.LOCAL_PHRASE in local and local.count(cli.LOCAL_PHRASE) == 1
    assert cli.LOCAL_PHRASE not in cloud and "local model" not in cloud
    variant = cli.cloud_phrase("anthropic/claude-haiku-5-5")
    assert variant in cloud and "anthropic/claude-haiku-5-5" in variant and "do not stay on the user's computer" in variant
    assert cloud.replace(variant, cli.LOCAL_PHRASE) == local  # nothing else differs


def test_the_agent_built_for_a_cloud_provider_gets_the_cloud_variant():
    a = cli.build_agent(client=FakeCloud(), config=load_config())
    assert a.messages[0]["content"] == cli.system_prompt(FakeCloud()) and "running on a cloud model (anthropic/claude-haiku-5-5)" in a.messages[0]["content"]


def test_the_real_cloud_providers_are_cloud():
    from driveflow.assistant.providers import cloud

    for cls in (cloud.AnthropicProvider, cloud.OpenAIProvider, cloud.GeminiProvider, cloud.OpenAICompatibleProvider):
        assert cls.is_cloud is True
    assert OllamaProvider.is_cloud is False and ReplayProvider.is_cloud is False
