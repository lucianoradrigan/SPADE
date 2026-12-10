"""Writes docs/assistant/SPADE_MAP.md and SPADE_MAP.json from the code (driveflow.assistant.spade_map; AI-N55 v7).

    python scripts/build_spade_map.py           # regenerate
    python scripts/build_spade_map.py --check   # exit 1 when the committed files are out of date (CI)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from driveflow.assistant import spade_map  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    entries = spade_map.build()
    want = {spade_map.MAP_MD: spade_map.render_md(entries), spade_map.MAP_JSON: spade_map.render_json(entries)}
    if a.check:
        stale = [str(p.relative_to(spade_map.REPO)) for p, txt in want.items() if not p.exists() or p.read_text(encoding="utf-8") != txt]
        if stale:
            print("out of date (run python scripts/build_spade_map.py):", ", ".join(stale))
            return 1
        print("SPADE map up to date")
        return 0
    spade_map.MAP_MD.parent.mkdir(parents=True, exist_ok=True)
    for p, txt in want.items():
        p.write_text(txt, encoding="utf-8")
    counts = {k: sum(e["kind"] == k for e in entries) for k in spade_map.KINDS}
    print(f"wrote {spade_map.MAP_MD.relative_to(spade_map.REPO)} and SPADE_MAP.json: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
