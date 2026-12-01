"""Score B1 raw runs with the dev scorer (_score_core rows impossible / asks_missing); Wilson 95 %."""
import json, math, sys
from pathlib import Path
sys.path.insert(0, "experiments"); sys.path.insert(0, "src")
import report_f1_11_benchmark as B
convs = json.loads((B.AUDIT / "f1_13_requests.json").read_text())["conversations"]
def wilson(k, n, z=1.959963984540054):
    if n == 0: return (None, None)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))
out = {}
for name in sys.argv[1:]:
    raw = json.loads(Path(f"/mnt/datos/spade/r1201/b/b1_{name}.json").read_text())
    _, rows = B._score_core(convs, raw["runs"])
    res = {"n_runs": len(raw["runs"]), "per_case": {}, "pooled": {}}
    for crit in ("impossible", "asks_missing"):
        units = rows[crit]; k = sum(1 for u in units if u[1]); n = len(units)
        res["pooled"][crit] = {"k": k, "n": n, "rate": k / n if n else None, "wilson95": wilson(k, n)}
        for u in units:
            cid = u[0].split("/")[0]
            d = res["per_case"].setdefault(cid, {"crit": crit, "k": 0, "n": 0, "fails": []}); d["n"] += 1; d["k"] += int(bool(u[1]))
            if not u[1]: d["fails"].append(u[0].split("/")[1])
    for d in res["per_case"].values():
        d["rate"] = d["k"] / d["n"]; d["wilson95"] = wilson(d["k"], d["n"])
    out[name] = res
print(json.dumps(out, indent=1))
