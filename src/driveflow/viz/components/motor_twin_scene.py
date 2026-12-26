"""3D scene of the Motor Twin page as a Streamlit v2 component. It replays a stored run and computes no
physics. three.js and the models are files of the repo served by the app's own media manager: they are
fetched only when the scene is on the page, and nothing comes from another host."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import streamlit as st
import yaml

from driveflow.twin.profile import REPO_ROOT

_DIR = Path(__file__).with_name("motor_twin_scene")
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "motor_twin"
SCENE = REPO_ROOT / "configs" / "motor_twin" / "scene.yaml"
SIGNALS = ("t_s", "theta_m_rad", "omega_rad_s", "torque_nm", "i_a_a", "i_b_a", "i_c_a", "temp_winding_c", "v_dc_v", "voltage_use", "tripped")
MAX_MODEL_BYTES = 3_000_000


@lru_cache(maxsize=1)
def _component():
    read = lambda f: (_DIR / f).read_text(encoding="utf-8")
    return st.components.v2.component("motor_twin_scene", html=read("scene.html"), css=read("scene.css"), js=read("scene.js"), isolate_styles=True)


def scene_config() -> dict:
    return yaml.safe_load(SCENE.read_text(encoding="utf-8"))


def _url(path: Path, mimetype: str, key: str) -> str | None:
    """URL of a local file on this same server, or ``None`` (no file, or no running server)."""
    from streamlit import runtime

    if not path.is_file() or not runtime.exists():
        return None
    return runtime.get_instance().media_file_mgr.add(str(path), mimetype, f"motor_twin_scene.{key}.{path.name}")


def scene_props(run_id: str, signals: dict, board: str, board_info: dict, scales: dict, fault: dict | None, note: str = "", key: str = "scene") -> dict:
    """The data sent to the component. ``signals`` are the arrays of the charts, not a copy made here."""
    cfg = scene_config()
    models = {k: _url(ASSETS / cfg["models"][k]["file"], "model/gltf-binary", key) for k in ("motor", "drive", board)}
    return {"run_id": run_id, "run": {k: [float(x) for x in signals[k]] for k in SIGNALS}, "board": board, "board_info": board_info, "scales": scales, "state": "DRY_RUN", "scene": {"models": cfg["models"]}, "models": models,
            "fault": {**fault, "part": cfg["fault_parts"][fault["kind"]]} if fault else None, "note": note, "three": _url(ASSETS / "three.bundle.min.js", "text/javascript", key), "still": _url(ASSETS / "still.webp", "image/webp", key)}


def motor_twin_scene(props: dict, key: str = "motor_twin_scene"):
    return _component()(key=key, data=props)
