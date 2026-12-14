"""B7 (PLAN_V040): the engine switch. The default stays agent (D4)."""

import pytest

from driveflow.assistant import cli
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import Agent
from driveflow.assistant.pipeline.engine import PipelineAgent

EMPTY = {"format": 1, "exchanges": []}


def test_the_default_engine_is_agent():
    assert load_config().get("engine") == "agent"
    a = cli.build_agent(client=llm.ReplayClient(EMPTY, strict=False))
    assert type(a) is Agent


def test_pipeline_is_selected_by_the_switch_and_keeps_the_same_tools_and_guards():
    c = llm.ReplayClient(EMPTY, strict=False)
    a, p = cli.build_agent(client=c), cli.build_agent(client=llm.ReplayClient(EMPTY, strict=False), engine="pipeline")
    assert isinstance(p, PipelineAgent) and set(p.tools) == set(a.tools) and p.guards == a.guards
    with pytest.raises(ValueError):
        cli.build_agent(client=c, engine="other")


def test_the_cli_runs_the_pipeline(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))
    out = []
    agent = cli.run(["Simulate the stock DC motor with PI at 110 rad/s for 0.2 s."], out=out.append,
                    client=llm.ReplayClient(EMPTY, strict=False), engine="pipeline")
    assert isinstance(agent, PipelineAgent) and agent.state.proposal is not None and not agent.state.jobs
