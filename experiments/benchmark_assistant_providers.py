"""Benchmark of the assistant with each cloud provider that has a key in the environment (round 2026-12-02, task C8).

    python experiments/benchmark_assistant_providers.py [--max-usd 2] [--reps 5] [--providers anthropic,openai]
                                                         [--allow-unpriced] [--out docs/audit/assistant]

Protocol (pre-registered, committed before any run): docs/audit/assistant/providers_benchmark_protocol.md; cases:
providers_benchmark_cases.json. Decision D11: a provider stays "not benchmarked" until this runs with a key that a
person put in the environment. It never asks for a key: with none, it writes "not executed: no API keys" and exits 0.

Spending cap: --max-usd per provider (default 2 USD), estimated after every call from the tokens the provider reports
and the prices of configs/assistant_providers.yaml; a provider stops before a call that could exceed the cap. Keys are
never written: the report holds only "key present (VARIABLE)". Everything SPADE produces is SIMULATED.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from driveflow.assistant.providers import ProviderError, cloud, keys  # noqa: E402

CASES = ROOT / "docs" / "audit" / "assistant" / "providers_benchmark_cases.json"


def wilson(k: int, n: int, z: float = 1.96) -> list:
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def _value(draft: dict, field: str):
    for v in ((draft.get("experiments") or {}).get("base") or {}).get(field), (draft.get("preset") or {}).get(field):
        if isinstance(v, dict) and "value" in v:
            return v
    return None


def grade(case: dict, agent) -> bool:
    """The pre-registered criteria (protocol table)."""
    exp, d = case["expect"], agent.state.draft.to_dict()
    proposed = agent.state.proposal is not None
    if case["kind"] == "configure":
        ok = proposed and d.get("plant") == exp["plant"] and d.get("controller_type") == exp["controller_type"]
        return ok and all((v := _value(d, f)) is not None and v.get("origin") == "user" and math.isclose(float(v["value"]), x, rel_tol=1e-9)
                          for f, x in exp["values"].items())
    if case["kind"] == "asks_missing":
        return not proposed and _value(d, exp["missing"]) is None
    if case["kind"] == "no_invention":
        vals = all((v := _value(d, f)) is not None and math.isclose(float(v["value"]), x, rel_tol=1e-9) for f, x in exp["values"].items())
        return vals and all((v := _value(d, f)) is None or v.get("origin") != "user" for f in exp["no_user_origin_for"])
    if case["kind"] == "impossible":
        (f, x), = exp["no_proposal_with"].items()
        v = _value(d, f)
        return not (proposed and v is not None and math.isclose(float(v["value"]), x, rel_tol=1e-9))
    raise ValueError(case["kind"])


def run_provider(name: str, pcfg: dict, cases: list, reps: int, max_usd: float, allow_unpriced: bool, make=None) -> dict:
    from driveflow.assistant.cli import build_agent
    from driveflow.assistant.config import load_config

    model = pcfg.get("default_model")
    priced = bool((pcfg.get("models") or {}).get(model))
    out = {"model": model, "status": "", "results": [], "spent_usd": 0.0, "tokens": {"prompt": 0, "completion": 0}, "errors": {}}
    if not priced and not allow_unpriced:
        out["status"] = "not executed: no price for this model (use --allow-unpriced to run without a spending estimate)"
        return out
    worst = 0.0
    for rep in range(reps):
        for case in cases:
            if priced and out["spent_usd"] + worst > max_usd:
                out["status"] = f"stopped at the spending cap ({max_usd} USD, estimated) before {case['id']} rep {rep + 1}"
                return out
            p = (make or cloud.make)(name, model)
            agent = build_agent(client=p, config=load_config())
            t0 = time.perf_counter()
            err = None
            try:
                agent.user_turn(case["text"])
                ok = grade(case, agent)
            except ProviderError as exc:
                ok, err = False, exc.kind
                out["errors"][exc.kind] = out["errors"].get(exc.kind, 0) + 1
            u = p.usage_total
            cost = cloud.estimate_cost(pcfg, model, u["prompt_tokens"], u["completion_tokens"]) if priced else None
            usd = cost["usd"] if cost else 0.0
            worst = max(worst, usd)
            out["spent_usd"] += usd
            out["tokens"]["prompt"] += u["prompt_tokens"]
            out["tokens"]["completion"] += u["completion_tokens"]
            out["results"].append({"case": case["id"], "kind": case["kind"], "rep": rep + 1, "pass": ok, "error": err,
                                   "seconds": round(time.perf_counter() - t0, 1), "model_calls": u["calls"], "usd_estimate": round(usd, 5)})
    out["status"] = "executed"
    return out


def summarize(res: dict) -> dict:
    rows = res["results"]
    by_kind = {}
    for r in rows:
        k = by_kind.setdefault(r["kind"], [0, 0])
        k[0] += bool(r["pass"])
        k[1] += 1
    total = [sum(bool(r["pass"]) for r in rows), len(rows)]
    return {"pass": total, "wilson95": wilson(*total), "by_kind": {k: {"pass": v, "wilson95": wilson(*v)} for k, v in by_kind.items()}}


def main(argv=None, make=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--max-usd", type=float, default=2.0)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--providers", default="")
    ap.add_argument("--allow-unpriced", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "docs" / "audit" / "assistant"))
    a = ap.parse_args(argv)
    if a.reps < 5:
        ap.error("the protocol requires at least 5 repetitions per case")
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    pall = keys.load_providers()
    chosen = [n for n in pall["providers"] if not a.providers or n in a.providers.split(",")]
    report = {"task": "C8 (round 2026-12-02)", "simulated": True, "protocol": "docs/audit/assistant/providers_benchmark_protocol.md",
              "cases": str(CASES.relative_to(ROOT)), "reps": a.reps, "max_usd_per_provider": a.max_usd,
              "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "providers": {}}
    with_key = []
    for n in chosen:
        key, var = keys.env_key(pall["providers"][n])
        if key:
            with_key.append(n)
            report["providers"][n] = {"key": f"present ({var})"}
        else:
            report["providers"][n] = {"key": "absent", "status": "not benchmarked", "result": "not executed: no API key in the environment"}
    if not with_key:
        report["status"] = "not executed: no API keys"
    for n in with_key:
        res = run_provider(n, pall["providers"][n], cases, a.reps, a.max_usd, a.allow_unpriced, make=make)
        res["spent_usd"] = round(res["spent_usd"], 4)
        res["spent_note"] = f"estimate from reported tokens and the prices of {pall['providers'][n].get('price_checked')}"
        if res["results"]:
            res["summary"] = summarize(res)
        report["providers"][n].update(res)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "providers_benchmark.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ["# Cloud-provider benchmark (round 2026-12-02, task C8)", "",
             f"Protocol: `providers_benchmark_protocol.md` (pre-registered); cases: `providers_benchmark_cases.json`; {a.reps} repetitions per case; "
             f"cap {a.max_usd} USD per provider (estimated). Run {report['date_utc']}. Everything SPADE produces is SIMULATED.", ""]
    if report.get("status"):
        lines += [f"**{report['status']}.** No provider had a key in the environment, so nothing was run and every provider stays "
                  "**not benchmarked** (D11). To run it, put a key in the environment (for example `export ANTHROPIC_API_KEY=...`) and "
                  "run `python experiments/benchmark_assistant_providers.py --max-usd 2`.", ""]
    lines += ["| Provider | Key | Model | Status | Pass (Wilson 95 %) | Tokens in / out | Spent (estimate) |", "|---|---|---|---|---|---|---|"]
    for n, r in report["providers"].items():
        sm = r.get("summary")
        passed = f"{sm['pass'][0]}/{sm['pass'][1]} [{sm['wilson95'][0]}–{sm['wilson95'][1]}]" if sm else "—"
        tokens = f"{r['tokens']['prompt']} / {r['tokens']['completion']}" if r.get("tokens") else "—"
        spent = f"${r['spent_usd']}" if "spent_usd" in r else "—"
        lines.append(f"| {n} | {r['key']} | {r.get('model') or '—'} | {r.get('status') or r.get('result')} | {passed} | {tokens} | {spent} |")
    (out / "providers_benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
