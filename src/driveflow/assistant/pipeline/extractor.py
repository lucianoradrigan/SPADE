"""Stage 2 of the pipeline engine: the extractor (PLAN_V040 B3; ``docs/assistant/DESIGN_pipeline.md`` §1.3).

Python first:
- quantities and units come from ``numbers.extract_quantities``;
- relative values come from ``relative.find`` (A3), resolved with the plant's stock rating;
- each quantity goes to the plant field its unit fits; a tie is broken by the field's words near the number;
- controllers come from their names;
- the plant comes from the router's plant words.

The LLM is used only for quantities Python could not place, under a JSON schema ``{values: [{text, field}]}``:
- ``text`` must be a span of the user's text;
- ``field`` must be one of the plant's fields;
- the number is parsed again by Python from ``text``, never taken from the model.

Every value then reaches the draft through ``update_draft``, where the ledger checks it against the user's words (golden
rule). Nothing here writes to the draft.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

#: controller words -> controller_type (every name the catalog uses, and their usual wordings)
CONTROLLER_WORDS = [
    (re.compile(r"\bmtpa\b|max(imum)?\s+torque\s+per\s+amp|m[aá]ximo\s+par\s+por\s+amp", re.I), "FOC_MTPA"),
    (re.compile(r"\bnaive\b|\bfoc\s+simple\b|\bsimple\s+foc\b|\bi_?d\s*=\s*0\b|\bfoc\s+naive\b", re.I), "FOC_naive"),
    (re.compile(r"\bmpc\b|model\s+predictive|predictiv[eo]", re.I), "MPC"),
    (re.compile(r"\bdpc\b|direct\s+power\s+control|control\s+directo\s+de\s+potencia", re.I), "DPC"),
    (re.compile(r"\bpi\b(?!\w)|\bpi[- ]controll?ed\b|\bpi\s+loop\b|lazo\s+pi\b", re.I), "PI"),
]
#: words that pick a field when the unit fits several (looked for in a window around the number)
FIELD_WORDS = {  # (pattern, weight)
    "buck_vout_ref_v": [(r"out(put)?|vout|salida|deliver|entreg\w*|regulat\w*", 1.0)],
    "buck_vin_v": [(r"\bin(put)?\b|vin|entrada|from|desde|fed|alimenta\w*", 1.0)],
    "buck_load_step_ohm": [(r"step|escal[oó]n", 1.5)],
    "buck_load_step_time_s": [(r"step|escal[oó]n", 1.0)],
    "load_resistance_ohm": [(r"load|carga", 1.0)],
    "load_torque_nm": [(r"load|carga", 1.0)],
    "torque_ref_nm": [(r"reference|referencia|torque control|control de par", 1.2)],
    "dc_supply_v": [(r"supply|fed|alimentad\w*|bus|voltage|tensi[oó]n", 1.0)],
    "electrical_noise_pct": [(r"electric\w*|el[eé]ctric\w*", 1.0), (r"noise|ruido", 0.5)],
    "mechanical_noise_pct": [(r"mechanic\w*|mec[aá]nic\w*", 1.5)],
    "reference_magnitude_v": [(r"reference|referencia|magnitud\w*", 1.0)],
    "vsc_voltage_limit_v": [(r"limit|l[ií]mite", 1.5)],
    "duration_s": [(r"\bfor\b|durante|simulation|simulaci[oó]n|dure|duration|duraci[oó]n|run\b|corrida", 1.0)],
}
#: fields that take a unit-less or ambiguous number only with their words (never by unit alone)
_NO_LOAD = re.compile(r"\b(no load|without load|unloaded|sin carga|en vac[ií]o)\b", re.I)
WINDOW = 40


@dataclass
class Extraction:
    plant: str | None = None
    controller: str | None = None
    values: list = field(default_factory=list)  # {field, value, unit, text, form, source}
    left: list = field(default_factory=list)  # {text, why}
    ambiguities: list = field(default_factory=list)  # {quantity, question}
    llm_calls: int = 0

    def asks(self) -> bool:
        return bool(self.left or self.ambiguities)


def controller_in(text: str, controllers: list) -> str | None:
    for rx, name in CONTROLLER_WORDS:
        if name in controllers and rx.search(text):
            return name
    return None


def _fits(q, f) -> float | None:
    from driveflow.assistant import numbers as nb

    if not f.get("unit") or not q.unit:
        return None
    try:
        return nb.to_si(q.value, q.unit, f["unit"])
    except Exception:  # noqa: BLE001 -- the unit does not convert to this field's
        return None


def _score(text: str, start: int, end: int, name: str) -> float:
    """How strongly the field's words point at the number at [start, end): closer words score higher."""
    best = 0.0
    for pattern, weight in FIELD_WORDS.get(name, []):
        for m in re.finditer(pattern, text, re.I):
            dist = start - m.end() if m.end() <= start else (m.start() - end if m.start() >= end else 0)
            if 0 <= dist <= WINDOW:
                best = max(best, weight * (WINDOW + 1 - dist))
    return best


def _hz(q, f) -> float | None:
    """A grid frequency in Hz for an angular-frequency field (2 pi f)."""
    import math

    if q.unit and q.unit.lower() == "hz" and f["name"] == "reference_omega_rad_s":
        return 2 * math.pi * q.value
    return None


#: a change of a value without the value ("make it faster"): asked, never guessed
_NO_VALUE_CHANGE = re.compile(r"\b(faster|slower|quicker|more|less|higher|lower|m[aá]s r[aá]pido|m[aá]s lento|m[aá]s velocidad|"
                              r"menos velocidad|m[aá]s alto|m[aá]s bajo)\b", re.I)


def extract(text: str, plant: str | None, described: dict | None = None, client=None, seed: int = 0) -> Extraction:
    """Values of ``text`` for ``plant`` (``described`` = tools.describe_plant output). No draft change."""
    from driveflow.assistant import guardrails, numbers as nb, relative

    ex = Extraction(plant=plant)
    if plant is None or described is None:
        ex.left += [{"text": q.text, "why": "no plant yet"} for q in nb.extract_quantities(text) if q.unit]
        return ex
    fields = [f for f in described["fields"] if f.get("unit") and f["name"] not in ("seed",)]
    ex.controller = controller_in(text, described.get("controllers") or [])
    stock = described.get("stock_motor") or {}
    used: set = set()

    # 1. relative values (A3): resolved with the stock motor's rating, refused beyond its limits
    spans = []
    for r in relative.find(text):
        spans.append(r.phrase)
        fname = relative.FIELD[r.kind]
        key = {"speed": "omega", "torque": "torque"}[r.kind]
        rated = (stock.get("nominal_values") or {}).get(key)
        limit = (stock.get("limits") or {}).get(key)
        if fname not in {f["name"] for f in fields} or rated is None:
            ex.left.append({"text": r.phrase, "why": "no rating to resolve it"})
            continue
        value = round(r.factor * float(rated), 6)
        if limit is not None and value > float(limit):
            ex.left.append({"text": r.phrase, "why": f"beyond the motor's {r.kind} limit {limit}"})
            continue
        used.add(fname)
        ex.values.append({"field": fname, "value": value, "unit": "rad/s" if r.kind == "speed" else "N*m", "text": r.phrase,
                          "form": "relative", "source": "rule:relative"})
    # relative phrases the module does not resolve ("half its rated current"): asked, never guessed
    for m in re.finditer(r"\b(half|twice|double|a quarter|a third|\d+(?:[.,]\d+)?\s*%|mitad|doble|triple|un cuarto|un tercio)\b[^.,;]{0,30}"
                         r"\b(rated|nominal)\b", text, re.I):
        if not any(m.group(0).lower().startswith(p.lower()) or p.lower() in m.group(0).lower() for p in spans):
            ex.left.append({"text": m.group(0), "why": "no rating to resolve it"})
            spans.append(m.group(0))

    # 2. absolute quantities
    for q in nb.extract_quantities(text):
        if any(q.text in p or p.startswith(q.text) for p in spans):
            continue  # "45 %" of "45 % of nominal speed": already handled as relative (or asked)
        if not q.unit:
            ex.left.append({"text": q.text, "why": "no unit: which field?"})
            continue
        m = re.search(re.escape(q.text), text)
        start, end = (m.start(), m.end()) if m else (0, 0)
        cands = []
        for f in fields:
            si = _fits(q, f) if _hz(q, f) is None else _hz(q, f)
            if si is None or f["name"] in used:
                continue
            cands.append((_score(text, start, end, f["name"]), f["name"], si, f["unit"]))
        if not cands:
            ex.left.append({"text": q.text, "why": "no field of this plant takes this unit"})
            continue
        cands.sort(key=lambda c: -c[0])
        if len(cands) > 1 and cands[0][0] == cands[1][0]:
            ex.left.append({"text": q.text, "why": "fits several fields: " + ", ".join(c[1] for c in cands)})
            continue
        _s, fname, si, funit = cands[0]
        used.add(fname)
        ex.values.append({"field": fname, "value": round(si, 6), "unit": funit, "text": q.text, "form": "absolute", "source": "rule:numbers"})

    # 3. "no load" is a value: load torque 0
    if _NO_LOAD.search(text) and "load_torque_nm" in {f["name"] for f in fields} and "load_torque_nm" not in used:
        ex.values.append({"field": "load_torque_nm", "value": 0.0, "unit": "N*m", "text": _NO_LOAD.search(text).group(0),
                          "form": "absolute", "source": "rule:no_load"})

    if not ex.values and not ex.left and _NO_VALUE_CHANGE.search(text) and not nb.extract_quantities(text):
        ex.left.append({"text": _NO_VALUE_CHANGE.search(text).group(0), "why": "no value given"})

    # 4. ambiguous basis of an AC voltage (the agent's existing rule)
    q = guardrails.ambiguous_basis(text)
    if q:
        ex.ambiguities.append({"quantity": q, "question": "peak or RMS, phase or line"})
        ex.values = [v for v in ex.values if v["text"] != q.replace(" ", "") and not q.startswith(v["text"].split()[0] + " ")]

    # 5. the LLM only for what is left with a unit Python could not place
    leftovers = [x for x in ex.left if x["why"].startswith("fits several") or x["why"].startswith("no unit")]
    if client is not None and leftovers:
        _llm_place(ex, text, leftovers, fields, client, seed)
    return ex


SCHEMA = {"type": "object", "properties": {"values": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "field": {"type": "string"}}, "required": ["text", "field"], "additionalProperties": False}}},
    "required": ["values"], "additionalProperties": False}


def _llm_place(ex: Extraction, text: str, leftovers: list, fields: list, client, seed: int) -> None:
    from driveflow.assistant import numbers as nb
    from driveflow.assistant.pipeline import structured

    names = [f["name"] for f in fields]
    schema = json.loads(json.dumps(SCHEMA))
    schema["properties"]["values"]["items"]["properties"]["field"]["enum"] = names + ["unknown"]
    desc = "\n".join(f"- {f['name']} ({f.get('unit')}): {str(f.get('description', ''))[:100]}" for f in fields)
    msgs = [{"role": "system", "content": "You place quantities of a user's request into simulation fields. Copy each quantity's text "
             "exactly as the user wrote it. Use 'unknown' when the request does not say which field it is. JSON only."},
            {"role": "user", "content": f"Fields:\n{desc}\nRequest:\n{text}\nQuantities to place: "
             + ", ".join(x["text"] for x in leftovers)}]
    for _ in range(2):
        ex.llm_calls += 1
        try:
            got = json.loads(structured.ask(client, msgs, schema, seed=seed))["values"]
        except (ValueError, KeyError, TypeError):
            continue
        for item in got:
            t, fname = str(item.get("text", "")), item.get("field")
            match = next((x for x in leftovers if x["text"] == t), None)
            if match is None or fname not in names or t not in text:
                continue  # not a span of the user's text, or not a field: ignored
            q = next((q for q in nb.extract_quantities(t)), None)
            f = next(f for f in fields if f["name"] == fname)
            si = _fits(q, f) if q is not None else None
            if si is None or fname in {v["field"] for v in ex.values}:
                continue
            ex.left.remove(match)
            ex.values.append({"field": fname, "value": round(si, 6), "unit": f["unit"], "text": t, "form": "absolute", "source": "llm"})
        return
