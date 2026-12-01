"""AI-N44 B2: dump the EXACT payload of every model call of the first user turn (system prompt, tool schemas, messages
with the tool results, options, think), for given cases and seed, at the worktree's commit. Run from a worktree:
    PYTHONPATH=src:. python b2_dump.py OUT.json CASES SEED"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, "experiments"); sys.path.insert(0, "src")
import report_f1_11_benchmark as B
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
out, cases, seed = Path(sys.argv[1]), sys.argv[2].split(","), int(sys.argv[3])
calls = []
orig = llm.OllamaClient._request
def rec(self, path, payload=None, *a, **k):
    data = orig(self, path, payload, *a, **k)
    if path == "/api/chat":
        calls.append({"payload": json.loads(json.dumps(payload)), "reply_message": data.get("message")})
    return data
llm.OllamaClient._request = rec
convs = {c["id"]: c for c in json.loads((B.AUDIT / "f1_13_requests.json").read_text())["conversations"]}
cfg = load_config()
res = {}
for cid in cases:
    calls.clear()
    c = dict(convs[cid]); c["turns"] = c["turns"][:1]; c.pop("fallback", None)  # first user turn only
    r = B.run_conversation(c, seed, cfg)
    res[cid] = {"calls": list(calls), "first_text": r["turns"][0].get("text"), "cards": [x.get("title") for x in r["turns"][0].get("cards", [])]}
    print(cid, len(calls), "calls", flush=True)
out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
