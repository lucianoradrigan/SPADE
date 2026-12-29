"""Plan 2026-12-19, F5: the floating assistant panel, on every page but the Assistant's own.

It shows the avatar, the explanation of the example a page was configured with (F4), or the summary of the last
simulation result (F3), or the assistant's last answer; before any of them, what is unusual in the values of the page (viz/unusual_values.py,
2026-12-29), with Use suggested values / Keep my values. With Back to chat / Minimize / Close. Its mode persists across
pages in st.session_state. A st.components.v2 component with its own HTML, CSS and JS (no library, no CDN): AppTest
does not run JS, so its behaviour is tested in a real browser (tests/browser/test_gui_cross_os.py)."""

from __future__ import annotations

import base64
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path

import streamlit as st

_DIR = Path(__file__).with_name("assistant_dock")
STATE = "assistant_dock"
UNUSUAL = "assistant_dock_unusual"
MAX_TEXT = 420
TITLES = {"answer": "Last answer", "result": "Last simulation result"}


@lru_cache(maxsize=1)
def _component():
    return st.components.v2.component(
        "spade_assistant_dock",
        html=(_DIR / "dock.html").read_text(encoding="utf-8"),
        css=(_DIR / "dock.css").read_text(encoding="utf-8"),
        js=(_DIR / "dock.js").read_text(encoding="utf-8"),
        isolate_styles=True,
    )


@lru_cache(maxsize=1)
def _face() -> str:
    try:
        from driveflow.viz.components.radrigan_avatar import chat_head_image

        im = chat_head_image()
    except Exception:  # noqa: BLE001 -- a missing avatar layer never breaks a page (no face then)
        im = None
    if im is None:
        return ""
    buf = io.BytesIO()
    im.resize((80, 80)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _colours() -> dict:
    from driveflow.viz.theme import tokens

    p = tokens.active_palette()
    return {"surface": p["surface"], "raised": p["surface_raised"], "border": p["border"], "text": p["text"], "muted": p["text_muted"], "primary": p["primary"], "warning": p["warning"]}


def content(ss) -> dict | None:
    """What the panel shows, from the session: the configured page's example, else the last result, else the last answer."""
    from driveflow.assistant import examples as X

    agent = ss.get("assistant_agent")
    lang = getattr(agent, "lang", None) or "en"
    h = ss.get("assistant_handoff")
    if h and h.get("applied") and h.get("example"):
        e = X.explanation(h["example"], lang)
        if e:
            return {"title": e["title"], "text": e["text"], "steps": e["steps"], "explore": e["explore"], "summary": ""}
    history = ss.get("assistant_history") or []
    for m in reversed(history):
        if m.get("role") != "assistant":
            continue
        res = next((c for c in m.get("cards") or [] if c.get("tool") == "result"), None)
        if res:
            return {"title": TITLES["result"], "text": "", "steps": [], "explore": [], "summary": res.get("summary", "")}
        if m.get("text"):
            t = m["text"]
            return {"title": TITLES["answer"], "text": t if len(t) <= MAX_TEXT else t[:MAX_TEXT].rsplit(" ", 1)[0] + " …",
                    "steps": [], "explore": [], "summary": ""}
    return None


COMPONENT_KEY = "assistant_dock_component"
MODES = ("open", "min", "closed")


def _reported(state) -> dict | None:
    """The panel's last reported {mode, key}, from the component's state in st.session_state (a mapping or an object)."""
    if state is None:
        return None
    v = state.get("mode") if hasattr(state, "get") else getattr(state, "mode", None)
    return v if isinstance(v, dict) else None


def render_dock(current_page: str) -> None:
    """Called by app.py after the page ran. Nothing on the Assistant page (the chat is there) or without content."""
    ss = st.session_state
    if current_page == "assistant":
        return
    from driveflow.viz import unusual_values as U

    # the values of this page come first: the assistant speaks up when they are not like those of a real machine
    r = U.current(ss, current_page)
    c = U.content(r, getattr(ss.get("assistant_agent"), "lang", None) or "en") if r else content(ss)
    if c is None:
        return
    key = hashlib.sha256(json.dumps(c, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    slot = UNUSUAL if r else STATE               # its own mode: when it leaves, the panel is again as the user left it
    saved = ss.get(slot) or {}
    if saved.get("key") != key:  # new content opens the panel again
        saved = {"key": key, "mode": "open"}
    # the mode the user set in the panel (minimize / open / close) is read BEFORE rendering: passing the previous mode in
    # the rerun that the click itself started would undo the click (browser test, CI 50490070782)
    reported = _reported(ss.get(COMPONENT_KEY))
    if reported and reported.get("key") == key and reported.get("mode") in MODES:
        saved = {**saved, "mode": reported["mode"]}
    ss[slot] = saved
    if r and saved["mode"] == "closed":       # closing the panel is also an answer
        U.keep(ss, r["key"])
    result = _component()(key=COMPONENT_KEY, data={**c, "key": key, "mode": saved["mode"], "face": _face(), "colours": _colours()},
                          on_mode_change=lambda: None, on_back_change=lambda: None, on_answer_change=lambda: None)
    answer = getattr(result, "answer", None)
    if r and answer and answer.get("key") == r["key"]:
        U.keep(ss, r["key"])
        if answer.get("answer") == "apply":
            U.accept(ss, r)
        st.rerun()
    if getattr(result, "back", None):
        try:
            st.switch_page("app_pages/assistant.py")
        except Exception:  # noqa: BLE001 -- outside the app's navigation (tests)
            pass
