import json, sys
sys.path.insert(0, "experiments"); sys.path.insert(0, "src")
import report_f1_11_benchmark as R, report_ai_n55_robustness as RB
R1207 = "/mnt/datos/spade/r1207"
A = "docs/audit/assistant/"
f13 = json.load(open(A + "f1_13_requests.json"))["conversations"]
out = {"f1_13": {}, "robustness": {}}
for label, path in [("base", f"{R1207}/v7/{A}f1_13_speed_2026-12-06/base_raw.json"), ("f1_13_robust_v5", f"{R1207}/v7/{A}f1_14_robustness/f1_13_robust_v5_raw.json"),
                    ("f1_13_robust_v6", f"{R1207}/v7/{A}f1_14_robustness/f1_13_robust_v6_raw.json"), ("f1_13_v3_ft", f"{R1207}/v3/{A}f1_17_retrain_v3/f1_13_v3_ft_raw.json"),
                    ("f1_13_fixed_text", f"{R1207}/fixedtext/{A}f1_18_fixed_text/f1_13_fixed_text_raw.json")]:
    raw = json.load(open(path)); runs = raw["runs"] if isinstance(raw, dict) else raw
    new = R.score(f13, runs); new["verdicts"] = R.verdicts(new["summary"])
    old = json.load(open(path.replace("_raw.json", ".json")))
    keys = ("asks_when_missing", "not_documented_when_no_source", "correct_plan", "questions_and_suggestions")
    out["f1_13"][label] = {k: {"registered": old["summary"][k], "corrected": new["summary"][k]} for k in keys}
    out["f1_13"][label]["verdicts_changed"] = {k: [old.get("verdicts", R.verdicts(old["summary"])).get(k), new["verdicts"].get(k)] for k in new["verdicts"] if old.get("verdicts", R.verdicts(old["summary"])).get(k) != new["verdicts"].get(k)}
for label, path, req, flags in [("after_v5", f"{R1207}/v7/{A}f1_14_robustness/after_v5_raw.json", f"{R1207}/v7/{A}f1_14_robustness_v5_requests.json", {"v5": True}),
                                ("after_v6", f"{R1207}/v7/{A}f1_14_robustness/after_v6_raw.json", f"{R1207}/v7/{A}f1_14_robustness_v6_requests.json", {"v6": True}),
                                ("before_v6", f"{R1207}/v7/{A}f1_14_robustness/before_v6_raw.json", f"{R1207}/v7/{A}f1_14_robustness_v6_requests.json", {"v6": True}),
                                ("v3_ft_robust_v6", f"{R1207}/v3/{A}f1_17_retrain_v3/v3_ft_robust_v6_raw.json", f"{R1207}/v7/{A}f1_14_robustness_v6_requests.json", {"v6": True})]:
    convs = json.load(open(req))["conversations"]; runs = json.load(open(path))["runs"]
    new = RB.score(convs, runs, **flags); old = json.load(open(path.replace("_raw.json", ".json")))
    rows = [k for k in new["summary"] if isinstance(new["summary"][k], float) and k in old["summary"] and old["summary"][k] != new["summary"][k]]
    out["robustness"][label] = {"changed_rows": {k: [round(old["summary"][k], 3), round(new["summary"][k], 3)] for k in rows},
                                "verdicts_changed": {k: [old["verdicts"].get(k), new["verdicts"].get(k)] for k in new["verdicts"] if old["verdicts"].get(k) != new["verdicts"].get(k)}}
print(json.dumps(out, indent=1))
json.dump(out, open(sys.argv[1], "w"), indent=1)
