"""Measure criteria R1 to R4 of docs/audit/realistic_values/criteria.md and write evaluation.json next to it.

    PYTHONPATH=src:. python experiments/evaluate_unusual_values.py

R2 reads eval_dc.json and eval_pmsm.json (machines collected after the ranges were committed)."""

from __future__ import annotations

import json
import random
from pathlib import Path

from driveflow import realism as R

HERE = Path(__file__).resolve().parents[1] / "docs" / "audit" / "realistic_values"
SEED, N = 20261229, 5000
REF = R.rules()["reference"]
STOCK = {"dc_motor": {**REF["dc_motor"], "load_torque": 5.0}, "pmsm": dict(REF["pmsm"]), "buck": {**REF["buck"], "i_max": 15.0, "f_sw": 5e4}, "vsc": {**REF["vsc"], "v_dc": 200.0}}
MOTOR_FIELDS = {"dc_motor": ("r_a", "l_a", "psi_e", "j_rotor", "u_n", "supply"), "pmsm": ("r_s", "l_d", "l_q", "psi_p", "j_rotor", "supply")}


def said(plant: str, p: dict) -> list:
    return [{"rule": f.rule, "level": f.level, "value": float(f"{f.value:.4g}"), "usual": list(f.usual)} for f in R.check(plant, p).findings]


def r1() -> dict:
    from driveflow.assistant import examples as X

    rows = [{"case": f"stock {k}", "warnings": said(k, v)} for k, v in STOCK.items()]
    for ex in X.library():
        if ex["kind"] in ("scenario", "diagnosis"):
            for kw in ex.get("scenarios") or [ex["params"]]:
                got = R.from_condition(kw.get("plant_config_id", "dc_perm_ex_v2"), kw)
                if got:
                    rows.append({"case": ex["id"], "warnings": said(*got)})
    return {"cases": len(rows), "with_warning": [r for r in rows if r["warnings"]], "pass": not any(r["warnings"] for r in rows)}


def r2() -> dict:
    out = {}
    for plant, name, keys in (("dc_motor", "eval_dc.json", ("r_a", "l_a", "psi_e", "j_rotor", "u_n", "i_n", "omega_n", "torque_n")),
                              ("pmsm", "eval_pmsm.json", ("p", "r_s", "l_d", "l_q", "psi_p", "j_rotor", "supply"))):
        rows = []
        for m in json.loads((HERE / name).read_text(encoding="utf-8")):
            p = {k: float(m[k]) for k in keys if isinstance(m.get(k), (int, float))}
            rules = [q for q in R.QUANTITIES[plant] if R.quantity(plant, q, p) is not None]
            rows.append({"name": m["name"], "maker": m["maker"], "rules_computed": len(rules), "warnings": said(plant, p)})
        n, bad = len(rows), [r for r in rows if r["warnings"]]
        far = [r for r in bad if any(w["level"] == "unrealistic" for w in r["warnings"])]
        out[plant] = {"machines": n, "makers": len({r["maker"] for r in rows}), "with_warning": bad, "unrealistic": len(far),
                      "pass": n >= 12 and len(bad) <= 0.1 * n and not far, "rows": rows}
    return out


def r3() -> dict:
    rows = [{"plant": pl, "field": k, "factor": f, "noticed": bool(R.check(pl, {**STOCK[pl], k: STOCK[pl][k] * f}))} for pl, ks in MOTOR_FIELDS.items() for k in ks for f in (1e3, 1e-3)]
    share = sum(r["noticed"] for r in rows) / len(rows)
    return {"cases": len(rows), "noticed_pct": 100 * share, "missed": [r for r in rows if not r["noticed"]], "pass": share >= 0.95}


def r4() -> dict:
    out = {}
    for pl, base in STOCK.items():
        rng, flagged, left = random.Random(SEED), 0, 0
        free = [k for k in base if k not in ("i_max", "f_sw", "v_dc")]
        for _ in range(N):
            p = dict(base)
            for k in rng.sample(free, rng.randint(1, min(4, len(free)))):
                p[k] = base[k] * 10 ** rng.uniform(-4, 4)
            if pl == "pmsm":
                p["p"] = max(1, round(p["p"]))
            r = R.check(pl, p)
            flagged += bool(r)
            left += bool(R.check(pl, {**p, **r.suggested}))
        out[pl] = {"combinations": N, "with_warning": flagged, "warning_left_after_accepting": left}
    return {**out, "pass": not any(v["warning_left_after_accepting"] for v in out.values())}


if __name__ == "__main__":
    res = {"R1": r1(), "R2": r2(), "R3": r3(), "R4": r4()}
    (HERE / "evaluation.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print("R1", res["R1"]["pass"], res["R1"]["cases"], "cases")
    for k, v in res["R2"].items():
        print("R2", k, v["pass"], v["machines"], "machines,", v["makers"], "makers;", [(r["name"], r["warnings"]) for r in v["with_warning"]])
    print("R3", res["R3"]["pass"], f"{res['R3']['noticed_pct']:.1f} %", res["R3"]["missed"])
    print("R4", res["R4"])
