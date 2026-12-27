"""The interactive test bench of the Motor Twin page, as a Streamlit v2 component. SIMULATED.

Python sends the configuration of the engine, the scene and the texts once; from then on the bench runs in the browser
(``testbench.wasm`` in a Web Worker) and nothing is sent back until the person saves the run."""

from __future__ import annotations

import re
from pathlib import Path

_DIR = Path(__file__).with_name("testbench_scene")
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "motor_twin"
WASM = ASSETS / "testbench.wasm"
MODULES = ("engine.js", "world.js", "screens.js", "controls.js", "timeline.js", "main.js")


def module(name: str) -> str:
    return (_DIR / name).read_text(encoding="utf-8")


def script() -> str:
    """The modules as one text, which is what ``st.components.v2`` takes: no imports between them, one default export."""
    parts = []
    for name in MODULES:
        text = re.sub(r"^import .*?;\n", "", module(name), flags=re.M | re.S)
        parts.append(f"// ---- {name}\n" + (text if name == "main.js" else re.sub(r"^export ", "", text, flags=re.M)))
    return "\n".join(parts)
