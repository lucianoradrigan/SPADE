"""Compiles the engine of the test bench to WebAssembly: the same C files as the native library.

    python scripts/build_testbench_wasm.py [--compiler "clang"] [--check]

It uses clang when there is one with the wasm target, or ziglang (pip, in an environment outside the repository):

    uv venv /tmp/zig && uv pip install --python /tmp/zig/bin/python ziglang
    python scripts/build_testbench_wasm.py --compiler "/tmp/zig/bin/python -m ziglang cc"

Neither is a dependency of SPADE. The .wasm is committed with the hash of its sources, and a test fails when they differ."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from driveflow.twin.testbench import engine  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "src" / "driveflow" / "viz" / "assets" / "motor_twin" / "testbench.wasm"
WASM = ("-target", "wasm32-freestanding", "-nostdlib", "-ffunction-sections", "-fdata-sections", "-Wl,--no-entry", "-Wl,--gc-sections", "-Wl,-z,stack-size=262144", "-s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compiler", help="command of a clang or of `ziglang cc`")
    ap.add_argument("--check", action="store_true", help="exit 1 when the committed file is older than its sources")
    a = ap.parse_args()
    info, sources = OUT.with_suffix(".json"), engine.sources_sha256()
    if a.check:
        old = json.loads(info.read_text(encoding="utf-8")) if info.exists() else {}
        ok = old.get("sources_sha256") == sources and hashlib.sha256(OUT.read_bytes()).hexdigest() == old.get("wasm_sha256")
        print("testbench.wasm is up to date" if ok else "testbench.wasm is not the one of these sources: run python scripts/build_testbench_wasm.py")
        return 0 if ok else 1
    compiler = a.compiler.split() if a.compiler else ["clang"] if shutil.which("clang") else None
    if compiler is None:
        print("no clang: pass --compiler (see the help of this script)", file=sys.stderr)
        return 2
    extra = list(WASM)
    if "ziglang" in compiler:
        extra.append("-fno-sanitize=all")
    r = subprocess.run(engine.command(compiler, OUT, extra), capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-4000:], file=sys.stderr)
        return 1
    version = subprocess.run([*(compiler[:-1] if compiler[-1] == "cc" else compiler), *(["version"] if "ziglang" in compiler else ["--version"])], capture_output=True, text=True).stdout.splitlines()[0]
    data = OUT.read_bytes()
    info.write_text(json.dumps({"sources_sha256": sources, "wasm_sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "compiler": ("ziglang " if "ziglang" in compiler else "") + version, "flags": [*engine.FLAGS, *extra]}, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT.name}: {len(data)} bytes, sources {sources[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
