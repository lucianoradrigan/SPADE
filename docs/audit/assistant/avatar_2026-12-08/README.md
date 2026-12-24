# Avatar from phd-radrigan.svg (2026-12-08)

Luciano asked (2026-12-08) to replace the assistant's avatar with his drawing `phd-radrigan.svg` and to animate it while the user asks and while the assistant answers.

## What changed

- `scripts/pack_avatar_svg.py` checks the drawing and writes `assets/assistant/figure.svg` and `head.png`.
  - The drawing is three PNG layers plus vector overlays and its own animation style.
  - The PNG layers are re-encoded as WebP q90: 2.08 MB becomes 0.27 MB. A side-by-side crop showed no visible difference.
  - `head.png` is cut from the body layer, for the chat bubbles.
  - Nothing else in the drawing is changed.
- **The page sets `data-state` on the figure's `<svg>` (`avatar.js`):**
  - `speaking` while the assistant answers (the `talk` class, now 2.6 s);
  - `thinking` while the agent works;
  - `greeting` during the first wave;
  - otherwise `idle`.
- **The drawing's own style animates:**
  - at rest: breathing and blinking;
  - speaking: mouth and both arms;
  - greeting: the left arm.
- **`avatar.css` adds the thinking pose:** the left hand ponders, the right one taps, a slight tilt, faster blinking, and the thought bubble with the seconds counter (as before).
- **The figure is inserted with innerHTML, so it must be inert** (`figure_is_inert`):
  - no script, event handler, foreignObject, `javascript:`, `@import` or `url(`;
  - the only hrefs allowed are PNG or WebP data URIs.
- **G5:** the avatar probe now reads `#blink`, and the figure's pose (`speaking`, `pose_thinking`).

## Evidence (avatar demo page, headless Chrome, 2026-12-08)

`streamlit run scripts/assistant_avatar_demo.py` with `?state=idle`, `?state=thinking` and `?state=idle&speaking=1` (the `speaking` parameter is new).

| State | `data-state` | Computed animations |
|---|---|---|
| idle | idle | body `breathe`, `#blink` `blink`, arms none, mouth none (opacity 0) |
| thinking | thinking | `#arm-left` `rad-ponder`, `#arm-right` `rad-tap`, body `rad-think-tilt`, `#blink` `blink` |
| speaking | speaking | `#arm-left` `gesture`, `#arm-right` `gesture-right`, `#mouth-open` `talk` (opacity 0.72 when sampled) |

Screenshots: `demo_idle.png`, `demo_thinking.png`, `demo_speaking_1.png`. They are covered by `licenses/avatar/LICENSE`.

## Not executed

The release gate G5 (a real assistant turn in the browser) was **not executed**, because the GPU is busy with the retraining and robustness measurements. It should be run before v0.3.1.
