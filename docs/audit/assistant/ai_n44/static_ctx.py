import hashlib, json, sys
sys.path.insert(0, "src")
from driveflow.assistant.cli import build_agent
from driveflow.assistant.config import load_config
from driveflow.assistant.core import llm
class Fake:
    def chat(self, *a, **k): raise RuntimeError
    def model_id(self): return "x@y"
a = build_agent(client=Fake(), config=load_config())
sysp = a.messages[0]["content"] if a.messages else ""
tools = [t.schema() for t in a.tools.values()]
out = {"system_prompt": sysp, "tools": tools, "guards": a.guards, "limits": a.limits}
json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False, sort_keys=True)
print("sys", hashlib.sha256(sysp.encode()).hexdigest()[:12], "tools", hashlib.sha256(json.dumps(tools, sort_keys=True).encode()).hexdigest()[:12], len(tools))
