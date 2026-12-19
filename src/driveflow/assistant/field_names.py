"""Plan 2026-12-19 (F0.3): human names of draft fields. The user never reads an identifier such as ``omega_ref_rad_s``;
SPADE shows "speed reference (rad/s)" / "velocidad de referencia (rad/s)", from a fixed table
(``configs/assistant_field_names.yaml``) and the units of ``configs/plant_catalog.yaml``. Deterministic, no LLM."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
TABLE = REPO / "configs/assistant_field_names.yaml"
CATALOG = REPO / "configs/plant_catalog.yaml"
UNITS = {"N*m": "N·m", "ohm": "Ω"}


@lru_cache(maxsize=1)
def _table() -> dict:
    t = yaml.safe_load(TABLE.read_text(encoding="utf-8"))
    cat = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))["fields"]
    out = {}
    for f, names in t["fields"].items():
        out[f] = {**names, "unit": (cat.get(f) or {}).get("unit")}
    for k, names in t["keys"].items():
        g, key = k.split(".")
        out[k] = {**names, "unit": (((cat.get(g) or {}).get("keys") or {}).get(key) or {}).get("unit")}
    return out


def label(field: str, lang: str = "en", unit: bool = True) -> str:
    e = _table().get(field)
    if not e:
        return field.replace("_", " ")
    u = e.get("unit")
    u = UNITS.get(u, u) if isinstance(u, str) and len(u) <= 8 else None
    name = e.get(lang) or e["en"]
    return f"{name} ({u})" if unit and u else name


@lru_cache(maxsize=1)
def _pattern() -> re.Pattern:
    ids = sorted(_table(), key=len, reverse=True)
    return re.compile(r"`?\b(" + "|".join(re.escape(i) for i in ids) + r")\b`?")


#: "(SPADE default: runner.BUCK_DEFAULT_VOUT_REF_V)" -> "(SPADE default)": where a default comes from in the code is for the
#: trace, not for the user
_CODE_SOURCE = re.compile(r"\b(SPADE default|origin default|origin user|origin suggested|origin derived): [^)\n]*")


def humanize(text: str, lang: str = "en") -> str:
    """Every field identifier in the text is replaced by its human name with its unit; code sources of defaults are
    dropped."""
    if not text:
        return text
    return _pattern().sub(lambda m: label(m.group(1), lang), _CODE_SOURCE.sub(lambda m: m.group(1), text))
