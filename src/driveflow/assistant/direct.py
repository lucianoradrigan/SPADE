"""Round 2026-12-20 (guard ``direct_proposal``): a direct simulation request that SPADE can turn into a proposal by itself.

"Simulate the buck at 12 V for 0.2 s" names one plant and gives values whose units each fit exactly one of the values that
define that plant's experiment (``defining.DEFINING``). Then the operations are known without the model: the plant, the
controller if one is named, and each value as the user wrote it. They go through the same checked tools as the model's
(``update_draft`` checks every number against the user's words; ``propose_experiments`` checks the draft), and the proposal
shows SPADE's template: the user's values marked "tú", the completed ones "nominal" / "por defecto" (D3), one short question.
Nothing is launched: the user confirms as always (D2).

Anything doubtful returns None and the model handles the turn as before: no single plant, a value whose unit fits no field
or two fields, a number without a unit, a range or a step, two controllers, a question, a request to compare, sweep or tune.
"""

from __future__ import annotations

import re

from driveflow.assistant import numbers as nb

_VERB = re.compile(r"\b(simul[aá]\w*|simulate\w*|simulation|corre|correr|c[oó]rrelo|run|lanza\w*|launch|ejecuta\w*|haz una simulaci[oó]n)\b", re.I)
#: "quiero ver el motor DC a 95 rad/s" / "I'd like to see …": a request to simulate only when it gives a value (round 2026-12-21)
#: "… y muéstrame cómo responde" / "… and show me how it responds": asks for the result of the run, not a how-question
_SHOW_RESULT = re.compile(r"\b(y\s+)?(mu[eé]strame|dime|ens[eé][ñn]ame|and\s+show\s+me|and\s+tell\s+me|show\s+me|tell\s+me)\s+(c[oó]mo|how)\s+"
                          r"(responde|reacciona|se\s+comporta|queda|it\s+responds|it\s+reacts|it\s+behaves|it\s+does)\b", re.I)
#: round 2026-12-22 (bank E e39): "necesito el motor … girando a 110 rad/s" / "I need the DC motor spinning at …": a request
#: with values, like "quiero ver"; still only with a quantity and no question word (_NOT_DIRECT)
_SEE = re.compile(r"\b(ver|see|watch|mirar|necesito|quiero|need|want|girando|spinning)\b", re.I)
_NOT_DIRECT = re.compile(
    r"\?|¿|\b(por qu[eé]|why|expl[ií]ca\w*|explain\w*|c[oó]mo|how|qu[eé] es|what is|compar\w*|versus|vs\.?|barrido|sweep|"
    r"var[ií]a\w*|vary|varying|sintoniz\w*|tune|tuning|optimi\w*|objetivo|objective|cada|every|entre|between|desde|from|"
    r"ejemplo|example|mi |my |own|propio|propia)\b", re.I)
#: the controllers a user names, by plant controller id (configs/plant_catalog.yaml)
_CONTROLLER_WORDS = {"PI": r"\bpi\b", "MPC": r"\bmpc\b|predictiv\w*|predictive", "DPC": r"\bdpc\b",
                     "FOC_MTPA": r"\bmtpa\b", "FOC_naive": r"\bnaive\b|i_?d\s*=\s*0"}
#: round 2026-12-21 (F8 of bank D): a value relative to another one ("half the rated speed", "1.2 times", "a quarter of the rated
#: torque", "20 % load", "15 % mayor") is not a value SPADE can set by itself: the model resolves it or asks, as before
_RELATIVE = re.compile(
    r"%|\b(percent|por\s*ciento|porcentaje|double|doble|duplica\w*|twice|triple|tripl\w*|times|veces|\d+(\.\d+)?\s*x|"
    r"(half|halve|mitad|medi[ao]|quarters?|cuartos?|thirds?|tercios?)(?!\s+(de\s+|of\s+)?(un\s+|a\s+)?(segundos?|seconds?)\b)|"
    r"fraction|fracci[oó]n|"
    r"rated|nominal|nominales|faster|slower|r[aá]pido|lento|mayor|menor|higher|lower|more|less|m[aá]s|menos|above|below|"
    r"encima|debajo|increase\w*|decrease\w*|reduce\w*|aumenta\w*|disminu\w*|sube|baja)\b", re.I)
#: names of plants that contain digits ("PMG 132") are not values
_NAME_NUMBERS = re.compile(r"\bpmg\s?132\b|\bv[12]\b", re.I)


def _in_range(v: float, rng) -> bool:
    """Inside the catalog range ({min, min_inclusive, max, max_inclusive}; None: no range)."""
    if not isinstance(rng, dict):
        return True
    lo, hi = rng.get("min"), rng.get("max")
    if lo is not None and (v < lo or (v == lo and rng.get("min_inclusive") is False)):
        return False
    if hi is not None and (v > hi or (v == hi and rng.get("max_inclusive") is False)):
        return False
    return True


def plan(text: str, state) -> list | None:
    """The ``update_draft`` operations of a direct simulation request, or None when the model should handle it."""
    from driveflow.assistant import defining, guardrails as gr, tools
    from driveflow.assistant.draft import field_meta

    t = text or ""
    from driveflow.assistant import guardrails as _g

    t = _SHOW_RESULT.sub(" ", t)
    if _NOT_DIRECT.search(t):
        return None
    if _RELATIVE.search(t):
        return None
    if state.proposal is not None:
        return _edit_plan(t, state)
    if state.mode not in ("undetermined", "question", "configuration"):
        return None
    if not (_VERB.search(t) or (_SEE.search(t) and _g.user_quantities(t))):
        return None
    if tools.not_simulable_in(t) or gr.DC_LINK.search(t):  # a DC-link voltage maps to no defining field
        return None
    rec = tools.recommend_plant(state, t)
    matches = [m for m in (rec.get("matches") or []) if m.get("plant")]
    if len(matches) != 1:
        return None
    plant = matches[0]["plant"]
    fields = defining.DEFINING.get(plant)
    if not fields:
        return None
    controllers = list(matches[0].get("controllers") or [])
    named = [c for c, rx in _CONTROLLER_WORDS.items() if re.search(rx, t, re.I)]
    if len(named) > 1 or (named and named[0] not in controllers):
        return None
    ops: list = [{"op": "set_plant", "plant": plant}]
    if named:
        ops.append({"op": "set_controller", "controller_type": named[0]})
    elif len(controllers) == 1:  # the plant's only controller (VSC: DPC), as _early_propose does
        ops.append({"op": "set_controller", "controller_type": controllers[0]})
    used: set = set()
    for q in nb.extract_quantities(_NAME_NUMBERS.sub(" ", t)):
        if q.role != "value" or q.ambiguous or q.unit is None:
            return None
        if q.unit == "%":  # a percentage is relative to a quantity the user did not state (F8 of bank D)
            return None
        fits = []
        for f in fields:
            fu = field_meta(plant, f).get("unit")
            if fu and fu in nb.UNITS and q.unit in nb.UNITS and nb.UNITS[q.unit][0] == nb.UNITS[fu][0]:
                fits.append((f, fu))
        if len(fits) != 1:
            return None
        (target, unit), value = fits[0], q.value * nb.UNITS[q.unit][1] / nb.UNITS[fits[0][1]][1]
        # in the field's unit (1000 rpm -> 104.72 rad/s); update_draft still checks it against the user's words
        q = nb.Quantity(round(value, 6), unit, q.text)
        if not _in_range(q.value, field_meta(plant, target).get("range")):  # the model names the user's value and asks (F8 u03, u08)
            return None
        if target in used:
            return None
        used.add(target)
        ops.append({"op": "set", "field": target, "value": q.value, "unit": unit, "origin": "user"})
    # D3: a value the user did not give is completed only when SPADE has a representative one (nominal / default in the code);
    # otherwise the user is asked (PMSM current reference: F8 k05 of bank D)
    if any(f not in used and defining.code_default(plant, f) is None for f in fields):
        return None
    return ops


#: round 2026-12-21 (bank D, d39): "make it 145 rad/s instead" with a proposal pending changes one value of it; SPADE records
#: the change and proposes again by itself (the user confirms the new proposal as always, D2)
_EDIT = re.compile(r"\b(make\s+it|change|set|use|instead|rather|en\s+vez|en\s+lugar|mejor|c[aá]mbia\w*|pon(lo|la|le)?|haz(lo|la)|"
                   r"que\s+(sea|dure|tenga)|usa)\b", re.I)
#: another plant or controller named: not an edit of the pending proposal's values
_OTHER_THING = re.compile(r"\b(motor|buck|reductor|vsc|inversor|inverter|pmsm|converter|convertidor|plant|planta|pi|mpc|dpc|mtpa|"
                          r"naive|controller|controlador)\b", re.I)


def _edit_plan(t: str, state) -> list | None:
    from driveflow.assistant import defining
    from driveflow.assistant.draft import field_meta

    plant = state.draft.plant
    fields = defining.DEFINING.get(plant or "")
    if (not fields or state.mode != "configuration" or not _EDIT.search(t) or _OTHER_THING.search(t)
            or len(t.split()) > 14):
        return None
    ops, used = [], set()
    for q in nb.extract_quantities(_NAME_NUMBERS.sub(" ", t)):
        if q.role != "value" or q.ambiguous or q.unit is None or q.unit == "%":
            return None
        fits = [(f, field_meta(plant, f).get("unit")) for f in fields]
        fits = [(f, fu) for f, fu in fits if fu and fu in nb.UNITS and q.unit in nb.UNITS and nb.UNITS[q.unit][0] == nb.UNITS[fu][0]]
        if len(fits) != 1 or fits[0][0] in used:
            return None
        (target, unit) = fits[0]
        value = round(q.value * nb.UNITS[q.unit][1] / nb.UNITS[unit][1], 6)
        if not _in_range(value, field_meta(plant, target).get("range")):
            return None
        used.add(target)
        ops.append({"op": "set", "field": target, "value": value, "unit": unit, "origin": "user"})
    return ops or None
