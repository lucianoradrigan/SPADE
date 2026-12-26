"""C3 and D3: the ESP32-S3 binary in QEMU against the C core on the PC. **Emulated firmware: no latency.**

    python -m experiments.motor_twin.mt9_pil <staged esp32s3 folder>

The image is pinned by digest and runs without network."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.export.artifact import core_sha256
from driveflow.twin.targets import levels
from experiments.motor_twin import common

CMD = "python -m experiments.motor_twin.mt9_pil <staged esp32s3 folder>"
IMAGE = "espressif/idf@sha256:a9231d0697ab8f7517cc072e93b7c83e04907bfbfba80b6440d7dbbf90665cf2"


def docker(folder: Path, command: str, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "run", "--rm", "--network", "none", "--cpus", "4", "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-v", f"{folder}:/project", "-w", "/project", IMAGE,
                           "bash", "-c", f". $IDF_PATH/export.sh >/dev/null 2>&1; {command}"], capture_output=True, text=True, timeout=timeout)


def sizes(text: str) -> dict:
    m = re.search(r"spade_twin_esp32s3\.bin binary size (0x[0-9a-f]+) bytes", text)  # not the bootloader's line
    return {"bin_bytes": int(m.group(1), 16) if m else None}


def main(folder: str) -> dict:
    folder = Path(folder).resolve()
    v = np.load(folder / "vectors.npz")
    meas, refs, expected = v["meas"], v["refs"], v["expected"]
    raw = np.empty(len(meas), dtype=np.dtype([("m", cbridge.MEAS), ("ref", "<f4")]))
    raw["m"], raw["ref"] = meas, refs
    raw.tofile(folder / "vectors.bin")
    d = np.load(folder / "windows.npz")
    d["windows"].astype("<f4").tofile(folder / "windows.bin")
    b = docker(folder, "idf.py build 2>&1", 900)
    warnings = [ln for ln in b.stdout.splitlines() if "warning:" in ln and ("spade_core" in ln or "/main/" in ln)]
    levels.write_evidence("esp32s3", "Cross-compiled", b.returncode == 0, {"summary": f"ESP-IDF v5.5.5 builds the image, {sizes(b.stdout)['bin_bytes']} bytes", "image": IMAGE, "warnings": warnings}, CMD)
    if b.returncode:
        sys.exit(f"the build failed:\n{b.stdout[-3000:]}")
    r = docker(folder, "python3 qemu_pil.py vectors.bin outputs.bin windows.bin verdicts.bin", 300)
    if r.returncode:
        sys.exit(f"QEMU run failed ({r.returncode}):\n{r.stdout[-2000:]}{r.stderr[-1000:]}")
    info = ast.literal_eval(r.stdout.strip().splitlines()[-1])
    out = np.fromfile(folder / "outputs.bin", dtype=cbridge.OUT)
    ab = lambda o: np.stack([(2 * o["duty_a"].astype(float) - o["duty_b"] - o["duty_c"]) / 3, (o["duty_b"].astype(float) - o["duty_c"]) / np.sqrt(3)], -1)
    err = np.linalg.norm(ab(out) - ab(expected), axis=1) * np.sqrt(3)          # per unit of V_dc/sqrt(3)
    same = int((out["enable"] != expected["enable"]).sum())
    c3 = bool(err.max() <= 1e-5 and same == 0)
    ver = np.fromfile(folder / "verdicts.bin", dtype=np.dtype([("score", "<f4"), ("thresholds", "<f4"), ("network", "<u4")]))
    want = d["answers"].reshape(-1, 2).astype(float)
    d3 = {"value": float(np.abs(ver["score"] - want[:, 0]).max()), "backup_relative": float((np.abs(ver["thresholds"] - want[:, 1]) / np.abs(want[:, 1])).max()), "limit": 1e-5, "windows": len(ver), "episodes": len(d["windows"]), "scored": int((ver["score"] >= 0).sum()),
          "from_network": int(ver["network"].sum()), "different_alarms": int(((ver["score"] > 1) != (want[:, 0] > 1)).sum()), "alarms": int((want[:, 0] > 1).sum())}
    d3["pass"] = bool(d3["value"] <= 1e-5 and d3["different_alarms"] == 0 and len(ver) == len(want))
    ok = c3 and d3["pass"]
    art = json.loads((folder / "artifact.json").read_text(encoding="utf-8"))
    data = {"C3": {"value": err.max(), "limit": 1e-5, "pass": c3, "enable_mismatches": same, "steps": len(out)}, "D3": d3, "firmware": info, "artifact": art["id"], "artifact_files": art["files"], "core_sha256": core_sha256(),
            "image": IMAGE, "compiler_warnings_in_our_code": warnings, **sizes(b.stdout), "target": "esp32s3", "pass": ok}
    body = f"""**Emulated firmware (QEMU).** QEMU does not reproduce the timing of the chip: no latency is reported.

| ID | Measured | Limit | Result |
|---|---|---|---|
| C3 | {err.max():.1e} per unit of V_dc/√3, worst of {len(out):,} control periods (start-up, load step, speed reversal); {same} different enable words | 1e-5 | {common.verdict(c3)} |
| D3 | detector: score error {d3['value']:.1e} against the C detector on the PC, {d3['different_alarms']} different alarms, in {d3['windows']:,} windows of {d3['episodes']} simulated machines ({d3['scored']} scored, {d3['from_network']} by the network, {d3['alarms']} alarms) | 1e-5; 0 | {common.verdict(d3['pass'])} |

- The binary is the one a board would get: application image of {data['bin_bytes']:,} bytes, built in `{IMAGE}` with {len(warnings)} compiler warnings in SPADE's code, without network.
- The vectors go in and the answers come out through UART0, while the 1 ms and the 100 ms tasks run. The 1 ms task had run {info['status_after']['reference_runs']:,} times and the 100 ms task {info['status_after']['detector_runs']:,} times at the end.
- **Not executed on a board.** The pins of the link to the C2000 are not assigned."""
    levels.write_evidence("esp32s3", "Emulated", ok, {"summary": f"C3 in QEMU: {err.max():.1e} per unit; D3, detector: {d3['value']:.1e}; no latency", "C3": float(err.max()), "D3": d3["value"], "limit": 1e-5, "steps": len(out), "artifact": art["id"], "params_sha256": art["files"]["params.json"]}, CMD)
    common.write("mt9_pil_esp32s3", "MT9 — emulated processor-in-the-loop, ESP32-S3", data, body, CMD)
    return {"C3": float(err.max()), "D3": d3["value"], "bin_bytes": data["bin_bytes"], "warnings": warnings}


if __name__ == "__main__":
    main(sys.argv[1])
