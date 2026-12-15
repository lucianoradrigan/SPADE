"""Relative values of a request, resolved in Python (PLAN_V040 A3; AI-N62).

"Half the rated speed", "80 % of nominal speed", "1.2 times faster than nominal", "a quarter of the rated torque",
"al doble de la velocidad nominal", "tres cuartos del par nominal": the user gives a factor of the motor's rating, not a
number. Before this module nothing could record it: the draft's ledger accepts only numbers the user wrote, so a value the
model computed (600 rad/s for "double") was refused, and the model then proposed the default (AI-N62).

``find(text)`` returns each (kind, factor, phrase) of the text: kind is "speed" or "torque" (a load is a torque), factor a
plain number. The draft resolves a factor with its plant's stock rating (``Draft.rated_speed`` / ``rated_torque``, from
``describe_plant``) and accepts the value with the user's phrase as its origin (``Ledger.relative_of_rated``). Nothing here
reads the model's text. A phrase this module does not recognise is not resolved: the model asks the user.

Rules (each needs a rating word, "rated" / "nominal", within the phrase's window, so "50 % noise" or "half a second" never
match):
- words: half / mitad / media (0.5); a quarter / un cuarto (0.25); three quarters / tres cuartos (0.75);
  a third / un tercio (1/3), two thirds / dos tercios (2/3) (pipeline engine, B3);
  twice / double / doble (2); triple / three times / tres veces (3);
- numbers: "N times" / "N veces" / "N x" (N); "N %" / "N percent" / "N por ciento" (N / 100);
- "at rated speed" / "a la velocidad nominal" (1);
- the kind is the first speed or torque word after the factor (else before it): speed / velocidad / faster / rápido;
  torque / par / load / carga.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_NUM = r"(\d+(?:[.,]\d+)?)"
_WORDS = [
    (re.compile(r"\bthree\s+quarters\b|\btres\s+cuartos\b", re.I), 0.75),
    (re.compile(r"\b(?:a|one)\s+quarter\b|\bun\s+cuarto\b", re.I), 0.25),
    (re.compile(r"\btwo\s+thirds\b|\bdos\s+tercios\b", re.I), 2 / 3),
    (re.compile(r"\b(?:a|one)\s+third\b|\bun\s+tercio\b", re.I), 1 / 3),
    (re.compile(r"\bhalf\b|\bmitad\b|\bmedia\b", re.I), 0.5),
    (re.compile(r"\btwice\b|\bdouble\b|\bdoble\b", re.I), 2.0),
    (re.compile(r"\btriple\b|\bthree\s+times\b|\btres\s+veces\b", re.I), 3.0),
]
_TIMES = re.compile(_NUM + r"\s*(?:x|times|veces)\b", re.I)
_PCT = re.compile(_NUM + r"\s*(?:%|percent\b|por\s*ciento\b)", re.I)
_FULL_TORQUE = re.compile(r"\bfull\s+rated[- ]torque\b|\bpar\s+nominal\s+completo\b", re.I)  # pipeline engine, B3
_AT_RATED = re.compile(r"\bat\s+(?:the\s+|its\s+)?(?:rated|nominal)\s+speed\b|\ba\s+(?:la\s+|su\s+)?velocidad\s+nominal\b", re.I)
_RATING = re.compile(r"\b(rated|nominal(?:es)?)\b", re.I)
_SPEED = re.compile(r"\b(speed|velocidad|faster|r[aá]pido)\b", re.I)
_TORQUE = re.compile(r"\b(torque|par|load|carga)\b", re.I)
AFTER, BEFORE = 60, 40


@dataclass(frozen=True)
class Relative:
    kind: str  # "speed" or "torque"
    factor: float
    phrase: str


def _kind(text: str, start: int, end: int) -> str | None:
    after = text[end:end + AFTER]
    s, t = _SPEED.search(after), _TORQUE.search(after)
    if s or t:
        return "speed" if s and (not t or s.start() < t.start()) else "torque"
    before = text[max(0, start - BEFORE):start]
    s = [m.end() for m in _SPEED.finditer(before)]
    t = [m.end() for m in _TORQUE.finditer(before)]
    if s or t:
        return "speed" if (max(s) if s else -1) > (max(t) if t else -1) else "torque"
    return None


#: "30 % load" / "carga del 30 %": a percentage of the load is a share of the rated torque even without "rated" (only when the
#: caller asks for it: load_percent=True; the pipeline engine does, the agent's prefill keeps its earlier rule)
_LOAD_PCT = re.compile(_NUM + r"\s*(?:%|percent\b|por\s*ciento\b)\s+(?:of\s+)?(?:load|de\s+carga)\b|\bcarga\s+(?:del?\s+)?" + _NUM + r"\s*%", re.I)


def find(text: str, load_percent: bool = False) -> list:
    """Each relative value of the text (in order), with its kind, factor and the phrase it came from."""
    text = text or ""
    spans = []
    if load_percent:
        spans += [(m.start(), m.end(), float((m.group(1) or m.group(2)).replace(",", ".")) / 100.0, "torque", True) for m in _LOAD_PCT.finditer(text)]
    for rx, factor in _WORDS:
        spans += [(m.start(), m.end(), factor) for m in rx.finditer(text)]
    spans += [(m.start(), m.end(), float(m.group(1).replace(",", "."))) for m in _TIMES.finditer(text)]
    spans += [(m.start(), m.end(), float(m.group(1).replace(",", ".")) / 100.0) for m in _PCT.finditer(text)]
    spans += [(m.start(), m.end(), 1.0, "speed") for m in _AT_RATED.finditer(text)]
    spans += [(m.start(), m.end(), 1.0, "torque") for m in _FULL_TORQUE.finditer(text)]  # the phrase names its own kind
    out, taken = [], []
    for start, end, factor, *own in sorted((*x, None, False)[:5] if len(x) == 3 else ((*x, False) if len(x) == 4 else x) for x in spans):
        if any(a < end and start < b for a, b in taken):  # "three quarters" is not also "a quarter"
            continue
        window = text[max(0, start - BEFORE):end + AFTER]
        if (not own[1] and not _RATING.search(window)) or factor <= 0:
            continue
        kind = own[0] or _kind(text, start, end)
        if kind is None:
            continue
        taken.append((start, end))
        out.append(Relative(kind, factor, text[start:end]))
    return out


#: the draft field each kind sets on a DC plant
FIELD = {"speed": "omega_ref_rad_s", "torque": "load_torque_nm"}


@dataclass
class Resolved:
    field: str
    value: float
    unit: str
    phrase: str


@dataclass
class Unresolved:
    phrase: str
    why: str  # "no rating to resolve it" / "beyond the motor's speed limit 400"


def resolve(text: str, described: dict, taken: set | frozenset = frozenset(), load_percent: bool = False) -> tuple[list, list]:
    """The single resolver of relative values (Luciano 2026-12-15), shared by the agent's prefill (prefill.ops_for) and the
    pipeline's extractor: each phrase of ``find(text)`` becomes factor x the stock motor's rating from ``describe_plant``
    (``described``), or stays unresolved when the plant has no such field or rating, the field is already ``taken``, or the
    value is beyond the motor's limit. The draft accepts a resolved value only through Ledger.relative_of_rated."""
    stock = described.get("stock_motor") or {}
    names = {f["name"] for f in described.get("fields") or []}
    used, done, left = set(taken), [], []
    for r in find(text, load_percent=load_percent):
        field = FIELD[r.kind]
        key = {"speed": "omega", "torque": "torque"}[r.kind]
        rated = (stock.get("nominal_values") or {}).get(key)
        limit = (stock.get("limits") or {}).get(key)
        if field not in names or field in used or rated is None:
            left.append(Unresolved(r.phrase, "no rating to resolve it"))
            continue
        value = round(r.factor * float(rated), 6)
        if limit is not None and value > float(limit):
            left.append(Unresolved(r.phrase, f"beyond the motor's {r.kind} limit {limit:g}"))
            continue
        used.add(field)
        done.append(Resolved(field, value, "rad/s" if r.kind == "speed" else "N*m", r.phrase))
    return done, left
