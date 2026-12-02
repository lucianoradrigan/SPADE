"""C5 (round 2026-12-01): hardware requirements of the assistant, measured. Latency of one benchmark turn (median and
p90 over 10 turns), peak RAM of the model runtime and of SPADE, peak VRAM, against one Ollama server.

    OLLAMA_HOST=127.0.0.1:11434 python experiments/measure_assistant_hardware.py --label gpu --out gpu.json
    OLLAMA_HOST=127.0.0.1:11500 python experiments/measure_assistant_hardware.py --label cpu --out cpu.json --ollama-pid <pid>

The 10 turns are the first turns of the F1.13 configuration conversations c01–c10 (docs/audit/assistant/
f1_13_requests.json), seed 0, with configs/assistant.yaml as it is (pinned model and digest, think, num_predict). A
turn's latency is the wall time of Agent.user_turn, the same call the Assistant page makes. Memory is sampled every
0.5 s: RSS of the Ollama server process tree (--ollama-pid, else every process named ollama) and of this process;
VRAM with nvidia-smi (memory.used, minus the value before the first turn) when nvidia-smi exists. Linux only (/proc).
The answers are not scored here (quality is the benchmarks' job)."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _rss_mb(pid: int) -> float:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def _children(pid: int) -> list[int]:
    """Descendants through /proc/*/stat (readable for every user; /proc/<pid>/task/<pid>/children is not readable for
    another user's process, e.g. the system Ollama service's llama-server runner: first C5 run, 2026-12-01)."""
    kids = []
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                if int((p / "stat").read_text().rsplit(")", 1)[1].split()[1]) == pid:
                    kids.append(int(p.name))
            except (OSError, ValueError, IndexError):
                continue
    return [d for k in kids for d in (k, *_children(k))]


def _ollama_pids(root_pid: int | None) -> list[int]:
    if root_pid:
        return [root_pid, *_children(root_pid)]
    pids = []
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                if (p / "comm").read_text().strip().startswith("ollama"):
                    pids.append(int(p.name))
            except OSError:
                continue
    return pids


def _vram_mb() -> float | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
        return sum(float(x) for x in out.split())
    except Exception:  # noqa: BLE001
        return None


class Sampler(threading.Thread):
    def __init__(self, ollama_pid):
        super().__init__(daemon=True)
        self.ollama_pid, self.stop_flag = ollama_pid, threading.Event()
        self.peak_ollama_mb = self.peak_self_mb = 0.0
        self.vram0 = _vram_mb()
        self.peak_vram_mb = self.vram0

    def run(self):
        while not self.stop_flag.is_set():
            self.peak_ollama_mb = max(self.peak_ollama_mb, sum(_rss_mb(p) for p in _ollama_pids(self.ollama_pid)))
            self.peak_self_mb = max(self.peak_self_mb, _rss_mb(os.getpid()))
            v = _vram_mb()
            if v is not None and self.peak_vram_mb is not None:
                self.peak_vram_mb = max(self.peak_vram_mb, v)
            time.sleep(0.5)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ollama-pid", type=int, default=None)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--timeout", type=float, default=None, help="override the client timeout IN MEMORY only (configs/assistant.yaml is not changed); for slow CPU-only servers")
    ap.add_argument("--skip", nargs="*", default=[], help="request ids already measured in an earlier run")
    args = ap.parse_args(argv)
    from driveflow.assistant.cli import build_agent
    from driveflow.assistant.config import load_config
    from driveflow.assistant.core import llm

    convs = [c for c in json.loads((ROOT / "docs/audit/assistant/f1_13_requests.json").read_text(encoding="utf-8"))["conversations"] if c["kind"] == "configuration"][: args.n]
    cfg = load_config(overrides={"timeout_s": args.timeout} if args.timeout else None)
    info = llm.OllamaClient(cfg).check()
    sampler = Sampler(args.ollama_pid)
    sampler.start()
    rows = []
    for c in convs:
        if c["id"] in args.skip:
            continue
        os.environ["SPADE_WORKSPACE"] = str(Path(args.out).with_suffix("") ) + f"_ws_{c['id']}"
        agent = build_agent(config=cfg)
        t0 = time.perf_counter()
        try:
            res = agent.user_turn(c["turns"][0])
        except llm.RuntimeUnavailable as exc:  # e.g. a model call longer than the client timeout: recorded, not hidden
            rows.append({"id": c["id"], "latency_s": round(time.perf_counter() - t0, 2), "error": str(exc)[:200]})
            print(c["id"], "ERROR", str(exc)[:120], flush=True)
            continue
        dt = time.perf_counter() - t0
        rows.append({"id": c["id"], "latency_s": round(dt, 2), "model_calls": res.model_calls, "tool_calls": res.tool_calls, "tokens": res.tokens, "stopped": res.stopped})
        print(c["id"], f"{dt:.1f} s", res.model_calls, "calls", flush=True)
    sampler.stop_flag.set()
    sampler.join()
    lat = sorted(r["latency_s"] for r in rows if "error" not in r) or [float("nan")]
    p90 = lat[min(len(lat) - 1, int(0.9 * len(lat) + 0.999) - 1)]
    rep = {"label": args.label, "base_url": cfg["base_url"], "model": info["model"], "digest_match": info["digest_match"], "ollama": info["runtime_version"],
           "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"), "timeout_s": cfg["timeout_s"], "errors": sum(1 for r in rows if "error" in r), "machine": f"{platform.system()} {platform.release()} {platform.machine()}",
           "cpu": _cpu_name(), "n_turns": len(rows), "latency_median_s": statistics.median(lat), "latency_p90_s": p90, "latency_max_s": lat[-1],
           "peak_rss_ollama_mb": round(sampler.peak_ollama_mb), "peak_rss_spade_mb": round(sampler.peak_self_mb),
           "vram_before_mb": sampler.vram0, "peak_vram_mb": sampler.peak_vram_mb,
           "peak_vram_added_mb": None if sampler.vram0 is None else round(sampler.peak_vram_mb - sampler.vram0),
           "rows": rows, "command": "python experiments/measure_assistant_hardware.py " + " ".join(sys.argv[1:])}
    Path(args.out).write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "rows"}, indent=1))
    return 0


def _cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip() + f" ({os.cpu_count()} threads)"
    except OSError:
        pass
    return platform.processor()


if __name__ == "__main__":
    sys.exit(main())
