"""AI-N68 (2026-12-17): in SPADE, DPC is Differentiable Predictive Control (DPC4PowerElectronics; Li, Zhao, Novak, Wang,
Blaabjerg, IEEE TPEL 2025), never "direct power control". "Direct power control" may appear only as the acronym-collision
note. Historical records (docs/audit, docs/archive, docs/planning, and AI_TECHNICAL_AUDIT.md, which records
this finding) are not rewritten and are not checked."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKED = ["README.md", "configs", "src", "docs/assistant", "docs/VALIDATION_SUMMARY.md", "pyproject.toml"]  # the audit records the finding itself
WRONG = re.compile(r"direct[ -]power[ -]control|direct predictive|control directo de potencia", re.I)
COLLISION = re.compile(r"collision|not spade's dpc|not direct power control|shares the acronym|same acronym|no es control directo", re.I)


def _lines():
    files = subprocess.run(["git", "ls-files", "--", *CHECKED], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    for f in files:
        p = ROOT / f
        if p.suffix not in {".py", ".md", ".yaml", ".yml", ".json", ".toml", ".txt"} or not p.is_file():
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if WRONG.search(line):
                yield f, i, line


def test_direct_power_control_appears_only_as_the_acronym_collision():
    bad = [f"{f}:{i}" for f, i, line in _lines() if not COLLISION.search(line)]
    assert not bad, "DPC described as direct power control: " + ", ".join(bad)


def test_spade_defines_dpc_as_differentiable_predictive_control():
    import yaml

    cat = yaml.safe_load((ROOT / "configs/assistant_catalog.yaml").read_text(encoding="utf-8"))
    entries = cat.get("entries", cat)
    dpc = entries["controller_DPC"]
    assert "differentiable predictive control" in (dpc["title"] + dpc["what"]).lower()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Differentiable Predictive Control (DPC) neural network" in readme
