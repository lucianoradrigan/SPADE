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

AI-N48 (decisions of Luciano, 2026-12-03): with part of the model on the CPU the assistant's answers change (block B
of 2026-12-02: m03 asked for the missing value 0/10 times at 16/33 layers on the GPU, 60/60 with the whole model on
it). So a partial placement gets :data:`PARTIAL_GPU_WARNING`; benchmarks and release gate G5 record ``/api/ps`` for
every run (:func:`residency_verdict`, :class:`ResidencyMonitor`), mark :data:`INVALID_PARTIAL_OFFLOAD` the runs that
did not have the whole model on the GPU, and between blocks wait for the GPU memory to be free again
(:func:`wait_for_vram_release`). Nothing here stops or signals any process: when another program holds the GPU it
waits.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
import urllib.request

#: Measured latency per assistant turn (docs/HARDWARE.md, task C5 of 2026-12-01: Ryzen 5 5600X, RTX 5060 Ti 16 GB,
#: qwen3.5:9b, 10 turns each). tests/assistant/test_a1_hw_timeout.py keeps these numbers and the document in agreement.
MEASURED_TURN_S = {"gpu": {"median": 17.4, "p90": 20.4}, "cpu": {"median": 500.6, "p90": 633.7}}
CPU_ONLY_WARNING = "CPU only: ~8–10 min per turn, assistant not recommended"
DEFAULT_TIMEOUT_GPU_S = 180.0
DEFAULT_TIMEOUT_CPU_S = 900.0
PLACEMENTS = ("gpu", "partial", "cpu", "unknown")
#: AI-N48 (2026-12-03): the exact text doctor and the Assistant page show when the model is only partly on the GPU.
PARTIAL_GPU_WARNING = "Model partially on CPU: assistant quality degrades significantly (AI-N48)"
#: AI-N48 (2026-12-03): how a benchmark or G5 run without the whole model on the GPU is marked (and not counted).
INVALID_PARTIAL_OFFLOAD = "invalid: partial GPU offload"
INVALID_CPU = "invalid: model on the CPU"
INVALID_UNKNOWN = "invalid: GPU residency unknown"
#: AI-N65 (2026-12-15): a conversation that made no model call has nothing whose residency could matter (an engine that
#: answers from rules, fixed texts or reviewed entries); it is neither valid-by-GPU nor invalid.
NOT_APPLICABLE_NO_CALL = "not applicable: no model call"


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
        return (f"{PARTIAL_GPU_WARNING}. Only {info.get('gpu_fraction', 0):.0%} of the model is on the GPU, and turns are also much "
                "slower (another program may be using the GPU memory; docs/HARDWARE.md)")
    return None


# ------------------------------------------------------------------------------------------- AI-N48: GPU residency
def residency_verdict(samples: list[dict] | None, model_calls: int | None = None) -> dict:
    """Whether a run had the whole model on the GPU, from the ``/api/ps`` readings taken during it.

    Readings where the model was not loaded (``unknown``) are ignored. The run is ``valid`` only when at least one
    reading has the model loaded and every such reading is ``gpu``. ``samples`` None means the client is not a local
    Ollama model (a cloud provider or a cassette): ``not applicable``.

    AI-N65: ``model_calls == 0`` (the caller counted the model calls of the run and there were none) with no reading of
    the model loaded gives :data:`NOT_APPLICABLE_NO_CALL`, counted as valid. ``model_calls`` None (not counted, e.g. the
    G5 monitor) keeps the rule of AI-N48 unchanged: no loaded reading is invalid."""
    if samples is None:
        return {"status": "not applicable", "valid": True, "n_readings": 0, "placements": {}, "min_gpu_fraction": None}
    if model_calls == 0 and not any(s.get("placement") in ("gpu", "partial", "cpu") for s in samples):
        return {"status": NOT_APPLICABLE_NO_CALL, "valid": True, "n_readings": len(samples), "placements": {}, "min_gpu_fraction": None}
    counts: dict = {}
    for s in samples:
        k = s.get("placement", "unknown")
        counts[k] = counts.get(k, 0) + 1
    loaded = [s for s in samples if s.get("placement") in ("gpu", "partial", "cpu")]
    fracs = [s["gpu_fraction"] for s in loaded if isinstance(s.get("gpu_fraction"), (int, float))]
    out = {"n_readings": len(samples), "placements": counts, "min_gpu_fraction": min(fracs) if fracs else None}
    if not loaded:
        return {**out, "status": INVALID_UNKNOWN, "valid": False}
    if any(s["placement"] == "partial" for s in loaded):
        return {**out, "status": INVALID_PARTIAL_OFFLOAD, "valid": False}
    if any(s["placement"] == "cpu" for s in loaded):
        return {**out, "status": INVALID_CPU, "valid": False}
    return {**out, "status": "valid", "valid": True}


def gpu_memory() -> dict | None:
    """Used / free / total memory (MiB) of the first NVIDIA GPU, from nvidia-smi; None without nvidia-smi."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        q = subprocess.run([exe, "--query-gpu=memory.used,memory.free,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=15).stdout.strip().splitlines()
        used, free, total = (int(float(x)) for x in q[0].split(","))
    except Exception:  # noqa: BLE001
        return None
    return {"used_mib": used, "free_mib": free, "total_mib": total}


def _post(base_url: str, path: str, body: dict, timeout: float) -> None:
    req = urllib.request.Request(base_url.rstrip("/") + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 -- the configured Ollama URL
        r.read()


def load_model(base_url: str, tag: str, keep_alive: str = "1m", timeout: float = 120.0) -> None:
    """Ask Ollama to load ``tag`` without generating text (POST /api/generate with only the model). Errors ignored."""
    try:
        _post(base_url, "/api/generate", {"model": tag, "keep_alive": keep_alive}, timeout)
    except Exception:  # noqa: BLE001
        pass


def unload_model(base_url: str, tag: str, timeout: float = 60.0) -> None:
    """Ask Ollama to unload ``tag`` (keep_alive 0). Only SPADE's own model; errors ignored."""
    try:
        _post(base_url, "/api/generate", {"model": tag, "keep_alive": 0}, timeout)
    except Exception:  # noqa: BLE001
        pass


def need_mib_for(info: dict | None, margin_mib: float = 512.0) -> float | None:
    """The GPU memory the whole model needs, from an ``/api/ps`` reading (``size``, bytes) plus a margin; None if unknown."""
    size = (info or {}).get("size")
    return size / 2**20 + margin_mib if isinstance(size, (int, float)) and size > 0 else None


def wait_for_vram_release(base_url: str, tag: str, need_mib: float | None = None, *, max_wait_s: float = 3600.0,
                          poll_s: float = 10.0, log=None, _sleep=time.sleep, _now=time.monotonic, _mem=None, _query=None,
                          _unload=None) -> dict:
    """Between benchmark blocks (AI-N48): unload SPADE's model, then wait until Ollama no longer lists it AND the GPU
    has at least ``need_mib`` free (see :func:`need_mib_for`), so that the next block can load the whole model on the
    GPU. An empty ``/api/ps`` is not enough: the memory is released a little later, and another program may hold it.

    Never stops or signals any process: if another program keeps the memory, this waits up to ``max_wait_s`` and
    returns ``ok`` False with the reason. Without nvidia-smi only the ``/api/ps`` part is checked."""
    mem_fn, query = _mem or gpu_memory, _query or query_placement
    t0 = _now()
    (_unload or unload_model)(base_url, tag)
    n = 0
    while True:
        n += 1
        info, mem = query(base_url, tag), mem_fn()
        unloaded = info.get("placement") == "unknown"
        enough = mem is None or need_mib is None or mem["free_mib"] >= need_mib
        if unloaded and enough:
            return {"ok": True, "waited_s": round(_now() - t0, 1), "need_mib": need_mib, "gpu": mem, "n_polls": n}
        why = "SPADE's model is still loaded" if not unloaded else f"{mem['free_mib']} MiB free on the GPU, {need_mib:.0f} MiB needed (another program holds it)"
        if _now() - t0 >= max_wait_s:
            return {"ok": False, "waited_s": round(_now() - t0, 1), "need_mib": need_mib, "gpu": mem, "n_polls": n, "reason": why}
        if log and n % 6 == 1:
            log(f"waiting for the GPU memory: {why}")
        _sleep(poll_s)


def ensure_whole_model_on_gpu(base_url: str, tag: str, *, max_wait_s: float = 4 * 3600.0, poll_s: float = 60.0,
                              keep_alive: str = "15m", log=None, _sleep=time.sleep, _now=time.monotonic, _query=None,
                              _load=None, _wait=None) -> dict:
    """Before a gate that judges the assistant (G5, AI-N48): load the model and check that Ollama put all of it on the
    GPU. If not, unload it, wait for the GPU memory (:func:`wait_for_vram_release`) and try again, until
    ``max_wait_s``. It only waits: another program holding the GPU is never stopped."""
    query, load, wait = _query or query_placement, _load or load_model, _wait or wait_for_vram_release
    t0, attempts = _now(), []
    while True:
        load(base_url, tag, keep_alive=keep_alive)
        info = query(base_url, tag)
        attempts.append({"t_s": round(_now() - t0, 1), "placement": info.get("placement"), "gpu_fraction": info.get("gpu_fraction")})
        if info.get("placement") == "gpu":
            return {"ok": True, "waited_s": round(_now() - t0, 1), "attempts": attempts, "placement": info}
        if _now() - t0 >= max_wait_s:
            return {"ok": False, "waited_s": round(_now() - t0, 1), "attempts": attempts, "placement": info,
                    "reason": f"after {max_wait_s:.0f} s the model still loads as {placement_label(info)}"}
        if log:
            log(f"the model loaded as {placement_label(info)}; waiting for the GPU memory (other programs are not stopped)")
        remaining = max(poll_s, max_wait_s - (_now() - t0))
        wait(base_url, tag, need_mib_for(info), max_wait_s=remaining, poll_s=poll_s, log=log)
        _sleep(poll_s if info.get("placement") == "unknown" else 0)


class ResidencyMonitor:
    """Reads ``/api/ps`` every ``poll_s`` seconds in a background thread while a gate runs (G5), so that a load of the
    model partly on the CPU at any moment is seen. A context manager; :meth:`verdict` afterwards."""

    def __init__(self, base_url: str, tag: str, poll_s: float = 5.0, _query=None):
        self.base_url, self.tag, self.poll_s = base_url, tag, poll_s
        self._query = _query or query_placement
        self.samples: list[dict] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            info = self._query(self.base_url, self.tag)
            self.samples.append({"t_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 **{k: info.get(k) for k in ("placement", "gpu_fraction", "size", "size_vram")}})
            self._stop.wait(self.poll_s)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=30)
        return False

    def verdict(self) -> dict:
        return residency_verdict(self.samples)
