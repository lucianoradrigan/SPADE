"""AI-N61 (v8, A3.4 of 2026-12-14): a run answered without any model call is not marked invalid by the AI-N48 residency check."""

import importlib.util
from pathlib import Path

from driveflow.assistant import hardware

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("f111", ROOT / "experiments" / "report_f1_11_benchmark.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


def run(status, *calls, error=None):
    return {"gpu_residency": {"status": status}, "turns": [{"model_calls": c, **({"error": error} if error else {})} for c in calls]}


def test_a_deterministic_run_is_valid_when_the_model_never_loaded():
    assert not R.is_invalid(run(hardware.INVALID_UNKNOWN, 0))
    assert not R.is_invalid(run(hardware.INVALID_UNKNOWN, 0, 0))


def test_a_run_with_any_model_call_keeps_the_ai_n48_rule():
    assert R.is_invalid(run(hardware.INVALID_UNKNOWN, 0, 2))
    assert R.is_invalid(run(hardware.INVALID_PARTIAL_OFFLOAD, 0))  # the model was loaded partly on the CPU: another run shared the GPU
    assert R.is_invalid(run(hardware.INVALID_CPU, 0))


def test_an_error_or_no_turns_is_not_deterministic():
    assert R.is_invalid(run(hardware.INVALID_UNKNOWN, 0, error="timed out"))
    assert R.is_invalid({"gpu_residency": {"status": hardware.INVALID_UNKNOWN}, "turns": []})
    assert not R.is_invalid(run("valid", 3)) and not R.is_invalid({"turns": []})  # older runs without residency: as before
