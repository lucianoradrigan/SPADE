"""AI-N44 B1 driver (outside git). Run from a worktree with PYTHONPATH=src:. :
    python b1_driver.py OUT.json CASES SEEDS
Imports run_conversation from THAT worktree's experiments/report_f1_11_benchmark.py, so the code under test is the
worktree's. Waits while the release-gate G5 runs (no shared Ollama). Resumable."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, "experiments"); sys.path.insert(0, "src")
import report_f1_11_benchmark as B
from driveflow.assistant.config import load_config
from driveflow.assistant.core.llm import OllamaClient
out, cases, seeds = Path(sys.argv[1]), sys.argv[2].split(","), [int(s) for s in sys.argv[3].split(",")]
GATES_LOG = Path("/mnt/datos/spade/r1201/a3/gates.log")
def g5_running():
    t = GATES_LOG.read_text() if GATES_LOG.exists() else ""
    return "G5 ..." in t and not any(f"G5 {s}" in t for s in ("pass", "fail", "manual"))
convs = {c["id"]: c for c in json.loads((B.AUDIT / "f1_13_requests.json").read_text())["conversations"]}
cfg = load_config()
raw = json.loads(out.read_text()) if out.exists() else {"cases": cases, "seeds": seeds, "model": cfg["model"], "think": cfg.get("think"),
      "ollama": OllamaClient(cfg).check()["runtime_version"], "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "runs": [], "waits_s": 0.0}
done = {(r["id"], r["seed"]) for r in raw["runs"]}
for seed in seeds:
    for cid in cases:
        if (cid, seed) in done:
            continue
        t0 = time.time()
        while g5_running():
            time.sleep(20)
        raw["waits_s"] += time.time() - t0
        r = B.run_conversation(convs[cid], seed, cfg)
        raw["runs"].append(r)
        print(cid, "seed", seed, "proposal", r["first_proposal"] is not None, "lat", [round(t.get("latency_s", 0), 1) for t in r["turns"]], flush=True)
        out.write_text(json.dumps(raw, indent=1, ensure_ascii=False, default=str) + "\n")
raw["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
out.write_text(json.dumps(raw, indent=1, ensure_ascii=False, default=str) + "\n")
print("DONE")
