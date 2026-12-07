"""Build src/driveflow/viz/assets/assistant/figure.svg (the animated avatar) from the drawing Luciano supplied
(dr-siete-fiel.svg, 2026-12-07: polygons only, groups body, mouth, eyes, eye-right, arm-left, arm-right).

    python scripts/build_avatar_svg.py <source.svg> [out.svg]

1. Each polygon is simplified (Douglas-Peucker, 1.2 px; no polygon is dropped: dropping the small skin-coloured
   specks darkened the face). 1.8 MB -> about 0.8 MB, visually the same at full size.
2. An underlay is drawn beneath the body: the body has rectangular holes where the eyes, the mouth and the right
   hand sit, and moving those groups would uncover them.
3. The irises get class "iris" (they move when the avatar looks up), and two skin-coloured eyelids (class "lid", open
   by default through transform="scale(1 0)", which the page CSS overrides;
   scaled from 0 to close the eyes) are added above the eyes.
Animation lives in viz/components/radrigan_avatar/avatar.css; nothing here moves."""
import re
import sys
from pathlib import Path

EPS = 1.2
OUT = Path(__file__).resolve().parents[1] / "src/driveflow/viz/assets/assistant/figure.svg"
UNDERLAY = """<g id="underlay" aria-hidden="true">
<rect x="586" y="356" width="146" height="79" fill="#f2a47f"/><rect x="788" y="356" width="129" height="79" fill="#f2a47f"/>
<rect x="653" y="546" width="204" height="73" fill="#45303c"/><rect x="808" y="878" width="422" height="310" fill="#a77ee0"/>
<rect x="352" y="896" width="56" height="290" fill="#9a6fd6"/>
</g>
"""
#: eyelids over the eye whites (left 603-680 x 377-406, right 791-867 x 373-404), closed = scaleY(1)
LIDS = """<g id="lids" aria-hidden="true">
<g class="lid" transform="scale(1 0)"><path d="M597 364Q641 352 687 364V395Q642 412 597 395Z" fill="#f2a47f"/><path d="M597 395Q642 412 687 395" fill="none" stroke="#35283d" stroke-width="4" stroke-linecap="round"/></g>
<g class="lid" transform="scale(1 0)"><path d="M785 362Q829 350 873 362V393Q829 410 785 393Z" fill="#f2a47f"/><path d="M785 393Q829 410 873 393" fill="none" stroke="#35283d" stroke-width="4" stroke-linecap="round"/></g>
</g>
"""
IRIS_FILLS = ("#2d142f", "#190d23", "#0d0819")


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** 0.5 or 1e-9
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            x, y = pts[i]
            d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / n
            if d > best:
                best, bi = d, i
        if best > eps:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def fmt(v):
    return str(int(v)) if v == int(v) else f"{v:.1f}"


def simplify(d):
    out = []
    for sub in re.findall(r"M[^MZ]*Z?", d):
        nums = list(map(float, re.findall(r"-?\d+(?:\.\d+)?", sub)))
        pts = list(zip(nums[0::2], nums[1::2]))
        if len(pts) < 3:
            continue
        x0, y0 = pts[0]  # a closed polygon: split at the point farthest from the start
        k = max(range(len(pts)), key=lambda i: (pts[i][0] - x0) ** 2 + (pts[i][1] - y0) ** 2)
        q = rdp(pts[: k + 1], EPS)[:-1] + rdp(pts[k:] + [pts[0]], EPS)[:-1]
        if len(q) >= 3:
            out.append("M" + "L".join(f"{fmt(x)} {fmt(y)}" for x, y in q) + "Z")
    return "".join(out)


def build(src: str) -> str:
    s = re.sub(r' d="([^"]*)"', lambda m: f' d="{simplify(m.group(1))}"', src)
    s = re.sub(r'<svg [^>]*>', '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1312 1199" class="rad-svg-figure" aria-hidden="true">', s, count=1)
    s = s.replace('<g id="body">', UNDERLAY + '<g id="body">', 1)

    def tag_iris(m):
        seg = m.group(0)
        for f in IRIS_FILLS:
            seg = seg.replace(f'<path fill="{f}"', f'<path class="iris" fill="{f}"')
        return seg
    s = re.sub(r'<g id="(eyes|eye-right)">.*?</g>', tag_iris, s, flags=re.S)
    i = s.index("</g>", s.index('<g id="eye-right">')) + len("</g>")
    return s[:i] + "\n" + LIDS + s[i:]


if __name__ == "__main__":
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    text = build(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for g in ("underlay", "body", "mouth", "eyes", "eye-right", "lids", "arm-left", "arm-right"):
        assert f'id="{g}"' in text, g
    out.write_text(text, encoding="utf-8")
    print(f"{out}: {len(text)} bytes")
