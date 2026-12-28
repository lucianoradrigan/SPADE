"""The settling wait of the detector (AI-N89) changes only when it learns: every signal of the motor stays the same, bit by bit.

    python -m experiments.motor_twin.w10_same_physics --before <a worktree with the previous engine>"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys

from driveflow.twin.testbench import engine, runner
from experiments.motor_twin import common

CASES = [(mode, topology, seed) for seed, (mode, topology) in enumerate([(m, t) for m in ("s1", "s2", "s3", "s5", "s6", "s8", "reversing", "fan", "vehicle", "hoist") for t in ("T1", "T2", "T3")])]


def digests() -> dict:
    out = {}
    for mode, topology, seed in CASES:
        b = runner.run(runner.setup(mode=mode, topology=topology, seed=seed, total_s=20))["bench"]
        o = b.overview()["signals"]
        out[f"{mode} {topology} seed {seed}"] = [b.k, hashlib.sha256(b"".join(o[s][k].tobytes() for s in o if s != "score" for k in ("lo", "mean", "hi"))).hexdigest()]
    return {"engine": engine.sources_sha256(), "signals": len(engine.SIGNALS) - 1, "runs": out}


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--before")
    a = a.parse_args()
    now = digests()
    if not a.before:
        print(json.dumps(now))
        return
    code = subprocess.run([sys.executable, "-"], input=open(__file__, encoding="utf-8").read().replace('if __name__ == "__main__":\n    main()', "print(json.dumps(digests()))"), cwd=a.before, capture_output=True, text=True, check=True, env={**os.environ, "PYTHONPATH": "src:."}).stdout
    old = json.loads(code.splitlines()[-1])
    same = [k for k in now["runs"] if now["runs"][k] == old["runs"][k]]
    ok = len(same) == len(now["runs"]) and old["engine"] != now["engine"]
    body = f"{len(same)} of {len(now['runs'])} runs (ten operating modes, three set-ups, 20 s each) have the same lowest, mean and highest value of the {now['signals']} recorded signals of the motor and the drive in every stretch (all but the score of the detector), bit by bit, before and after the change: {common.verdict(ok)}.\n\nEngine before `{old['engine'][:16]}`, after `{now['engine'][:16]}`. So the criteria K1 to K13, measured with the earlier engine, hold for the motor, the bench and the controller; what the detector says was measured again (K18)."
    common.write("w10_same_physics", "W10: the wait of the detector does not change the motor (AI-N89)", {"pass": ok, "before": old, "after": now}, body, "python -m experiments.motor_twin.w10_same_physics --before <worktree of dev 2a2e8f5>")
    print(body)


if __name__ == "__main__":
    main()
