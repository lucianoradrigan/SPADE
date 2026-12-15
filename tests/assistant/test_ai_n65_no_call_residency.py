"""AI-N65 (2026-12-15): a conversation without any model call is "not applicable" for AI-N48, not invalid."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from driveflow.assistant import hardware

ROOT = Path(__file__).resolve().parents[2]
GPU = {"placement": "gpu", "gpu_fraction": 1.0}
PART = {"placement": "partial", "gpu_fraction": 0.48}
UNK = {"placement": "unknown"}


def _bench():
    spec = importlib.util.spec_from_file_location("report_f1_11_benchmark_n65", ROOT / "experiments/report_f1_11_benchmark.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_no_model_call_and_no_reading_is_not_applicable_and_counts():
    v = hardware.residency_verdict([], model_calls=0)
    assert v["status"] == hardware.NOT_APPLICABLE_NO_CALL == "not applicable: no model call" and v["valid"] is True
    assert hardware.residency_verdict([UNK], model_calls=0)["valid"] is True


def test_the_rule_of_ai_n48_is_unchanged_otherwise():
    assert hardware.residency_verdict([])["status"] == hardware.INVALID_UNKNOWN          # calls not counted (G5 monitor)
    assert hardware.residency_verdict([], model_calls=2)["status"] == hardware.INVALID_UNKNOWN  # calls made, never seen loaded
    assert hardware.residency_verdict([GPU, PART], model_calls=0)["status"] == hardware.INVALID_PARTIAL_OFFLOAD  # a loaded reading still judges
    assert hardware.residency_verdict([UNK, GPU], model_calls=3)["status"] == "valid"


def test_the_benchmark_counts_the_calls_of_a_conversation():
    B = _bench()
    assert B.model_calls_of([{"model_calls": 0}, {"model_calls": 0}]) == 0
    assert B.model_calls_of([{"model_calls": 1}, {"skipped": "no proposal pending at RUN"}]) == 1
    assert B.model_calls_of([{"model_calls": 0}, {"error": "timed out"}]) is None  # a failed turn: not counted
    ok = {"id": "x", "seed": 0, "gpu_residency": hardware.residency_verdict([], model_calls=0)}
    assert not B.is_invalid(ok)
