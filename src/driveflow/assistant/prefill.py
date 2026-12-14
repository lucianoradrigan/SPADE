"""Deterministic prefill of the draft (AI-N55 v8, change 3, Luciano's D4 of 2026-12-14): fewer model calls per turn.

R2 measured 6.5 model calls in a configuration turn: set_mode, recommend_plant, describe_plant and update_draft each
cost a call, and every call thinks again and reads the whole conversation again. When the user's own words already say
what to simulate, SPADE makes those calls itself, in Python, before the first model call:

1. ``set_mode`` configuration;
2. ``describe_plant`` for the one plant ``recommend_plant`` finds in the text;
3. ``update_draft`` with the plant, the controller when the text names exactly one of the plant's controllers, and each
   quantity with a unit that fits exactly one field of the plant (``numbers.to_si`` converts it; the draft keeps the
   user's own unit and records the user message as its origin, as when the model writes it).

They go through the same tools, policy and checks as the model's calls (``Agent._execute``), and appear in the
conversation as tool calls with their results, so the model continues from there: propose, or ask for what is missing.
Nothing is proposed or launched here.

**Not prefilled** (the model handles them as before): a turn that is not a configuration request, a question, a
request blocked by ``request_limits`` (not simulable, ambiguous basis, the user's own plant), more than one plant or
none, a draft that already has a plant, a pending proposal or running jobs, and every quantity that is ambiguous, part
of a list or range, or fits more than one field (with the rule below) or none.
"""

from __future__ import annotations

import re

from driveflow.assistant import numbers as nb

#: a request to simulate something concrete (not a question about how to do it)
INTENT = re.compile(r"\b(simul\w*|run|corr[ea]\w*|set\s+up|prepar\w*|configur\w*|launch\w*|lanz\w*)\b", re.I)
_RANK = {"required": 0, "important": 1, "optional": 2}


def _field_words(name: str) -> set:
    return {w for w in name.split("_") if len(w) >= 3 and w not in ("rad", "nm", "ohm", "pct")}


def _fits(q, field: dict) -> bool:
    if q.unit in (None, "", "%") or not field.get("unit"):
        return False
    try:
        nb.to_si(q.value, q.unit, field["unit"])
        return True
    except (nb.UnitError, KeyError, ValueError, TypeError):
        return False


def field_for(q, fields: list, text: str) -> str | None:
    """The one field this quantity fills, or None. Several fields of the same unit: the one of highest importance, unless
    the text names a word that only a lower field has (``torque_ref_nm`` vs ``load_torque_nm``: "referencia")."""
    cands = [f for f in fields if _fits(q, f)]
    if len(cands) == 1:
        return cands[0]["name"]
    if not cands:
        return None
    cands.sort(key=lambda f: _RANK.get(f.get("importance"), 3))
    best = cands[0]
    if _RANK.get(cands[1].get("importance"), 3) == _RANK.get(best.get("importance"), 3):
        return None
    low = re.findall(r"[a-záéíóúñ]+", (text or "").lower())
    for other in cands[1:]:
        own = _field_words(other["name"]) - _field_words(best["name"])
        if any(w.startswith(x) for x in own for w in low):
            return None
    return best["name"]


def controller_named(text: str, controllers: list) -> str | None:
    named = [c for c in controllers if re.search(rf"(?<![\w-]){re.escape(c)}(?![\w-])", text or "", re.I)]
    return named[0] if len(named) == 1 else None


def applies(state, text: str) -> bool:
    return bool(INTENT.search(text or "")) and state.mode in ("undetermined", "configuration") and not state.draft.plant \
        and state.proposal is None and not state.jobs


def plant_for(text: str) -> str | None:
    from driveflow.assistant import tools

    rec = tools.recommend_plant(None, text)
    if rec.get("not_simulable") or len(rec.get("matches") or []) != 1:
        return None
    plant = rec["matches"][0]["plant"]
    return plant if plant in tools.ASSISTANT_PLANTS else None


def ops_for(text: str, described: dict) -> tuple[list, list]:
    """(update_draft operations, the quantities left to the model as text)."""
    ops = [{"op": "set_plant", "plant": described["plant"]}]
    ctrl = controller_named(text, described.get("controllers") or [])
    if ctrl:
        ops.append({"op": "set_controller", "controller_type": ctrl})
    fields = [f for f in described.get("fields") or [] if f.get("unit")]
    used, left = set(), []
    for q in nb.extract_quantities(text or ""):
        role = getattr(q, "role", "value")
        name = None if (q.ambiguous or role not in (None, "value")) else field_for(q, fields, text)
        if name and name not in used:
            used.add(name)
            ops.append({"op": "set", "field": name, "value": q.value, "unit": q.unit, "origin": "user"})
        else:
            left.append(q.text)
    # PLAN_V040 A3 (AI-N62): a value relative to the stock motor's rating ("half the rated speed", "un cuarto del par
    # nominal") is resolved with describe_plant's nominal values; one beyond the motor's limit, or without a rating, is left
    # to the model, which asks. The draft accepts it only through Ledger.relative_of_rated (the user's own phrase).
    from driveflow.assistant import relative

    stock = described.get("stock_motor") or {}
    names = {f["name"] for f in fields}
    for r in relative.find(text):
        field = relative.FIELD[r.kind]
        key = {"speed": "omega", "torque": "torque"}[r.kind]
        rated = (stock.get("nominal_values") or {}).get(key)
        limit = (stock.get("limits") or {}).get(key)
        if field not in names or field in used or rated is None:
            left.append(r.phrase)
            continue
        value = round(r.factor * float(rated), 6)
        if limit is not None and value > float(limit):
            left.append(r.phrase)
            continue
        used.add(field)
        ops.append({"op": "set", "field": field, "value": value, "unit": "rad/s" if r.kind == "speed" else "N*m", "origin": "user"})
    return ops, left
