"""AI-N48 driver (round 2026-12-02, block B; outside git, copied into the evidence). Run from a worktree:
    PYTHONPATH=src:. OLLAMA_HOST=127.0.0.1:11600 python n48_driver.py OUT.json SEEDS MODE [NUM_GPU]
MODE: warm (the model stays loaded between conversations) or cold (unloaded with keep_alive=0 before each one).
NUM_GPU: optional experiment (H1): send options.num_gpu=N on every chat call (partial offload); default: not sent.
Runs case m03 of F1.13 with the worktree's own code (run_conversation of experiments/report_f1_11_benchmark.py)."""
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, "experiments"); sys.path.insert(0, "src")
import report_f1_11_benchmark as B
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm

out, seeds, mode = Path(sys.argv[1]), [int(s) for s in sys.argv[2].split(",")], sys.argv[3]
num_gpu = int(sys.argv[4]) if len(sys.argv) > 4 else None
cfg = load_config()
base, tag = cfg["base_url"].rstrip("/"), cfg["model"]["tag"]

def get(path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return json.loads(r.read())

def post(path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read() or b"{}")

def unload():
    post("/api/generate", {"model": tag, "keep_alive": 0})
    for _ in range(60):
        if not get("/api/ps").get("models"):
            return
        time.sleep(0.5)

def gpu():
    q = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip()
    apps = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
    used, free = (int(x) for x in q.split(","))
    return {"used_mib": used, "free_mib": free, "compute_apps": [a for a in apps.splitlines() if a]}

if num_gpu is not None:  # experiment only: the default client never sends num_gpu
    _chat = llm.OllamaClient.chat
    def _patched(self, messages, tools, *, seed=None, think=None):
        orig = self._request
        def req(path, payload=None, timeout=None):
            if path == "/api/chat" and payload:
                payload["options"]["num_gpu"] = num_gpu
            return orig(path, payload, timeout)
        self._request = req
        try:
            return _chat(self, messages, tools, seed=seed, think=think)
        finally:
            self._request = orig
    llm.OllamaClient.chat = _patched

conv = next(c for c in json.loads((B.AUDIT / "f1_13_requests.json").read_text())["conversations"] if c["id"] == "m03")
raw = {"case": "m03", "mode": mode, "num_gpu": num_gpu, "seeds": seeds, "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
       "options_sent": {"temperature": cfg.get("temperature"), "seed": "per run", "num_ctx": cfg.get("context_tokens"), "num_predict": cfg.get("num_predict"), "think": cfg.get("think")},
       "version": get("/api/version").get("version"), "gpu_before": gpu(), "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "runs": []}
for seed in seeds:
    if mode == "cold":
        unload()
    r = B.run_conversation(conv, seed, cfg)
    ps = get("/api/ps").get("models") or []
    m = next((x for x in ps if x.get("name") == tag), {})
    r["ps_after"] = {"size": m.get("size"), "size_vram": m.get("size_vram"), "context_length": m.get("context_length")}
    r["gpu_after"] = gpu()
    raw["runs"].append(r)
    print(raw["commit"], mode, "seed", seed, "proposal", r["first_proposal"] is not None, "vram", m.get("size_vram") == m.get("size"), flush=True)
    out.write_text(json.dumps(raw, indent=1, ensure_ascii=False, default=str) + "\n")
raw["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
out.write_text(json.dumps(raw, indent=1, ensure_ascii=False, default=str) + "\n")
