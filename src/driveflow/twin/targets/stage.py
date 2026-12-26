"""Writes a self-contained project folder for a board: the portable core, the artifact's tables, the
adapter and the reference vectors. It only writes files; it never builds, loads or opens a port."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.export import vectors
from driveflow.twin.export.artifact import load

HERE = Path(__file__).resolve().parent
TARGETS = ("c2000", "esp32s3", "rpi5")
CORE = ("spade_ctrl.c", "spade_ctrl.h", "spade_safety.c", "spade_safety.h", "spade_detect.c", "spade_detect.h", "spade_link.c", "spade_link.h")
WATCH = ("spade_dnet.c", "spade_dnet.h")          # the detector network: not for the C2000
GENERATED = ("spade_params.c", "spade_params.h")
WATCH_GENERATED = ("spade_dnet_table.c", "spade_dnet_table.h")


def _core(dst: Path, art: dict, watch: bool) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for f in (*CORE, *(WATCH if watch else ())):
        shutil.copyfile(cbridge.CSRC / f, dst / f)
    for f in (*cbridge.NN_SOURCES, *cbridge.NN_HEADERS):
        shutil.copyfile(f, dst / f.name)
    for f in (*GENERATED, *(WATCH_GENERATED if watch else ())):
        shutil.copyfile(art["folder"] / f, dst / f)


def stage(target: str, artifact, out, steps: int = 2000, episodes: int = 40) -> Path:
    if target not in TARGETS:
        raise ValueError(f"unknown target {target!r}; one of {', '.join(TARGETS)}")
    art, out = load(artifact), Path(out)
    if out.exists() and any(out.iterdir()) and not (out / "artifact.json").exists():
        raise FileExistsError(f"{out} is not empty and was not written by this command")
    out.mkdir(parents=True, exist_ok=True)
    meas, refs, expected = vectors.record(art, steps)
    np.savez_compressed(out / "vectors.npz", meas=meas, refs=refs, expected=expected)
    src = HERE / target
    if target == "c2000":
        _core(out, art, watch=False)
        for f in ("board.c", "board.h", "lnk_spade_f28379d.cmd"):
            shutil.copyfile(cbridge.KIT / f, out / f)
        h, c = vectors.c_header(meas, refs, expected, art["manifest"]["id"])
        (out / "test_vectors.h").write_text(h, encoding="utf-8", newline="\n")
        (out / "test_vectors.c").write_text(c, encoding="utf-8", newline="\n")
    elif target == "esp32s3":
        _core(out / "components" / "spade_core", art, watch=True)
        if episodes:
            windows, answers = vectors.windows(art, episodes)
            np.savez_compressed(out / "windows.npz", windows=windows, answers=answers)
    else:
        _core(out / "core", art, watch=True)
    for f in sorted(p for p in src.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        dst = out / f.relative_to(src)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dst)
    (out / "artifact.json").write_text(json.dumps(art["manifest"], indent=1) + "\n", encoding="utf-8", newline="\n")
    return out
