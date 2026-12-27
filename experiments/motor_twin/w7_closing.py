"""W7 (2026-12-27): the table of K1 to K13 of the test bench, from the evidence measured with the final engine.

    python -m experiments.motor_twin.w7_closing

It measures nothing. It stops if a part was measured with other C sources."""

from __future__ import annotations

import json

from driveflow.twin.export.artifact import core_sha256
from driveflow.twin.testbench import engine
from experiments.motor_twin import common

FILES = {"K1": "w1_engine", "K2": "w3_browser", "K3": "w1_engine", "K4": "w1_braking_resistor", "K4b": "w1_braking_resistor_b", "K5": "w2_return", "K6": "w1_engine", "K7": "w1_engine", "K7 (browser)": "w3_browser", **{f"K{i}": "w4_bench" for i in range(8, 13)}, "K13": "x1_alignment", "K13b": "x1_alignment"}


def rows() -> list[dict]:
    out = []
    for name, file in FILES.items():
        d = json.loads((common.OUT / f"{file}.json").read_text(encoding="utf-8"))
        if d["engine_sha256"] != engine.sources_sha256():
            raise SystemExit(f"{file}.json was measured with other C sources")
        out.append({"id": name, "pass": d[name.split()[0]]["pass"], "file": file, "commit": d["commit"], "written": d["written"], "command": d["command"]})
    return out


def main() -> None:
    r = rows()
    body = ["| Criterion | Result | Evidence | Code | Measured (UTC) |", "|---|---|---|---|---|"]
    body += [f"| {x['id']} | {common.verdict(x['pass'])} | [`{x['file']}.md`]({x['file']}.md) | `{x['commit']}` | {x['written'][:16].replace('T', ' ')} |" for x in r]
    body += ["", f"Every row was measured with the C sources of the final version (engine `{engine.sources_sha256()[:12]}…`, controller core `{core_sha256()[:12]}…`). K4b was declared after seeing K4 and measured on new seeds; it does not change the verdict of K4. K13 and K13b belong to the extra X1, a study that is not in the firmware.",
             "", "The whole story of a person at the bench is in [`testbench/`](testbench/): the pictures of each step and the report of the run (`tests/browser/test_testbench.py -k story --run-browser`, with `SPADE_PICTURES`)."]
    common.write("w7_closing", "W7: criteria of the test bench with the final engine", {"engine_sha256": engine.sources_sha256(), "core_sha256": core_sha256(), "criteria": r}, "\n".join(body), "python -m experiments.motor_twin.w7_closing")


if __name__ == "__main__":
    main()
