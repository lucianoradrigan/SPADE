"""Measurement kit of the C2000: the replay binary, its vectors, the expected values and an empty sheet.

It never loads a board. The person who measures runs the binary, saves the serial text, and
:func:`read_log` turns that text into the evidence the gate reads."""

from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

from driveflow.twin.export.artifact import core_sha256
from driveflow.twin.targets import levels
from driveflow.twin.targets.stage import stage

LIMIT_US, PARITY_LIMIT = 50.0, 1e-5


def create(artifact, out, steps: int = 2000) -> dict:
    out = stage("c2000", artifact, out, steps)
    art = json.loads((out / "artifact.json").read_text(encoding="utf-8"))
    host = subprocess.run(["make", "host"], cwd=out, capture_output=True, text=True)
    cl = Path.home() / "ti" / "ti-cgt-c2000_25.11.1.LTS" / "bin" / "cl2000"
    built = cl.exists() and subprocess.run(["make", "build/replay.out"], cwd=out, capture_output=True, text=True).returncode == 0
    if (out / "build").exists():
        for f in ("replay", "host"):   # the objects are of no use on the bench
            shutil.rmtree(out / "build" / f, ignore_errors=True)
    kit = {"schema": "spade.motor_twin.c2000_kit/1", "artifact_id": art["id"], "params_sha256": art["files"]["params.json"], "profile_sha256": art["profile"]["sha256"], "core_sha256": core_sha256(), "steps": steps,
           "sysclk_hz": 200_000_000, "limit_us": LIMIT_US, "replay_built": built, "host": host.stdout.strip().splitlines()[-1] if host.returncode == 0 else "not executed: " + (host.stderr.strip()[-200:] or "make failed")}
    (out / "kit.json").write_text(json.dumps(kit, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out / "SHEET.md").write_text(sheet(kit, art), encoding="utf-8", newline="\n")
    return {"folder": str(out), **kit}


def sheet(kit: dict, art: dict) -> str:
    c = art["controller"]
    return f"""# C2000 measurement sheet: motor controller core

Prepared by SPADE. **Nothing in this file has been measured on the board.** The result fields are empty. The board replays {kit['steps']:,} simulated control periods from flash: no ADC, no PWM, no motor.

- **Artifact:** `{kit['artifact_id']}` ({c['kind']}, {c['macs']} MAC), build mode {art['build_mode']}.
- **Board:** LAUNCHXL-F28379D, CPU1 at 200 MHz, connected by USB only. **Nothing else connected to it.**
- **Criterion M3:** the worst control step takes at most 50 µs (10,000 cycles), half of the 100 µs period.
- **Parity:** largest duty error ≤ 1e-5 and no different enable word.
- **On the PC:** `{kit['host']}`.
- **`build/replay.out`:** {'built here with cl2000 25.11.1.LTS' if kit['replay_built'] else 'NOT built here: run `make build/replay.out`'}.

## Steps

| # | What | How |
|---|---|---|
| 1 | Disconnect any power stage, motor and shield from the LaunchPad | by hand |
| 2 | Connect the USB cable and find the serial port | `ls /dev/ttyUSB*` (the UART is usually the second one) |
| 3 | Load `build/replay.out` with your usual tool (UniFlash or CCS) | your decision: SPADE has no command for it |
| 4 | Save at least three reports, 115200 8N1 | `stty -F <port> 115200 raw -echo && timeout 12 cat <port> > replay_log.txt` |
| 5 | Repeat step 4 after a reset (button S1) | second file |
| 6 | Turn the text into evidence | `python -m driveflow.twin kit --target c2000 --out <this folder> --log replay_log.txt` |

## Results (to be filled in; empty = not measured)

| Run | Date | Port | max_cycles CTRL | at step | min_cycles | mean_cycles | max_cycles RESIDUAL | max_duty_err_bits | enable_mismatches | Worst time (µs) | M3 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | | | | |
| 2, after reset | | | | | | | | | | | |

`max_cycles / 200` is the time in µs. `max_duty_err_bits` is a float32 in its integer form.

Notes from the bench:

-
"""


def read_log(folder, log, evidence_dir: Path = levels.EVIDENCE) -> dict:
    """Evidence from the serial text of the replay. Refuses the report of another artifact, or a core
    that changed since the kit was made."""
    folder = Path(folder)
    kit = json.loads((folder / "kit.json").read_text(encoding="utf-8"))
    text = Path(log).read_text(encoding="utf-8", errors="replace")
    reports = re.findall(r"SPADE-TWIN-BEGIN artifact=(\S+) steps=(\d+) sysclk=(\d+) mode=(\d+)\s+CTRL max_cycles=(\d+) at=(\d+) min_cycles=(\d+) mean_cycles=(\d+)\s+RESIDUAL max_cycles=(\d+)\s+PARITY max_duty_err_bits=(\d+) enable_mismatches=(\d+)\s+SPADE-TWIN-END", text)
    if not reports:
        raise ValueError("the text has no complete report (from SPADE-TWIN-BEGIN to SPADE-TWIN-END)")
    if {r[0] for r in reports} != {kit["artifact_id"]}:
        raise ValueError(f"the board runs {reports[0][0]}, the kit is {kit['artifact_id']}: the load did not take")
    if kit["core_sha256"] != core_sha256():
        raise ValueError("the C sources changed after this kit was made: make a new one")
    if {int(r[1]) for r in reports} != {kit["steps"]}:
        raise ValueError("the number of steps does not match the kit")
    num = lambda k: max(int(r[k]) for r in reports)
    err = max(struct.unpack("<f", struct.pack("<I", int(r[9])))[0] for r in reports)
    us = 1e6 * num(4) / int(reports[0][2])
    ok = us <= LIMIT_US and err <= PARITY_LIMIT and num(10) == 0
    data = {"summary": f"worst control step {us:.2f} µs, parity {err:.1e}", "label": "MEASURED ON THE BOARD, SIMULATED INPUTS", "reports": len(reports), "max_cycles": num(4), "residual_max_cycles": num(8), "worst_us": us, "max_duty_error": err,
            "enable_mismatches": num(10), "sysclk_hz": int(reports[0][2]), "artifact": kit["artifact_id"], "params_sha256": kit["params_sha256"], "log_file": Path(log).name}
    path = levels.write_evidence("c2000", "Board-measured", ok, data, "python -m driveflow.twin kit --target c2000 --out <kit> --log <text>", evidence_dir)
    return {"pass": ok, "evidence": str(path), **data}
