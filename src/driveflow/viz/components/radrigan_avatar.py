"""The assistant's avatar "PhD. Radrigan" as a Streamlit v2 component (task FE-3).

Ports the prototype (proposed_agent/phd_radrigan_assistant.html): the body and hand layers (hand
pivot at 60 % / 100 %), the chip glow at (60 %, 85.8 %), thinking dots, sweep ring, a beat per
streamed word, the greeting wave, voice bars, the progress bar and the neon name as CSS text.
No JS library and nothing from a CDN (FE-D4; SPADE works offline). The layers come from
``persona.avatar_dir`` (configs/assistant.yaml) as data URIs; without them a neutral silhouette is
shown and the page does not break (FE-2). The avatar never approves results (FE-D6): ``results_ready``
is a neutral state; the hop happens only in ``confirmed``.

    radrigan_avatar("thinking")                               # label defaults to the state's own
    radrigan_avatar("running", label="Simulation running: 3/5", progress=0.6)
"""

from __future__ import annotations

import base64
import hashlib
import re
from functools import lru_cache
from pathlib import Path

import streamlit as st

from driveflow.viz.adapters.assistant_adapter import STATES

_DIR = Path(__file__).with_name("radrigan_avatar")


class UnknownAvatarState(ValueError):
    pass


@lru_cache(maxsize=1)
def _component():
    return st.components.v2.component(
        "radrigan_avatar",
        html=(_DIR / "avatar.html").read_text(encoding="utf-8"),
        css=(_DIR / "avatar.css").read_text(encoding="utf-8"),
        js=(_DIR / "avatar.js").read_text(encoding="utf-8"),
        isolate_styles=True,
    )


@lru_cache(maxsize=4)
def _images(avatar_dir: str) -> dict | None:
    from driveflow.assistant.config import avatar_assets, load_config

    cfg = load_config()
    if avatar_dir:
        cfg = {**cfg, "persona": {**(cfg.get("persona") or {}), "avatar_dir": avatar_dir}}
    a = avatar_assets(cfg)
    if not a["ok"]:
        return None
    raw = {k: a["files"][f"{k}.webp"].read_bytes() for k in ("base", "hand")}
    return {"base": "data:image/webp;base64," + base64.b64encode(raw["base"]).decode(), "hand": "data:image/webp;base64," + base64.b64encode(raw["hand"]).decode(),
            "digest": hashlib.sha256(raw["base"] + raw["hand"]).hexdigest()[:12]}


_RASTER_HREF = re.compile(r'href="data:image/(?:png|webp);base64,[A-Za-z0-9+/=]+"')


def figure_is_inert(text: str) -> bool:
    """No script, event handler, foreignObject, javascript: or external reference; the only hrefs are raster data URIs
    (2026-12-08: Luciano's phd-radrigan.svg carries its layers as images)."""
    if re.search(r"<script|\son\w+\s*=|<foreignObject|javascript:|@import|url\(", text, re.I):
        return False
    return len(re.findall(r"href\s*=", text, re.I)) == len(_RASTER_HREF.findall(text))


@lru_cache(maxsize=4)
def _figure(avatar_dir: str) -> dict | None:
    """The animated figure (figure.svg next to the image layers). 2026-12-08: Luciano's phd-radrigan.svg, packed by
    scripts/pack_avatar_svg.py (2026-12-07 to 12-08: the figure built by scripts/build_avatar_svg.py).
    Optional: without it the two image layers are used."""
    from driveflow.assistant.config import avatar_assets, load_config

    cfg = load_config()
    if avatar_dir:
        cfg = {**cfg, "persona": {**(cfg.get("persona") or {}), "avatar_dir": avatar_dir}}
    p = Path(avatar_assets(cfg)["dir"]) / "figure.svg"
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8")
    if not figure_is_inert(text):  # inserted with innerHTML: shapes, a <style> and raster data URIs only
        return None
    return {"digest": hashlib.sha256(text.encode()).hexdigest()[:12], "svg": text}


def avatar_props(state: str, label: str | None = None, progress: float | None = None, compact: bool = False, beat: int = 0, wave: int = 0,
                 speaking: bool = False, avatar_dir: str = "", report_env: bool = False, tagline: str | None = None,
                 since: float | None = None, send_svg: bool = True, talk: int = 0) -> dict:
    """The data sent to the component (pure; tested without a browser).

    report_env (AI-N39, 2026-11-12): the component reports {reduced_motion, state, has_assets} back to Python only when
    asked. Reporting it sets the component's state, and in a browser that requests a rerun; on the Assistant page every
    repaint is a new component, so each repaint during a turn restarted the script and the turn never finished. Only the
    avatar demo page (the FE-3 spike) asks for it.

    since (2026-12-07): epoch milliseconds when the turn started; while busy the status counts the seconds.
    send_svg: False sends only the figure's digest (the browser keeps the SVG text sent earlier in the same run).
    talk: non-zero on the paint after an answer: the figure speaks for a moment (mouth and arms, about 2.6 s)."""
    if state not in STATES:
        raise UnknownAvatarState(f"unknown avatar state {state!r}; states: {list(STATES)}")
    if progress is not None and not 0.0 <= float(progress) <= 1.0:
        raise ValueError("progress must be in [0, 1]")
    from driveflow.assistant.config import load_config

    persona = load_config().get("persona") or {}
    return {"state": state, "label": label, "progress": progress, "compact": bool(compact), "beat": int(beat), "wave": int(wave), "speaking": bool(speaking),
            "name": persona.get("name", "SPADE assistant"), "tagline": tagline or persona.get("tagline", "AI assistant · local model"),  # C7: tagline set in cloud mode
            "images": _images(avatar_dir),
            "figure": _figure_props(avatar_dir, send_svg), "since": since, "talk": int(talk),
            "report_env": bool(report_env)}


def _figure_props(avatar_dir: str, send_svg: bool) -> dict | None:
    f = _figure(avatar_dir)
    if f is None:
        return None
    return {"digest": f["digest"], **({"svg": f["svg"]} if send_svg else {})}


def radrigan_avatar(state: str, label: str | None = None, progress: float | None = None, compact: bool = False, beat: int = 0, wave: int = 0,
                    speaking: bool = False, key: str = "radrigan_avatar", avatar_dir: str = "", report_env: bool = False, tagline: str | None = None,
                    since: float | None = None, send_svg: bool = True, talk: int = 0):
    """Mount the avatar. Raises UnknownAvatarState for a state outside the 11 of ESPEC_FRONTEND §1.3.
    report_env: see avatar_props (AI-N39); False on the Assistant page."""
    return _component()(key=key, data=avatar_props(state, label, progress, compact, beat, wave, speaking, avatar_dir, report_env, tagline, since, send_svg, talk),
                        on_env_change=lambda: None)


#: R3 (2026-11-15, ESPEC §1.1 A3): the head of the provisional base layer, as fractions of its size (x0, y0, x1, y1),
#: cropped at run time for the assistant's chat bubbles. No new image file: the crop comes from base.webp, which is
#: covered by licenses/avatar/LICENSE; replacing base.webp (persona.avatar_dir) replaces the head too.
HEAD_BOX = (110 / 560, 0.0, 450 / 560, 340 / 444)
HEAD_PX = 96


def chat_head_image(avatar_dir: str = ""):
    """A square RGBA head crop (HEAD_PX) for st.chat_message(avatar=...), or None when the avatar layers are missing
    (Streamlit's default icon is used then)."""
    from io import BytesIO

    from PIL import Image

    from driveflow.assistant.config import avatar_assets, load_config

    cfg = load_config()
    if avatar_dir:
        cfg = {**cfg, "persona": {**(cfg.get("persona") or {}), "avatar_dir": avatar_dir}}
    a = avatar_assets(cfg)
    if not a["ok"]:
        return None
    head = Path(a["dir"]) / "head.png"  # the head of figure.svg (scripts/pack_avatar_svg.py), when present
    if head.is_file():
        return Image.open(head).convert("RGBA").resize((HEAD_PX, HEAD_PX), Image.LANCZOS)
    im = Image.open(BytesIO(a["files"]["base.webp"].read_bytes())).convert("RGBA")
    w, h = im.size
    x0, y0, x1, y1 = HEAD_BOX
    return im.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h))).resize((HEAD_PX, HEAD_PX), Image.LANCZOS)
