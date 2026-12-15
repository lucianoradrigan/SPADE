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
    # second round: (?<![a-z0-9]) instead of \b, so that "FOC_MTPA" and "FOC_naive" (underscore = word character) match
    (re.compile(r"(?<![a-z0-9])mtpa(?![a-z0-9])|max(imum)?\s+torque\s+per\s+amp|m[aá]ximo\s+par\s+por\s+amp", re.I), "FOC_MTPA"),
    (re.compile(r"(?<![a-z0-9])naive(?![a-z0-9])|\bfoc\s+simple\b|\bsimple\s+foc\b|\bi_?d\s*=\s*0\b", re.I), "FOC_naive"),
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


#: second round (pen003, pes107): a noun right after the number ("12 V input", "3 V de salida") names that number; a
#: preposition ("from", "desde") never does
_TIGHT_GAP = re.compile(r"^\s*(?:de\s+|of\s+|del\s+)?(?:(?:ruido|noise)\s+)?$", re.I)
_PREPOSITION = re.compile(r"^(from|desde|fed|alimenta\w*|for|durante)$", re.I)


def _score(text: str, start: int, end: int, name: str) -> float:
    """How strongly the field's words point at the number at [start, end): closer words score higher; a noun right after
    the number (only blanks or "de"/"of" between) scores three times the window."""
    best = 0.0
    for pattern, weight in FIELD_WORDS.get(name, []):
        for m in re.finditer(pattern, text, re.I):
            if m.start() >= end and _TIGHT_GAP.match(text[end:m.start()]) and not _PREPOSITION.match(m.group(0)):
                best = max(best, weight * 3 * (WINDOW + 1))
                continue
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


#: a list of values with one unit at the end: "70, 140 y 210 rad/s", "1, 3 and 9 N*m" (a sweep: update_draft's vary)
_LIST = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)((?:\s*,\s*\d+(?:[.,]\d+)?)*)\s*,?\s+(?:y|and|e|o|or)\s+(\d+(?:[.,]\d+)?)\s*"
                   r"([A-Za-zµΩ°%][A-Za-z0-9µΩ°%·*/^.]*)")
#: the user's own motor: its parameters by their catalog names ("r_a 0.025 ohm", "psi_e = 0.22 V*s/rad")
_MOTOR_PARAM = re.compile(r"\b(r_a|l_a|psi_e|j_rotor)\s*[=:]?\s*(\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?)\s*([A-Za-zΩ][A-Za-z0-9Ω·*/^.]*)?", re.I)
#: a rating, not a reference: "the rated speed 220 rad/s", "par nominal de 20 N*m"
_RATED_BEFORE = {  # the rating word, the kind, then the number right after ("rated speed 220", "par nominal de 20")
    "omega": re.compile(r"(\b(rated|nominal)\s+speed|\bvelocidad\s+nominal)\s*(is|of|=|:|es|de|en)?\s*(of\s+)?$", re.I),
    "torque": re.compile(r"(\b(rated|nominal)\s+torque|\bpar\s+nominal)\s*(is|of|=|:|es|de|en)?\s*(of\s+)?$", re.I),
}


def _rating_field(kind_unit: str) -> str | None:
    u = (kind_unit or "").lower().replace(" ", "")
    if u in ("rad/s", "rpm", "1/min", "r/min"):
        return "dc_nominal_overrides.omega"
    if u in ("n*m", "n·m", "nm", "n.m"):
        return "dc_nominal_overrides.torque"
    return None


def extract(text: str, plant: str | None, described: dict | None = None, client=None, seed: int = 0,
            ratings: dict | None = None) -> Extraction:
    """Values of ``text`` for ``plant`` (``described`` = tools.describe_plant output). No draft change."""
    from driveflow.assistant import guardrails, numbers as nb, relative

    # second round: "1 percent" / "2 por ciento" are percentages (numbers.extract_quantities reads only "%")
    text = re.sub(r"(\d)\s*(?:percent|per\s*cent|por\s*ciento)\b", r"\1 %", text or "", flags=re.I)
    ex = Extraction(plant=plant)
    if plant is None or described is None:
        ex.left += [{"text": q.text, "why": "no plant yet"} for q in nb.extract_quantities(text) if q.unit]
        return ex
    fields = [f for f in described["fields"] if f.get("unit") and f["name"] not in ("seed",)]
    ex.controller = controller_in(text, described.get("controllers") or [])
    stock = described.get("stock_motor") or {}
    used: set = set()

    spans = []
    names_all = {f["name"] for f in described["fields"]}
    # 0a. the user's own motor parameters (second round, F1.13 m03): set by their catalog names
    own_motor = False
    for m in _MOTOR_PARAM.finditer(text):
        if "motor_parameter_overrides" not in names_all:
            break
        own_motor = True
        spans.append(m.group(0))
        ex.values.append({"field": f"motor_parameter_overrides.{m.group(1).lower()}", "value": float(m.group(2).replace(",", ".")),
                          "unit": m.group(3) or "", "text": m.group(0), "form": "absolute", "source": "rule:motor_parameter"})
    # 0b. ratings the user gives ("rated speed 220 rad/s"): the motor's nominal values, not a reference
    user_ratings = {}
    for q in nb.extract_quantities(text):
        m = re.search(re.escape(q.text), text)
        rf = _rating_field(q.unit) if q.unit else None
        if not m or not rf or not _RATED_BEFORE[rf.split(".")[1]].search(text[max(0, m.start() - 40):m.start()]):
            continue
        if "dc_nominal_overrides" in names_all:
            spans.append(q.text)
            ex.values.append({"field": rf, "value": q.value, "unit": q.unit, "text": q.text, "form": "absolute", "source": "rule:rating"})
            user_ratings[rf.split(".")[1]] = nb.to_si(q.value, q.unit, "rad/s" if rf.endswith("omega") else "N*m")
    # 0c. lists of values with one unit: a sweep
    for m in _LIST.finditer(text):
        nums = [m.group(1), *re.findall(r"\d+(?:[.,]\d+)?", m.group(2) or ""), m.group(3)]
        last = nb.extract_quantities(f"{m.group(3)} {m.group(4)}")
        if len(nums) < 2 or not last or not last[0].unit:
            continue
        q = last[0]
        cands = [(_score(text, m.start(), m.end(), f["name"]), f["name"], f["unit"]) for f in fields
                 if f["name"] not in used and _fits(q, f) is not None]
        if not cands:
            continue
        cands.sort(key=lambda c: -c[0])
        if len(cands) > 1 and cands[0][0] == cands[1][0]:
            continue  # the absolute step will leave it, and ask
        _sc, fname, funit = cands[0]
        scale = _fits(q, {"unit": funit}) / q.value if q.value else 1.0
        used.add(fname)
        spans.append(m.group(0))
        ex.values.append({"field": fname, "values": [round(float(n.replace(",", ".")) * scale, 6) for n in nums], "unit": funit,
                          "text": m.group(0), "form": "list", "source": "rule:list"})

    # 1. relative values: the single resolver shared with the agent's prefill (relative.resolve), with the motor's rating:
    # the user's own ratings (this turn or the draft's), none for the user's own motor without them, else the stock motor's
    rate = dict((described.get("stock_motor") or {}).get("nominal_values") or {})
    if own_motor or (ratings or {}).get("own_motor"):
        rate = {}
    rate.update({k: v for k, v in (ratings or {}).items() if k in ("omega", "torque") and v is not None})
    rate.update(user_ratings)
    stock_for = {**(described.get("stock_motor") or {}), "nominal_values": rate}
    if own_motor or (ratings or {}).get("own_motor"):
        stock_for["limits"] = {}  # the stock motor's limits do not apply to the user's motor
    done, unresolved = relative.resolve(text, {**(described or {}), "fields": fields, "stock_motor": stock_for}, taken=used,
                                         load_percent="torque" in user_ratings or bool((ratings or {}).get("user_torque_rating")))
    for v in done:
        spans.append(v.phrase)
        used.add(v.field)
        ex.values.append({"field": v.field, "value": v.value, "unit": v.unit, "text": v.phrase, "form": "relative", "source": "rule:relative"})
    for u in unresolved:
        spans.append(u.phrase)
        ex.left.append({"text": u.phrase, "why": u.why})
    # relative phrases the module does not resolve ("half its rated current"): asked, never guessed
    for m in re.finditer(r"\b(half|twice|double|a quarter|a third|\d+(?:[.,]\d+)?\s*%|mitad|doble|triple|un cuarto|un tercio)\b[^.,;]{0,30}"
                         r"\b(rated|nominal)\b", text, re.I):
        if not any(m.group(0).lower().startswith(p.lower()) or p.lower() in m.group(0).lower() for p in spans):
            ex.left.append({"text": m.group(0), "why": "no rating to resolve it"})
            spans.append(m.group(0))

    # 2. absolute quantities, assigned together (second round, pen003): every (quantity, field) pair is scored by the field's
    # words near the number, and the best pairs are taken first, so "5 V output from a 12 V input" is not decided by order
    pairs, qs = [], []
    for q in nb.extract_quantities(text):
        if any(q.text in p or p.startswith(q.text) for p in spans):
            continue  # "45 %" of "45 % of nominal speed": already handled as relative (or asked)
        if not q.unit:
            ex.left.append({"text": q.text, "why": "no unit: which field?"})
            continue
        k = len(qs)
        m = re.search(re.escape(q.text), text)
        start, end = (m.start(), m.end()) if m else (0, 0)
        qs.append(q)
        for f in fields:
            si = _fits(q, f) if _hz(q, f) is None else _hz(q, f)
            if si is None or f["name"] in used:
                continue
            pairs.append((_score(text, start, end, f["name"]), k, f["name"], si, f["unit"]))
    by_q: dict = {}
    for p_ in pairs:
        by_q.setdefault(p_[1], []).append(p_)
    placed: dict = {}
    for sc, k, fname, si, funit in sorted(pairs, key=lambda x: -x[0]):
        if k in placed or fname in used:
            continue
        rivals = [x for x in by_q[k] if x[2] not in used and x[2] != fname]
        if rivals and max(r[0] for r in rivals) == sc:
            continue  # a tie for this quantity: asked below
        used.add(fname)
        placed[k] = True
        ex.values.append({"field": fname, "value": round(si, 6), "unit": funit, "text": qs[k].text, "form": "absolute", "source": "rule:numbers"})
    for k, q in enumerate(qs):
        if k in placed:
            continue
        free = [x for x in by_q.get(k, []) if x[2] not in used]
        if not free:
            ex.left.append({"text": q.text, "why": "no field of this plant takes this unit"})
        else:
            ex.left.append({"text": q.text, "why": "fits several fields: " + ", ".join(x[2] for x in free)})

    # 3. "no load" is a value: load torque 0
    if _NO_LOAD.search(text) and "load_torque_nm" in {f["name"] for f in fields} and "load_torque_nm" not in used:
        ex.values.append({"field": "load_torque_nm", "value": 0.0, "unit": "N*m", "text": _NO_LOAD.search(text).group(0),
                          "form": "absolute", "source": "rule:no_load"})

    if not ex.values and not ex.left and _NO_VALUE_CHANGE.search(text) and not nb.extract_quantities(text):
        ex.left.append({"text": _NO_VALUE_CHANGE.search(text).group(0), "why": "no value given"})

    # 4. ambiguous basis of an AC voltage (the agent's existing rule)
    q = guardrails.ambiguous_basis(text)
    if q and any(v["field"] == "vsc_voltage_limit_v" and v["text"] == q.replace(" ", "") or v["field"] == "vsc_voltage_limit_v" and v["text"] == q
                 for v in ex.values):
        q = None  # a voltage limit is not an AC quantity: its basis is not asked (second round, pen109)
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
