"""AI-N48 mitigation (decisions of Luciano, 2026-12-03).

Round 2026-12-02 block B found that with the model only partly on the GPU the assistant's answers change: case m03
asked for the missing value 0/10 times at 16/33 layers on the GPU, and 60/60 with the whole model on it. So:

- benchmarks (experiments/report_f1_11_benchmark.py) record every ``/api/ps`` reading of each run, mark the runs
  without the whole model on the GPU "invalid: partial GPU offload" and leave them out of the score;
- between seed blocks they unload the model and wait until the GPU memory is free again;
- release gate G5 loads the model first, waits until it is entirely on the GPU, reads ``/api/ps`` every 5 s while it
  runs, and fails when any reading was not entirely on the GPU;
- ``spade doctor`` and the Assistant page say "Model partially on CPU: assistant quality degrades significantly (AI-N48)";
- nothing stops or signals another process: when the GPU is busy, SPADE waits.

No test talks to a real Ollama or a real GPU."""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from driveflow import doctor
from driveflow.assistant import hardware
from driveflow.assistant.config import load_config

ROOT = Path(__file__).resolve().parents[2]
PS_GPU = json.loads((ROOT / "tests/assistant/cassettes/ollama_ps/gpu.json").read_text(encoding="utf-8"))
TAG = "qwen3.5:9b"
GPU = {"placement": "gpu", "gpu_fraction": 1.0, "size": 9 * 2**30, "size_vram": 9 * 2**30}
PART = {"placement": "partial", "gpu_fraction": 0.48, "size": 9 * 2**30, "size_vram": int(4.3 * 2**30)}
CPU = {"placement": "cpu", "gpu_fraction": 0.0, "size": 9 * 2**30, "size_vram": 0}
UNK = {"placement": "unknown", "gpu_fraction": None, "size": None, "size_vram": None}


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_the_exact_warning_text_decided_on_2026_12_03():
    assert hardware.PARTIAL_GPU_WARNING == "Model partially on CPU: assistant quality degrades significantly (AI-N48)"
    assert hardware.INVALID_PARTIAL_OFFLOAD == "invalid: partial GPU offload"


@pytest.mark.parametrize("samples,status,valid", [
    ([UNK, GPU, GPU], "valid", True),                                    # not loaded before the first call, then GPU
    ([UNK, GPU, PART, GPU], "invalid: partial GPU offload", False),       # one partial reading is enough
    ([GPU, CPU], "invalid: model on the CPU", False),
    ([UNK, UNK], "invalid: GPU residency unknown", False),               # never seen loaded: cannot be judged valid
    ([], "invalid: GPU residency unknown", False),
    (None, "not applicable", True),                                      # cloud provider or cassette
])
def test_residency_verdict(samples, status, valid):
    v = hardware.residency_verdict(samples)
    assert v["status"] == status and v["valid"] is valid
    if samples and PART in samples:
        assert v["min_gpu_fraction"] == 0.48


def test_the_client_logs_every_placement_reading(monkeypatch):
    from driveflow.assistant.core import llm

    answers = iter([hardware.placement_from_ps({"models": []}, TAG), hardware.placement_from_ps(PS_GPU, TAG)])
    monkeypatch.setattr(hardware, "query_placement", lambda base, tag, timeout=5.0: next(answers))
    c = llm.OllamaClient(load_config())
    c.refresh_placement()
    c.refresh_placement()
    assert [x["placement"] for x in c.placement_log] == ["unknown", "gpu"]
    assert hardware.residency_verdict(c.placement_log)["status"] == "valid"


# --- waiting for the GPU memory (never stopping anything) -------------------------------------------------------
class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_wait_for_vram_release_waits_until_the_model_is_gone_and_the_memory_is_free():
    clock, unloaded = Clock(), []
    placements = iter([GPU, UNK, UNK, UNK])
    free = iter([2000, 3000, 12000])  # MiB: memory released a little after /api/ps is empty
    r = hardware.wait_for_vram_release("http://x", TAG, need_mib=10000, poll_s=10, _sleep=clock.sleep, _now=clock.now,
                                       _query=lambda b, t: next(placements), _mem=lambda: {"free_mib": next(free), "used_mib": 0, "total_mib": 16000},
                                       _unload=lambda b, t: unloaded.append(t))
    assert r["ok"] and r["n_polls"] == 3 and r["waited_s"] == 20.0 and unloaded == [TAG]


def test_wait_for_vram_release_gives_up_without_stopping_the_program_that_holds_the_gpu():
    clock = Clock()
    r = hardware.wait_for_vram_release("http://x", TAG, need_mib=10000, max_wait_s=60, poll_s=10, _sleep=clock.sleep, _now=clock.now,
                                       _query=lambda b, t: UNK, _mem=lambda: {"free_mib": 4000, "used_mib": 12000, "total_mib": 16000},
                                       _unload=lambda b, t: None)
    assert not r["ok"] and "another program holds it" in r["reason"] and r["waited_s"] >= 60


def test_without_nvidia_smi_only_the_model_unload_is_waited_for():
    clock = Clock()
    r = hardware.wait_for_vram_release("http://x", TAG, need_mib=10000, _sleep=clock.sleep, _now=clock.now,
                                       _query=lambda b, t: UNK, _mem=lambda: None, _unload=lambda b, t: None)
    assert r["ok"] and r["gpu"] is None


def test_ensure_whole_model_on_gpu_retries_until_the_gpu_is_free():
    clock, waits = Clock(), []
    placements = iter([PART, PART, GPU])
    r = hardware.ensure_whole_model_on_gpu("http://x", TAG, poll_s=60, _sleep=clock.sleep, _now=clock.now,
                                           _query=lambda b, t: next(placements), _load=lambda b, t, keep_alive: None,
                                           _wait=lambda b, t, need, **kw: waits.append(need) or {"ok": True})
    assert r["ok"] and [a["placement"] for a in r["attempts"]] == ["partial", "partial", "gpu"]
    assert len(waits) == 2 and waits[0] == pytest.approx(9 * 1024 + 512)


def test_ensure_whole_model_on_gpu_reports_after_its_limit():
    clock = Clock()

    def wait(b, t, need, **kw):
        clock.t += 600
        return {"ok": False}

    r = hardware.ensure_whole_model_on_gpu("http://x", TAG, max_wait_s=1800, poll_s=60, _sleep=clock.sleep, _now=clock.now,
                                           _query=lambda b, t: PART, _load=lambda b, t, keep_alive: None, _wait=wait)
    assert not r["ok"] and "partly on the CPU" in r["reason"]


def test_no_process_is_ever_stopped():
    """SPADE never kills, signals or stops another process to free the GPU (decision of 2026-12-03)."""
    src = (ROOT / "src/driveflow/assistant/hardware.py").read_text(encoding="utf-8")
    gates = (ROOT / "scripts/release_gates.py").read_text(encoding="utf-8")
    g5 = gates[gates.index("def g5("):gates.index("def _g5_run(")]
    for text in (src, g5):
        assert not re.search(r"\bos\.kill|\bkillpg|\bpkill\b|\bkillall\b|send_signal|\.terminate\(|\.kill\(", text)


def test_resident_monitor_collects_readings():
    seq = iter([UNK, GPU, PART, GPU] + [GPU] * 1000)
    with hardware.ResidencyMonitor("http://x", TAG, poll_s=0.01, _query=lambda b, t: next(seq)) as mon:
        import time
        time.sleep(0.2)
    assert len(mon.samples) >= 4 and mon.verdict()["status"] == "invalid: partial GPU offload"


# --- the benchmark ---------------------------------------------------------------------------------------------
def test_the_benchmark_leaves_invalid_runs_out_of_the_score():
    B = _load("experiments/report_f1_11_benchmark.py", "report_f1_11_benchmark_n48")
    ok = {"id": "x", "seed": 0, "turns": [], "first_proposal": None, "n_launches": 0, "n_confirmations": 0, "audit_trace": [], "user_texts": [],
          "gpu_residency": hardware.residency_verdict([GPU])}
    bad = {**ok, "seed": 1, "gpu_residency": hardware.residency_verdict([GPU, PART])}
    old = {k: v for k, v in ok.items() if k != "gpu_residency"} | {"seed": 2}  # recorded before 2026-12-03
    assert not B.is_invalid(ok) and B.is_invalid(bad) and not B.is_invalid(old)
    sc = B.score([{"id": "x", "kind": "explain", "turns": ["hi"]}], [ok, bad, old])
    assert sc["invalid_runs"] == [{"run": "x/s1", "status": "invalid: partial GPU offload", "min_gpu_fraction": 0.48}]
    assert sorted(sc["per_seed"]) == [0, 2]


def test_the_benchmark_records_residency_and_waits_between_blocks():
    src = (ROOT / "experiments/report_f1_11_benchmark.py").read_text(encoding="utf-8")
    assert '"gpu_residency": {**hardware.residency_verdict(log, model_calls_of(turns)), "readings": log}' in src  # AI-N65
    assert "hardware.wait_for_vram_release(" in src and '"vram_waits"' in src
    assert 'if not is_invalid(r)}' in src  # --resume runs the invalid conversations again


# --- G5 ----------------------------------------------------------------------------------------------------------
@pytest.fixture
def gates(tmp_path):
    G = _load("scripts/release_gates.py", "release_gates_n48")

    class A:
        work = tmp_path
        g5_gpu_wait_s = 10
        browser_python = sys.executable
    return G, A


def _fake_monitor(samples):
    class M:
        def __init__(self, *a, **k):
            self.samples = samples

        def __enter__(self):
            return self

        def __exit__(self, *e):
            return False

        def verdict(self):
            return hardware.residency_verdict(self.samples)
    return M


@pytest.mark.parametrize("samples,status,needle", [
    ([UNK, GPU, GPU], "pass", "model on the GPU in all 2 readings"),
    ([GPU, PART, GPU], "fail", "invalid: partial GPU offload"),
])
def test_g5_fails_when_the_model_was_not_entirely_on_the_gpu(gates, monkeypatch, samples, status, needle):
    G, A = gates
    monkeypatch.setattr(hardware, "ensure_whole_model_on_gpu", lambda *a, **k: {"ok": True, "waited_s": 0, "attempts": [{"placement": "gpu"}]})
    monkeypatch.setattr(hardware, "ResidencyMonitor", _fake_monitor(samples))
    monkeypatch.setattr(G, "_g5_run", lambda args, cmd: G.gate("G5", "pass", "pytest", "LLM tests: 9 passed; browser turn: messages=3 after 20 s"))
    r = G.g5(A)
    assert r["status"] == status and needle in r["summary"]
    assert json.loads((A.work / "g5_residency.json").read_text())["verdict"]["status"] == hardware.residency_verdict(samples)["status"]


def test_g5_does_not_run_when_the_gpu_never_frees(gates, monkeypatch):
    G, A = gates
    monkeypatch.setattr(hardware, "ensure_whole_model_on_gpu", lambda *a, **k: {"ok": False, "reason": "after 10 s the model still loads as partly on the CPU (48% on the GPU)"})
    monkeypatch.setattr(G, "_g5_run", lambda args, cmd: pytest.fail("G5 must not run"))
    r = G.g5(A)
    assert r["status"] == "fail" and r["summary"].startswith("invalid: partial GPU offload")


# --- doctor and the page ---------------------------------------------------------------------------------------
def _partial_ps():
    d = json.loads(json.dumps(PS_GPU))
    d["models"][0]["size_vram"] = d["models"][0]["size"] // 2
    return d


def test_doctor_says_the_ai_n48_warning(monkeypatch):
    monkeypatch.setattr(hardware, "query_placement", lambda base, tag, timeout=5.0: hardware.placement_from_ps(_partial_ps(), TAG))
    c = doctor.check_placement("http://127.0.0.1:9", TAG, load_config(), load=False)
    assert c.status == "WARN" and c.detail.startswith(hardware.PARTIAL_GPU_WARNING)
    assert "never stops them" in c.action and "do not rely on the assistant" in c.action


def test_the_page_shows_the_ai_n48_warning_as_an_error():
    from driveflow.assistant.core import llm
    from driveflow.viz.views import assistant as page

    client = llm.OllamaClient(load_config())
    client.placement = hardware.placement_from_ps(_partial_ps(), TAG)
    warn, _ = page.placement_notice(client)
    assert warn.startswith(hardware.PARTIAL_GPU_WARNING)
    src = (ROOT / "src/driveflow/viz/views/assistant.py").read_text(encoding="utf-8")
    assert '== "partial":\n                st.error(warn)' in src
