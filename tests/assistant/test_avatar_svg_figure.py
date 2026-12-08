"""The animated avatar (Luciano, 2026-12-07: "que el usuario sepa que está pensando"): figure.svg built from his drawing by
scripts/build_avatar_svg.py, sent once per page run, the seconds counted while the agent works, the head in the chat bubbles."""

import re
from pathlib import Path

from driveflow.viz.components import radrigan_avatar as ra

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "src/driveflow/viz/assets/assistant"
COMP = ROOT / "src/driveflow/viz/components/radrigan_avatar"


def test_the_figure_has_the_animated_groups_and_nothing_active():
    s = (ASSETS / "figure.svg").read_text(encoding="utf-8")  # 2026-12-08: Luciano's phd-radrigan.svg, packed
    for g in ("avatar", "body", "arm-left", "arm-right", "blink", "mouth-open"):
        assert f'id="{g}"' in s, g
    assert '[data-state="speaking"]' in s and "prefers-reduced-motion" in s  # the figure's own style
    assert ra.figure_is_inert(s) and s.count('href="data:image/webp;base64,') == 3
    assert len(s.encode()) < 1_000_000


def test_only_raster_data_uris_pass_the_check():
    ok = '<svg><image href="data:image/webp;base64,AAAA"/></svg>'
    assert ra.figure_is_inert(ok)
    for bad in ('<svg><image href="https://x.y/a.png"/></svg>', '<svg><a href="javascript:alert(1)">x</a></svg>',
                '<svg onload="alert(1)"></svg>', '<svg><style>@import "x.css";</style></svg>', '<svg><use href="#a"/></svg>',
                '<svg><image href="data:image/svg+xml;base64,AAAA"/></svg>'):
        assert not ra.figure_is_inert(bad), bad


def test_props_send_the_svg_once_and_the_digest_always():
    full = ra.avatar_props("thinking", since=1.0e12)
    short = ra.avatar_props("thinking", send_svg=False)
    assert full["figure"]["svg"].startswith("<svg") and full["since"] == 1.0e12
    assert "svg" not in short["figure"] and short["figure"]["digest"] == full["figure"]["digest"] and short["since"] is None
    assert ra.avatar_props("idle", avatar_dir="/nonexistent-avatar-dir")["figure"] is None  # falls back to the images (or silhouette)


def test_a_figure_with_active_content_is_refused(tmp_path):
    for f in ("base.webp", "hand.webp"):
        (tmp_path / f).write_bytes((ASSETS / f).read_bytes())
    (tmp_path / "figure.svg").write_text('<svg><script>alert(1)</script></svg>')
    ra._figure.cache_clear()
    assert ra._figure(str(tmp_path)) is None


def test_the_browser_side_counts_seconds_and_animates_the_thinking_state():
    js = (COMP / "avatar.js").read_text()
    css = (COMP / "avatar.css").read_text()
    assert "d.since" in js and "setInterval" in js and "rad-avatar-svg" in js
    assert re.search(r"s-thinking[^{]*#arm-left[^{]*\{[^}]*rad-ponder", css) and re.search(r"s-thinking[^{]*#blink", css)
    assert "svg.dataset.state" in js and '"speaking"' in js and '"thinking"' in js  # the figure's pose
    assert "prefers-reduced-motion" in css  # motion stops; the counter (text) still runs


def test_the_chat_head_comes_from_the_figure():
    im = ra.chat_head_image()
    assert im.size == (ra.HEAD_PX, ra.HEAD_PX) and (ASSETS / "head.png").is_file()


def test_the_license_covers_the_new_avatar_files():
    lic = (ROOT / "licenses/avatar/LICENSE").read_text()
    assert "src/driveflow/viz/assets/assistant/figure.svg" in lic and "src/driveflow/viz/assets/assistant/head.png" in lic


def test_greeting_and_talk_are_sent_and_handled_in_the_browser():
    p = ra.avatar_props("idle", wave=1, talk=3)
    assert p["wave"] == 1 and p["talk"] == 3
    js = (COMP / "avatar.js").read_text()
    assert "window.__radGreetT" in js and "animationDelay" in js  # once per page load; a repaint continues the wave
    assert 'classList.add("talk")' in js and 'classList.contains("talk")' in js  # talk -> data-state="speaking"


def test_the_page_greets_only_while_the_chat_is_empty_and_talks_after_an_answer():
    src = (ROOT / "src/driveflow/viz/views/assistant.py").read_text()
    assert 'wave = 0 if ss.get("assistant_history") else 1' in src
    assert "_paint_all(avatar_slot, talk=len(ss.assistant_history))" in src


def test_g5_checks_the_avatar():
    g = (ROOT / "scripts/release_gates.py").read_text()
    for flag in ("svg", "idle", "wave", "thinking", "counter", "talk", "speaking", "pose_thinking"):
        assert f'"{flag}"' in g
    assert 'reduced_motion="reduce"' in g and "still=1 counter=1" in g


def test_the_license_names_the_derived_elements():
    lic = (ROOT / "licenses/avatar/LICENSE").read_text()
    assert "underlay fills, the two eyelids and the separated irises" in lic and "scripts/build_avatar_svg.py" in lic
    assert "phd-radrigan.svg" in lic and "scripts/pack_avatar_svg.py" in lic
