"""Computes the example runs of the test bench with the native engine: configs/motor_twin/testbench/examples.json.

    PYTHONPATH=src:. python scripts/build_testbench_examples.py [--check]

Run it after any change in the engine, in ``twin/csrc`` or in the bench configuration. ``--check`` writes nothing."""

from __future__ import annotations

import argparse
import json
import sys

from driveflow.twin.testbench import engine, report, runner

#: name, what to look at, setup, commands after Run as (seconds, name, a, b, c), seconds more after the end
RUNS = [
    ("S5 with braking resistor", "Starts, works and brakes electrically every 20 s. The braking raises the bus and the resistor burns the energy.", {"mode": "s5", "total_s": 120.0, "topology": "one", "seed": 1}, [], 2.0),
    ("Open phase at full load", "Phase b opens after 6 s at 100 N·m. The protection of the C controller opens the output and the motor coasts.", {"mode": "s1", "total_s": 20.0, "topology": "one", "seed": 2}, [(6.0, "fault", engine.FAULTS.index("open_phase"), 1.0, 1)], 3.0),
    ("Current sensor with an offset", "The sensor of phase a drifts 2 % of its range after 8 s. The torque pulsates: look at the map of the motor, Torque pulsation.", {"mode": "s1", "total_s": 20.0, "topology": "one", "seed": 3}, [(8.0, "fault", engine.FAULTS.index("current_offset"), 0.02, 0)], 2.0),
]


def build() -> dict:
    runs = []
    for name, text, setup, extra, after in RUNS:
        s = runner.setup(**setup)
        b = runner.run(s, extra=extra)["bench"]
        r = runner.result(b.run(after), s)
        r.pop("overview")
        runs.append({"name": name, "text": text, **r})
    return {"schema": "spade.motor_twin.testbench_examples/1", "label": "SIMULATED", "runs": runs}


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--check", action="store_true")
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if a.parse_args().check:
        if not report.EXAMPLES.is_file() or report.EXAMPLES.read_text(encoding="utf-8") != text:
            sys.exit("examples.json is not the one of the present engine: run scripts/build_testbench_examples.py")
        return
    report.EXAMPLES.write_text(text, encoding="utf-8", newline="\n")
    print(f"written: {report.EXAMPLES} ({len(text)} bytes)")


if __name__ == "__main__":
    main()
