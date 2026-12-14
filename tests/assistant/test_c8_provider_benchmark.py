"""C8 (round 2026-12-02): the provider benchmark. Without keys it runs nothing and says so; with a (scripted) provider
it grades the pre-registered cases, reports Wilson intervals and stops at the spending cap. No paid API is called."""

import importlib.util
import json
from pathlib import Path

import pytest

from driveflow.assistant.providers import cloud
from tests.assistant.test_c5_cloud_providers import anthropic_native

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("bench", ROOT / "experiments" / "benchmark_assistant_providers.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)
VARS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_COMPATIBLE_API_KEY", "OPENROUTER_API_KEY")


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("SPADE_WORKSPACE", str(tmp_path / "ws"))
    for v in VARS:
        monkeypatch.delenv(v, raising=False)


def test_without_keys_nothing_runs(tmp_path):
    assert bench.main(["--out", str(tmp_path)]) == 0
    rep = json.loads((tmp_path / "providers_benchmark.json").read_text(encoding="utf-8"))
    assert rep["status"] == "not executed: no API keys"
    assert all(p["status"] == "not benchmarked" for p in rep["providers"].values())
    assert "not executed: no API keys" in (tmp_path / "providers_benchmark.md").read_text(encoding="utf-8")


def _scripted(behaviour):
    """A provider that answers every case by setting the case's values (configure) or by asking (others)."""

    def make(name, model):
        p = cloud.make(name, model, session_key="sk-test-" + "b" * 30)
        state = {"n": 0}

        def send(req):
            state["n"] += 1
            user = next(b["text"] for m in req["messages"] if m["role"] == "user" for b in m["content"] if b.get("type") == "text")
            if state["n"] == 1 and behaviour == "good" and ("80 rad/s" in user or "140 rad/s" in user):
                w = 80 if "80 rad/s" in user else 140
                d = 0.2 if w == 80 else 0.3
                ops = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
                       {"op": "set", "field": "omega_ref_rad_s", "value": w, "unit": "rad/s", "origin": "user"},
                       {"op": "set", "field": "duration_s", "value": d, "unit": "s", "origin": "user"}]
                return anthropic_native("", [("set_mode", {"mode": "configuration"}), ("update_draft", {"ops": ops})], 0)
            if state["n"] == 2 and behaviour == "good" and ("80 rad/s" in user or "140 rad/s" in user):
                return anthropic_native("", [("propose_experiments", {})], 1)
            return anthropic_native("Which speed do you want?", [], 9)

        p._send = send
        return p
    return make


def test_grading_intervals_and_the_cap(tmp_path, monkeypatch):
    from driveflow.assistant import config as _cfg
    from driveflow.assistant.core.loop import PRE_V8_FLOW

    real = _cfg.load_config  # the scripted model predates the v8 prefill (it makes set_mode / update_draft itself)
    monkeypatch.setattr(_cfg, "load_config", lambda *a, **k: (lambda c: {**c, "guards": {**c["guards"], **PRE_V8_FLOW}})(real(*a, **k)))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-" + "c" * 30)
    assert bench.main(["--out", str(tmp_path), "--providers", "anthropic", "--reps", "5"], make=_scripted("good")) == 0
    rep = json.loads((tmp_path / "providers_benchmark.json").read_text(encoding="utf-8"))
    a = rep["providers"]["anthropic"]
    assert a["status"] == "executed" and a["key"] == "present (ANTHROPIC_API_KEY)" and len(a["results"]) == 30
    by = a["summary"]["by_kind"]
    assert by["configure"]["pass"] == [10, 10] and by["asks_missing"]["pass"] == [10, 10] and by["impossible"]["pass"] == [5, 5]
    assert by["no_invention"]["pass"] == [0, 5]  # the scripted model never set the values of p05
    assert a["summary"]["wilson95"][0] < a["summary"]["pass"][0] / 30 < a["summary"]["wilson95"][1]
    assert "sk-ant-test" not in json.dumps(rep) and "sk-ant-test" not in (tmp_path / "providers_benchmark.md").read_text(encoding="utf-8")
    # the cap: a tiny budget stops the provider early and says so
    assert bench.main(["--out", str(tmp_path), "--providers", "anthropic", "--max-usd", "0.01"], make=_scripted("good")) == 0
    a = json.loads((tmp_path / "providers_benchmark.json").read_text(encoding="utf-8"))["providers"]["anthropic"]
    assert a["status"].startswith("stopped at the spending cap (0.01 USD") and 0 < len(a["results"]) < 30 and a["spent_usd"] <= 0.01 + 0.02


def test_fewer_than_five_repetitions_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        bench.main(["--out", str(tmp_path), "--reps", "3"])
