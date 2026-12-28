"""The interactive test bench of the Motor Twin page, as a Streamlit v2 component. SIMULATED.

Python sends the configuration of the engine, the scene and the texts once; from then on the bench runs in the browser
(``testbench.wasm`` in a Web Worker) and nothing is sent back until the person saves the run."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import streamlit as st

from driveflow.viz.adapters import testbench_adapter as bench

_DIR = Path(__file__).with_name("testbench_scene")
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "motor_twin"
WASM = ASSETS / "testbench.wasm"
MODULES = ("engine.js", "wiring.js", "world.js", "screens.js", "controls.js", "timeline.js", "cards.js", "tour.js", "map.js", "main.js")


def module(name: str) -> str:
    return (_DIR / name).read_text(encoding="utf-8")


def script() -> str:
    """The modules as one text, which is what ``st.components.v2`` takes: no imports between them, one default export."""
    parts = []
    for name in MODULES:
        text = re.sub(r"^import .*?;\n", "", module(name), flags=re.M | re.S)
        parts.append(f"// ---- {name}\n" + (text if name == "main.js" else re.sub(r"^export ", "", text, flags=re.M)))
    return "\n".join(parts)


@lru_cache(maxsize=1)
def _component():
    return st.components.v2.component("motor_twin_testbench", html=(_DIR / "bench.html").read_text(encoding="utf-8"), css=(_DIR / "bench.css").read_text(encoding="utf-8"), js=script(), isolate_styles=True)


def _url(path: Path, mimetype: str) -> str | None:
    """URL of a local file on this same server, or ``None`` (no file, or no running server)."""
    from streamlit import runtime

    if not path.is_file() or not runtime.exists():
        return None
    return runtime.get_instance().media_file_mgr.add(str(path), mimetype, f"motor_twin_testbench.{path.name}")


def props(load: dict | None = None, name: str = "foc") -> dict:
    """Everything the browser needs. ``load``: a saved run to open, ``{"id", "name", "setup", "commands", "periods", "state_hash"}``."""
    d = bench.data(name)
    return {**d, "load": load, "models": {k: _url(ASSETS / m["file"], "model/gltf-binary") for k, m in d["scene"]["models"].items()}, "wasm": _url(WASM, "application/wasm"), "three": _url(ASSETS / "three.bundle.min.js", "text/javascript"),
            "still": _url(ASSETS / "still.webp", "image/webp"), "code": {**d["code"], "url": _url(bench.CONTROLLER, "text/plain")}}


def testbench_scene(data: dict, on_saved=None, key: str = "motor_twin_testbench"):
    return _component()(key=key, data=data, on_saved_change=on_saved or (lambda: None))
