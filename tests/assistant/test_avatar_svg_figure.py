"""The animated avatar (Luciano, 2026-12-07: "que el usuario sepa que está pensando"): figure.svg built from his drawing by
scripts/build_avatar_svg.py, sent once per page run, the seconds counted while the agent works, the head in the chat bubbles."""

import re
from pathlib import Path

from driveflow.viz.components import radrigan_avatar as ra

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "src/driveflow/viz/assets/assistant"
COMP = ROOT / "src/driveflow/viz/components/radrigan_avatar"


def test_the_figure_has_the_animated_groups_and_nothing_active():
    s = (ASSETS / "figure.svg").read_text(encoding="utf-8")
    for g in ("underlay", "body", "mouth", "eyes", "eye-right", "lids", "arm-left", "arm-right"):
        assert f'id="{g}"' in s, g
    assert s.index('id="underlay"') < s.index('id="body"')  # the underlay fills the body's holes from beneath
    assert s.count('class="iris"') >= 2 and s.count('class="lid" transform="scale(1 0)"') == 2  # eyes open without CSS
    assert not re.search(r"<script|href=|on\w+=|<foreignObject|<image", s, re.I)
    assert len(s.encode()) < 1_000_000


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
    assert re.search(r"s-thinking[^{]*#arm-left[^{]*\{[^}]*rad-ponder", css) and "@keyframes rad-blink" in css
    assert "prefers-reduced-motion" in css  # motion stops; the counter (text) still runs


def test_the_chat_head_comes_from_the_figure():
    im = ra.chat_head_image()
    assert im.size == (ra.HEAD_PX, ra.HEAD_PX) and (ASSETS / "head.png").is_file()


def test_the_license_covers_the_new_avatar_files():
    lic = (ROOT / "licenses/avatar/LICENSE").read_text()
    assert "src/driveflow/viz/assets/assistant/figure.svg" in lic and "src/driveflow/viz/assets/assistant/head.png" in lic
