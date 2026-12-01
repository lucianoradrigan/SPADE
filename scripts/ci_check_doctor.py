"""CI check of `spade doctor` on Linux, Windows and macOS (round 2026-12-01, task C1). The runners have no Ollama, so:

- the assistant must be a WARN that says "assistant unavailable" (never a FAIL: SPADE works without it);
- every installation check (OS, Python, package, dependencies, workspace, GUI port) must be OK;
- the hardware checks (RAM, GPU) describe the runner and may WARN (a 7 GB macOS runner is below the assistant's RAM
  requirement); they are printed, not asserted;
- no FAIL anywhere, and the exit code agrees.

    python scripts/ci_check_doctor.py [command ...]   # default command: python -m driveflow.doctor --json
"""

import json
import subprocess
import sys

cmd = sys.argv[1:] or [sys.executable, "-m", "driveflow.doctor", "--json"]
if "--json" not in cmd:
    cmd.append("--json")
out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=300)
print(out.stderr, file=sys.stderr)
rep = json.loads(out.stdout)
by = {c["name"]: c for c in rep["checks"]}
for c in rep["checks"]:
    print(f"[{c['status']}] {c['name']}: {c['detail']}")
problems = []
if by.get("assistant", {}).get("status") != "WARN" or "assistant unavailable" not in by.get("assistant", {}).get("detail", ""):
    problems.append(f"assistant: expected 'WARN: assistant unavailable', got {by.get('assistant') or [c['name'] for c in rep['checks']]}")
for name in ("operating system", "python", "spade package", "dependencies", "workspace", "gui port"):
    if by.get(name, {}).get("status") != "OK":
        problems.append(f"{name}: expected OK, got {by.get(name)}")
if rep["summary"]["counts"]["FAIL"] or out.returncode != 0:
    problems.append(f"FAIL present or exit code {out.returncode}: {rep['summary']}")
print("doctor summary:", rep["summary"])
if problems:
    print("\n".join(problems))
    sys.exit(1)
print("ci_check_doctor: OK")
