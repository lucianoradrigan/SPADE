"""AI-N92: NumPy 2.6.0 breaks `import tensorflow`, so a new installation must not take it."""

import tomllib
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]


def test_a_new_installation_does_not_take_the_numpy_that_breaks_tensorflow():
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    numpy = next(r for r in map(Requirement, declared) if r.name == "numpy")
    assert not numpy.specifier.contains("2.6.0")
    assert numpy.specifier.contains("2.5.5")        # imports with TensorFlow 2.22.1
    assert numpy.specifier.contains("1.26.4")       # constraints/macos-intel.txt
