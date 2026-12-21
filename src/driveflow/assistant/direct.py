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
_SEE = re.compile(r"\b(ver|see|watch|mirar)\b", re.I)
_NOT_DIRECT = re.compile(
    r"\?|¿|\b(por qu[eé]|why|expl[ií]ca\w*|explain\w*|c[oó]mo|how|qu[eé] es|what is|compar\w*|versus|vs\.?|barrido|sweep|"
    r"var[ií]a\w*|vary|varying|sintoniz\w*|tune|tuning|optimi\w*|objetivo|objective|cada|every|entre|between|desde|from|"
    r"ejemplo|example|mi |my |own|propio|propia)\b", re.I)
#: the controllers a user names, by plant controller id (configs/plant_catalog.yaml)
_CONTROLLER_WORDS = {"PI": r"\bpi\b", "MPC": r"\bmpc\b|predictiv\w*|predictive", "DPC": r"\bdpc\b",
                     "FOC_MTPA": r"\bmtpa\b", "FOC_naive": r"\bnaive\b|i_?d\s*=\s*0"}
_LOAD_WORD = re.compile(r"\b(carga|load)\b", re.I)
#: names of plants that contain digits ("PMG 132") are not values
_NAME_NUMBERS = re.compile(r"\bpmg\s?132\b|\bv[12]\b", re.I)


def plan(text: str, state) -> list | None:
    """The ``update_draft`` operations of a direct simulation request, or None when the model should handle it."""
    from driveflow.assistant import defining, guardrails as gr, tools
    from driveflow.assistant.draft import LOAD_FIELD, field_meta

    t = text or ""
    from driveflow.assistant import guardrails as _g

    t = _SHOW_RESULT.sub(" ", t)
    if not (_VERB.search(t) or (_SEE.search(t) and _g.user_quantities(t))) or _NOT_DIRECT.search(t):
        return None
    if state.proposal is not None or state.mode not in ("undetermined", "question", "configuration"):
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
        if q.unit == "%":
            if LOAD_FIELD not in fields or not _LOAD_WORD.search(t):
                return None
            target, unit = LOAD_FIELD, "%"
        else:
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
        if target in used:
            return None
        used.add(target)
        ops.append({"op": "set", "field": target, "value": q.value, "unit": unit, "origin": "user"})
    return ops
