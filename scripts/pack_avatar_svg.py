"""Pack the avatar Luciano supplied on 2026-12-08 (phd-radrigan.svg) into src/driveflow/viz/assets/assistant/.

    python scripts/pack_avatar_svg.py <phd-radrigan.svg>

The drawing is three raster layers (body, left arm, right arm) as PNG data URIs plus vector overlays (#blink,
#mouth-open, #name-badge) and its own <style>: breathing and blinking at rest; data-state="speaking" (mouth, both arms)
and data-state="greeting" (left arm) on the <svg>. The page sets data-state (avatar.js) and adds the thinking pose
(avatar.css).

1. The source is checked: no script, event handler, foreignObject or external reference; the only hrefs are PNG
   data URIs.
2. Each PNG layer is re-encoded as WebP quality 90, which looks the same at full size: 2.1 MB becomes about 0.3 MB.
   The SVG is sent to the browser once per page run.
3. head.png (256 px) is the head cut from the body layer, for the chat bubbles.
Nothing else in the drawing is changed."""
import base64
import io
import re
import sys
from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "src/driveflow/viz/assets/assistant"
#: the head in the body layer's pixels (x0, y0, x1, y1): hair to chin
HEAD_BOX = (215, 0, 885, 740)
_PNG = re.compile(r'href="data:image/png;base64,([A-Za-z0-9+/=]+)"')


def check(svg: str) -> None:
    bad = re.search(r"<script|\son\w+\s*=|<foreignObject|javascript:", svg, re.I)
    if bad:
        raise SystemExit(f"active content in the source: {bad.group(0)!r}")
    if len(re.findall(r"href=", svg)) != len(_PNG.findall(svg)):
        raise SystemExit("an href that is not a PNG data URI")


def main(src: str) -> None:
    svg = Path(src).read_text(encoding="utf-8")
    check(svg)
    layers = []

    def webp(m):
        im = Image.open(io.BytesIO(base64.b64decode(m.group(1))))
        layers.append(im)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=90, method=6)
        return 'href="data:image/webp;base64,' + base64.b64encode(buf.getvalue()).decode() + '"'

    out = _PNG.sub(webp, svg)
    (OUT / "figure.svg").write_text(out, encoding="utf-8")
    body = layers[0].convert("RGBA").crop(HEAD_BOX)
    side = max(body.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(body, ((side - body.width) // 2, 0))
    sq.resize((256, 256), Image.LANCZOS).save(OUT / "head.png", optimize=True)
    print(f"figure.svg {len(svg.encode())} -> {len(out.encode())} bytes; {len(layers)} layers; head.png 256 px")


if __name__ == "__main__":
    main(sys.argv[1])
