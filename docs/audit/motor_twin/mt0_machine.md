# MT0 — machine, tools and baseline

Versions, paths and digests are in `mt0_machine.json`, each with the command that gave it. **No board is connected, flashed or energized** (decision D10).

| Item | State |
|---|---|
| gcc 15.2.0, Docker 29.1.3 without sudo, gh 2.100.0 | present |
| cl2000 25.11.1.LTS and C2000Ware core SDK (f2837xd driverlib) | present in `~/ti` |
| `espressif/idf:v5.5.5` | present, pinned by digest; QEMU 9.2.2 inside |
| arm64 containers | **not available** (`exec format error`): nothing can be built or run for `aarch64` |
| GPU | RTX 5060 Ti, not used: TensorFlow in this environment is CPU only |
| Free space | 43 GB on `/`, 231 GB on `/mnt/datos` (minimum asked: 20 GB) |

## Baseline, on `bfc15dc` before any change of this round

| Check | Command | Result |
|---|---|---|
| Suite | `pytest -m "not slow"`, in two parallel parts | 3039 passed, 96 skipped, 9 xfailed, **0 failed** |
| Smoke test | `python scripts/smoke_test.py --launch` | 7/7 (run on the MT2 branch, which does not change the app) |
