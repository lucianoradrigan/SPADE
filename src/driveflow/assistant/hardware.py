"""Where the assistant's model runs (GPU or CPU) and the per-call timeout that follows (round 2026-12-02, task A1).

Decisions of Luciano, 2026-12-02:

- D1: the client timeout per model call depends on the hardware: ``timeout_s`` (180 s) when the model is entirely on
  the GPU, ``timeout_s_cpu`` (900 s) otherwise. When the placement cannot be known (Ollama does not say, or the model
  is not loaded yet), 900 s, shown as "unknown".
- D2: without a GPU, ``spade doctor`` and the Assistant page warn :data:`CPU_ONLY_WARNING`, with the time per turn
  measured in docs/HARDWARE.md.

The placement is read from what Ollama reports (``GET /api/ps``: ``size`` and ``size_vram`` of each loaded model),
never guessed from the machine: ``size_vram == size`` → ``gpu``; ``size_vram == 0`` → ``cpu``; in between →
``partial`` (part of the model on the CPU, so turns are slow and the CPU timeout applies); model not loaded, an
error, or fields missing → ``unknown``. Standard library only.
"""

from __future__ import annotations

import json
import urllib.request

#: Measured latency per assistant turn (docs/HARDWARE.md, task C5 of 2026-12-01: Ryzen 5 5600X, RTX 5060 Ti 16 GB,
#: qwen3.5:9b, 10 turns each). tests/assistant/test_a1_hw_timeout.py keeps these numbers and the document in agreement.
MEASURED_TURN_S = {"gpu": {"median": 17.4, "p90": 20.4}, "cpu": {"median": 500.6, "p90": 633.7}}
CPU_ONLY_WARNING = "CPU only: ~8–10 min per turn, assistant not recommended"
DEFAULT_TIMEOUT_GPU_S = 180.0
DEFAULT_TIMEOUT_CPU_S = 900.0
PLACEMENTS = ("gpu", "partial", "cpu", "unknown")


def cpu_only_detail() -> str:
    """The D2 warning with the measured times (minutes) and where they come from."""
    m = MEASURED_TURN_S["cpu"]
    return (f"{CPU_ONLY_WARNING} (measured on a 6-core desktop CPU: median {m['median'] / 60:.1f} min, p90 {m['p90'] / 60:.1f} min "
            "per turn; docs/HARDWARE.md)")


def placement_from_ps(ps: dict | None, tag: str | None) -> dict:
    """Read the placement of model ``tag`` from an ``/api/ps`` answer. Never raises."""
    out = {"placement": "unknown", "size": None, "size_vram": None, "gpu_fraction": None, "reason": ""}
    models = (ps or {}).get("models") if isinstance(ps, dict) else None
    if not isinstance(models, list):
        out["reason"] = "Ollama did not report its loaded models"
        return out
    found = next((m for m in models if isinstance(m, dict) and tag in (m.get("name"), m.get("model"))), None)
    if found is None:
        out["reason"] = f"model {tag} is not loaded yet (Ollama loads it on the first question)"
        return out
    size, vram = found.get("size"), found.get("size_vram")
    if not isinstance(size, (int, float)) or not isinstance(vram, (int, float)) or size <= 0:
        out["reason"] = "Ollama did not report size / size_vram for the model"
        return out
    frac = max(0.0, min(1.0, vram / size))
    out.update(size=int(size), size_vram=int(vram), gpu_fraction=round(frac, 3))
    if vram >= size:
        out["placement"], out["reason"] = "gpu", "the whole model is on the GPU"
    elif vram <= 0:
        out["placement"], out["reason"] = "cpu", "the model runs on the CPU (no GPU memory used)"
    else:
        out["placement"], out["reason"] = "partial", f"only {frac:.0%} of the model is on the GPU, the rest runs on the CPU"
    return out


def timeout_for(placement: str, config: dict | None = None) -> float:
    """D1: the GPU timeout only when the whole model is on the GPU; the CPU timeout otherwise (cpu, partial, unknown)."""
    cfg = config or {}
    if placement == "gpu":
        return float(cfg.get("timeout_s", DEFAULT_TIMEOUT_GPU_S))
    return float(cfg.get("timeout_s_cpu", DEFAULT_TIMEOUT_CPU_S))


def query_placement(base_url: str, tag: str | None, timeout: float = 5.0) -> dict:
    """``GET {base_url}/api/ps`` and :func:`placement_from_ps`. Any failure is ``unknown`` (never raises)."""
    try:
        with urllib.request.urlopen(base_url.rstrip("/") + "/api/ps", timeout=timeout) as r:  # noqa: S310 -- the configured Ollama URL
            ps = json.loads(r.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 -- unknown, never an error
        return {**placement_from_ps(None, tag), "reason": f"cannot ask Ollama where the model runs ({type(exc).__name__})"}
    return placement_from_ps(ps, tag)


def placement_label(info: dict) -> str:
    p = info.get("placement", "unknown")
    if p == "gpu":
        return "GPU"
    if p == "cpu":
        return "CPU only"
    if p == "partial":
        return f"partly on the CPU ({info.get('gpu_fraction', 0):.0%} on the GPU)"
    return "unknown"


def warning_for(info: dict) -> str | None:
    """The text the page and doctor show for a placement (None when the model is entirely on the GPU)."""
    p = info.get("placement", "unknown")
    if p == "cpu":
        return cpu_only_detail()
    if p == "partial":
        return (f"The model is only partly on the GPU ({info.get('gpu_fraction', 0):.0%}): turns are much slower than on a GPU "
                "(another program may be using the GPU memory; docs/HARDWARE.md)")
    return None
