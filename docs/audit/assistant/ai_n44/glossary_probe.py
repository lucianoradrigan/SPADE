import json, sys
sys.path.insert(0, "src"); sys.path.insert(0, "experiments")
from driveflow.assistant import glossary
import report_f1_11_benchmark as B
convs = {c["id"]: c for c in json.loads((B.AUDIT / "f1_13_requests.json").read_text())["conversations"]}
out = {}
for cid in sys.argv[1].split(","):
    t = convs[cid]["turns"][0]
    m = glossary.lookup(t)
    out[cid] = [{"id": g.get("id"), "file": g.get("file"), "terms": g.get("terms") or g.get("words") or g.get("matched")} for g in m]
print(json.dumps(out, ensure_ascii=False, indent=1))
