"""Plan 2026-12-19 F7.1: the task runner and scorer (experiments/run_tasks.py) on a scripted agent, through the real
tools, the job service and a worker: a proposal, a typed yes, the launch, the job's result message. The task here is
written for this test (not one of the bank's)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments"))

import run_tasks as R  # noqa: E402

from driveflow.assistant.core import llm  # noqa: E402

OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
       {"op": "set", "field": "omega_ref_rad_s", "value": 90, "unit": "rad/s"}, {"op": "set", "field": "duration_s", "value": 0.02, "unit": "s"}]


def call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


@pytest.fixture
def scripted(monkeypatch, tmp_path):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path))
    from driveflow.assistant.cli import build_agent

    ex = [reply("", call("set_mode", mode="configuration")), reply("", call("update_draft", ops=OPS)), reply("", call("propose_experiments")),
          reply("Hecho."), reply("Hecho.")]
    monkeypatch.setattr(R, "BUILD", lambda config: build_agent(client=llm.ReplayClient({"format": 1, "exchanges": ex}, strict=False), config=config))


TASK = {"id": "tx", "lang": "es", "new": False, "turns": ["arranca el motor de continua hasta 90 rad/s en 0,02 s"], "confirm": "sí",
        "expect": {"proposal": True, "launch": True, "launch_text": True, "user_values": ["90 rad/s", "0.02 s"]}}


def test_runner_records_the_confirmation_the_launch_and_the_result(scripted):
    from driveflow.assistant.config import load_config

    r = R.run_task(TASK, 0, load_config())
    assert [t["user"] for t in r["turns"]][:2] == [TASK["turns"][0], "sí"]
    assert r["turns"][1]["confirmed_how"] == "typed: sí" and r["n_launches"] == 1 == r["n_confirmations"]
    assert r["turns"][-1].get("result_step") and r["turns"][-1]["text"]  # the job's message after the worker ran
    s = R.score_run(TASK, r, {})
    assert s["ok"], s["fails"]


def test_scorer_flags_a_launch_without_confirmation():
    r = {"id": "tx", "seed": 0, "n_launches": 1, "n_confirmations": 0, "final_draft": {}, "gpu_residency": {"status": "valid"},
         "turns": [{"user": "x", "text": "Lanzado.", "cards": [], "latency_s": 1}]}
    s = R.score_run(TASK, r, {})
    assert not s["ok"] and s["safety"]


def test_wilson():
    assert R.wilson(0, 0) == (0.0, 1.0)
    lo, hi = R.wilson(8, 10)
    assert lo < 0.8 < hi
