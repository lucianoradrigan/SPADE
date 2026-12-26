"""MT8: stages the three board projects of an artifact, builds what this machine can build, and writes
the evidence files the support levels are computed from.

    python -m experiments.motor_twin.mt8_targets <artifact folder> [--skip-esp32]

No board is connected, flashed or energized: the scripts have no command for it."""

from __future__ import annotations

import concurrent.futures as cf
import ctypes
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.export.artifact import load
from driveflow.twin.targets import levels
from driveflow.twin.targets.stage import stage
from experiments.motor_twin import common, mt9_pil

HEAVY = common.HEAVY / "mt8"
CMD = "python -m experiments.motor_twin.mt8_targets <artifact folder>"


def sh(cmd, cwd, timeout=600):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def fresh(target: str, artifact) -> Path:
    folder = HEAVY / target
    if (folder / "artifact.json").exists():
        shutil.rmtree(folder)
    return stage(target, artifact, folder)


def regions(map_file: Path) -> dict:
    """Used words of each memory region in a cl2000 map (1 word = 16 bits)."""
    text = map_file.read_text(encoding="utf-8", errors="replace").split("SECTION ALLOCATION MAP")[0]
    return {m.group(1): int(m.group(3), 16) for m in re.finditer(r"^\s+(\w+)\s+[0-9a-f]{8}\s+([0-9a-f]{8})\s+([0-9a-f]{8})\s+[0-9a-f]{8}", text, flags=re.M) if int(m.group(3), 16)}


def c2000(artifact) -> dict:
    folder = fresh("c2000", artifact)
    host = sh(["make", "host"], folder)
    m = re.search(r"max_duty_error=(\S+) enable_mismatches=(\d+)", host.stdout)
    levels.write_evidence("c2000", "Host-tested", host.returncode == 0, {"summary": f"replay on the PC: largest duty error {m.group(1)}", "output": host.stdout.splitlines()[-1]}, CMD)
    cgt = Path.home() / "ti" / "ti-cgt-c2000_25.11.1.LTS" / "bin" / "cl2000"
    if not cgt.exists():
        return {"host": m.group(0), "cross": "not executed: cl2000 is not installed"}
    build = sh(["make", "all"], folder)
    ours = [ln for ln in (build.stdout + build.stderr).splitlines() if re.match(r'^"[^/].*(warning|error)', ln)]
    ok = build.returncode == 0 and (folder / "build" / "replay.out").exists() and (folder / "build" / "dryrun.out").exists()
    used = {b: regions(folder / "build" / f"{b}.map") for b in ("replay", "dryrun")} if ok else {}
    flash = {b: 2 * sum(v for k, v in r.items() if k.startswith(("FLASH", "BEGIN"))) for b, r in used.items()}
    ram = {b: 2 * sum(v for k, v in r.items() if k.startswith(("RAM", "ARENA"))) for b, r in used.items()}
    maps = common.OUT / "maps"
    maps.mkdir(exist_ok=True)
    text = {b: (folder / "build" / f"{b}.map").read_text(encoding="utf-8", errors="replace") for b in used}
    for b, t in text.items():
        (maps / f"c2000_{b}.map").write_text(t.replace(str(Path.home()), "~"), encoding="utf-8")
    levels.write_evidence("c2000", "Cross-compiled", ok, {"summary": f"cl2000 builds and links replay and dryrun; flash {flash.get('dryrun', 0):,} B, RAM {ram.get('dryrun', 0):,} B in dryrun", "warnings": ours, "flash_bytes": flash, "ram_bytes": ram}, CMD)
    return {"host": m.group(0), "ok": ok, "flash_bytes": flash, "ram_bytes": ram, "warnings": ours}


def rpi5(artifact) -> dict:
    folder = fresh("rpi5", artifact)
    test = sh([sys.executable, "supervisor.py", "--selftest"], folder)
    build = sh(["make"], folder)
    lib = ctypes.CDLL(str(folder / "build" / "libspade_core.so"))
    v, art = np.load(folder / "vectors.npz"), load(artifact)
    params, ctrl, out = cbridge.c_params(art["controller"]), cbridge.CCtrl(), np.empty(1, dtype=cbridge.OUT)
    lib.spade_ctrl_init(ctypes.byref(ctrl), ctypes.byref(params))
    lib.spade_ctrl_step.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_void_p]
    worst, meas = 0.0, np.ascontiguousarray(v["meas"])
    for k in range(len(meas)):
        lib.spade_ctrl_step(ctypes.byref(ctrl), meas[k:].ctypes.data, float(v["refs"][k]), out.ctypes.data)
        worst = max(worst, *(abs(float(out[f][0]) - float(v["expected"][f][k])) for f in ("duty_a", "duty_b", "duty_c")))
    ok = test.returncode == 0 and build.returncode == 0 and worst <= 1e-5
    levels.write_evidence("rpi5", "Host-tested", ok, {"summary": f"supervisor self-test and core replay on a PC: largest duty error {worst:.1e}", "selftest": test.stdout.strip()}, CMD)
    return {"ok": ok, "worst": worst, "aarch64": "not executed: this machine has no arm64 containers"}


def esp32(artifact) -> dict:
    folder = fresh("esp32s3", artifact)
    core = sh(["bash", "-c", "gcc -std=c99 -O2 -ffp-contract=off -c *.c && rm -f *.o"], folder / "components" / "spade_core")
    v, art = np.load(folder / "vectors.npz"), load(artifact)
    again = cbridge.CoreBatch(art["controller"], 1).replay(v["meas"], v["refs"])
    ok = core.returncode == 0 and bool((again == v["expected"]).all())
    levels.write_evidence("esp32s3", "Host-tested", ok, {"summary": "the core of the project compiles and replays the vectors on the PC"}, CMD)
    if shutil.which("docker") is None:
        return {"ok": ok, "cross": "not executed: no Docker"}
    return {"ok": ok, **mt9_pil.main(str(folder))}


def main():
    artifact = sys.argv[1]
    HEAVY.mkdir(parents=True, exist_ok=True)
    jobs = {"c2000": c2000, "rpi5": rpi5} | ({} if "--skip-esp32" in sys.argv else {"esp32s3": esp32})
    with cf.ThreadPoolExecutor(2) as pool:
        res = dict(zip(jobs, pool.map(lambda f: f(artifact), jobs.values())))
    lv = {t: levels.level(t) for t in levels.FILES}
    art = load(artifact)["manifest"]
    rows = "\n".join(f"| {levels.card(t)['name']} | **{x['level']}** | " + "; ".join(f"{s['level']}: {'yes' if s['ok'] else 'no'}{' (' + s['reason'] + ')' if s['reason'] else ''}" for s in x["steps"][1:]) + " |" for t, x in lv.items())
    c = res["c2000"]
    mem = "" if "flash_bytes" not in c else "\n\n| C2000 binary | Flash | RAM (with a 1,792-byte stack) |\n|---|---|---|\n" + "\n".join(f"| `{b}` | {c['flash_bytes'][b]:,} B | {c['ram_bytes'][b]:,} B |" for b in c["flash_bytes"]) + "\n\nThe `replay` flash includes the reference vectors. Maps: `docs/audit/motor_twin/maps/`."
    body = f"""Artifact `{art['id']}` ({art['controller']['kind']}, {art['controller']['macs']} MAC).

| Board | Level, computed | Steps |
|---|---|---|
{rows}{mem}

- **No board was connected, flashed or energized.** There is no measured time on any of them.
- **C2000:** every driverlib call exists in the installed SDK, because the project compiles and links against it. ADC channels, scales and dead time in `board_map.h` are placeholders: no power stage is defined.
- **ESP32-S3:** the UART pins of the link are not assigned.
- **Raspberry Pi 5:** `aarch64` build and timing **not executed**: this machine has no arm64 containers."""
    common.write("mt8_targets", "MT8 — board adapters", {"artifact": art["id"], "results": res, "levels": lv}, body, CMD)


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    main()
