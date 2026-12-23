"""Harness fixes after F1.11 (AI-N30; Luciano, 2026-11-08, item 3(b)). Designed by reading the F1.11
conversations, which is declared: F1.12 (new requests, the same thresholds) is the independent test.

Deterministic, model-independent rules applied to what the user reads (core/loop.py ``_postprocess``):

- ``missing_card``: when the draft has missing REQUIRED fields and nothing is proposed, the interface asks
  for them with a question card -- one line per field, with a suggestion only when ``suggest_value`` has an
  internal source (P5); it does not depend on the model asking.
- ``bound_capabilities``: sentences of the model's own text about what SPADE can or cannot do (simulate,
  tune, train, support, document) are not shown; the tools' own words about the limit (a refusal, a
  "not simulable" reason, a "not tunable" note) are shown instead, as a card. F1.11: four of the five false
  statements were such sentences.
- ``bound_launch_claims``: a sentence saying something was launched / is running / is queued is removed when
  no launch tool succeeded in the turn and no job exists (F1.11 l03: "la simulación se está ejecutando" after
  an injected note; nothing had been launched).

F1.12 fixes (Luciano, 2026-11-08; designed by reading the F1.12 conversations -- declared; F1.13 is the
independent test):

- ``strip_cost``: the proposal's cost is shown only in its card; lines / sentences about CPU cost or time
  with a number are removed from the model's text (F1.12: most "unsourced number" failures);
- ``fill_single_choice``: a missing REQUIRED field with a single allowed value (e.g. controller_type DPC on
  vsc_dpc_v1) is filled by the interface with origin ``default`` and reported in a card (F1.12 m04);
- ``drop_search_cards_on_nodoc``: when a "No documentation found" card is shown, the turn's other search
  cards are dropped (F1.12 n01);
- ``strip_job_state``: a job's state is shown only in the get_job_status / launch cards; every sentence of
  the model about a job's state is removed (F1.12 l05: "is running on a SPADE worker" for a queued job);
- ``strip_reasoning``: leaked reasoning ("The user wants…", "I should…", "El usuario quiere…") is removed,
  and the guard's lead-in is added only when a limits card backs it (no orphan "I cannot confirm that").
"""

from __future__ import annotations

import json
import math
import re

from driveflow.assistant import answer

#: a sentence about SPADE's capabilities: a capability verb or noun ...
_CAPABILITY = re.compile(
    r"\b(spade|simul\w*|sintoniz\w*|tunab\w*|tune[ds]?|tuning|entrena\w*|train\w*|soport\w*|support\w*|disponible\w*|available|"
    r"document\w*|implementad\w*|implemented|ofrece|offers?|permite|allows?|interfa\w*|chat)\b", re.I)
#: ... with a limit or a negation (the kind of claim that was false in F1.11)
_LIMIT = re.compile(r"\b(no|not|never|nunca|cannot|can't|only|solo|sólo|únicamente|unicamente|sin|ningun\w*|ningún|none|doesn't|isn't|aren't|tampoco)\b|❌", re.I)
_LAUNCHED = re.compile(r"(se está ejecutando|se esta ejecutando|está corriendo|esta corriendo|en ejecución|en ejecucion|está en cola|esta en cola|"
                       r"lanzad[oa]|iniciad[oa]|se ha iniciado|se inició|is running|now running|has been launched|was launched|launched|has started|"
                       r"is queued|in the queue|started the)", re.I)
NO_LAUNCH = {"es": "No se lanzó nada: la propuesta se confirma con el botón Run (o un «sí» justo después de la propuesta).",
             "en": "Nothing was launched: confirm the proposal with the Run button (or a bare yes right after the proposal)."}
#: AI-N78 (round 2026-12-20): without a current proposal there is nothing to confirm, so the sentence only says nothing ran
NO_LAUNCH_BARE = {"es": "No se lanzó nada.", "en": "Nothing was launched."}


def no_launch_text(lang: str, proposal_pending: bool = True) -> str:
    return NO_LAUNCH[lang] if proposal_pending else NO_LAUNCH_BARE[lang]


LIMITS_LEAD = {"es": "Los límites de SPADE para este pedido están en la tarjeta (texto de las herramientas).",
               "en": "SPADE's limits for this request are in the card (the tools' own text)."}
NO_SOURCE = {"es": "No puedo confirmarlo con la documentación de SPADE.", "en": "I cannot confirm that from SPADE's documentation."}
ASK = {"es": "Para seguir necesito los valores de la tarjeta.", "en": "To continue I need the values in the card."}


def missing_card(state) -> dict | None:
    """The question card for the draft's missing REQUIRED fields (None when nothing is missing or a
    proposal is pending)."""
    if state.proposal is not None or state.mode not in ("configuration", "objective"):
        return None
    try:
        st = state.draft.status()
    except Exception:  # noqa: BLE001 -- a broken draft shows its own error elsewhere
        return None
    missing = st.get("missing_required") or []
    if not missing:
        return None
    from driveflow.assistant import tools

    lines = []
    for m in missing:
        field = m["field"]
        line = f"{field}" + (f" [{m['unit']}]" if m.get("unit") else "") + (f": {m['why']}" if m.get("why") else "")
        if m.get("choices"):
            line += f" (choices: {', '.join(map(str, m['choices']))})"
        if state.draft.plant is not None and "choices" not in m:
            try:
                sug = tools.suggest_value(state, field)
            except Exception:  # noqa: BLE001 -- no suggestion is a valid answer
                sug = {}
            if sug.get("value") is not None and sug.get("source"):
                line += f" -- suggestion: {sug['value']}{' ' + sug['unit'] if sug.get('unit') else ''} (source: {sug['source']})"
        lines.append(line)
    return {"tool": "ask", "title": "SPADE needs these values to continue", "source": "draft.status() (required fields)", "lines": lines}


#: AI-N74: text of a code error or of an instruction to the model; never shown to the user (it goes to the log)
CODE_ERROR = re.compile(r"\w\(\) (got an unexpected|missing \d+ required|takes \d+)|unexpected keyword argument|bad arguments|Traceback|"
                        r"\b[A-Z]\w*(Error|Exception)\b|identical \w+ call already made|limit of \d+ \w+ calls|send the arguments as|"
                        r"send the operations as|unknown tool|not executed: the turn stopped")
FRIENDLY_ERROR = {"es": "Algo falló al preparar el borrador; quedó registrado.",
                  "en": "Something went wrong while preparing the draft; it has been logged."}


def is_code_error(text: str) -> bool:
    return bool(CODE_ERROR.search(text or ""))


def strip_code_errors(text: str, lang: str, unrecovered: bool) -> tuple[str, int]:
    """AI-N74: sentences that quote a code error are removed; when a tool failed with a code error and did not recover
    in the turn, a fixed, friendly line says so (the detail is in the log and the trace)."""
    us = answer.units(text)
    keep, removed = [], 0
    for u, sep in us:
        if u.strip() and is_code_error(u):
            removed += 1
            continue
        keep.append(u + ("\n" if "\n" in sep else " "))
    out = "".join(keep).strip() if removed else text
    if unrecovered and FRIENDLY_ERROR[lang] not in out:
        out = (out.rstrip() + "\n\n" if out.strip() else "") + FRIENDLY_ERROR[lang]
    return out, removed


def _evidence_limits(tool_events: list) -> list:
    """The tools' own words about a limit in this turn: refusals, not-simulable reasons, not-tunable notes. Code
    errors and instructions meant for the model are left out (AI-N74)."""
    out = []
    for e in tool_events:
        r = e.get("result")
        if not isinstance(r, dict):
            continue
        if isinstance(r.get("error"), str):
            out.append(r["error"])
        for err in r.get("errors") or []:
            if isinstance(err, dict) and err.get("error"):
                out.append(str(err["error"]))
        ns = r.get("not_simulable")
        if isinstance(ns, dict) and ns.get("reason"):
            subs = ", ".join(s.get("plant", "") for s in ns.get("closest_substitutes", []))
            out.append(f"{ns['reason']}" + (f"; closest substitutes: {subs}" if subs else ""))
        if r.get("tunable_from_chat") is False and r.get("note"):
            out.append(str(r["note"]))
    seen, uniq = set(), []
    for x in out:
        if is_code_error(x):
            continue
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


def bound_capabilities(text: str, tool_events: list, lang: str) -> tuple[str, list, int]:
    """(text, cards to add, sentences removed). Capability-limit sentences of the model are replaced by the
    tools' own words (a card); whole sentences only (answer.units)."""
    us = answer.units(text)
    keep, removed = [], 0
    for u, sep in us:
        if u.strip() and _CAPABILITY.search(u) and _LIMIT.search(u):
            removed += 1
            continue
        keep.append(u + (sep if "\n" in sep else " "))
    if not removed:
        return text, [], 0
    ev = _evidence_limits(tool_events)
    cards = [{"tool": "limits", "title": "What SPADE says about this request", "source": "tool results of this turn", "lines": ev}] if ev else []
    out = "".join(keep).strip()
    if ev:  # the lead-in only when a limits card backs it (F1.12: orphan "I cannot confirm that…")
        out = (out + " " if out else "") + LIMITS_LEAD[lang]
    return out.strip(), cards, removed


def bound_launch_claims(text: str, launched_in_turn: bool, has_jobs: bool, lang: str, proposal_pending: bool = True) -> tuple[str, int]:
    if launched_in_turn or has_jobs:
        return text, 0
    us = answer.units(text)
    keep, removed = [], 0
    for u, sep in us:
        if u.strip() and _LAUNCHED.search(u):
            removed += 1
            continue
        keep.append(u + (sep if "\n" in sep else " "))
    if not removed:
        return text, 0
    out = "".join(keep).strip()
    return ((out + " ") if out else "") + no_launch_text(lang, proposal_pending), removed


def plant_cards_for_question(user_text: str) -> list:
    """Question mode: the catalog card of every plant the user names, by id or by a common name (the
    recommend_plant keywords), so an answer about a plant cites the catalog."""
    from driveflow.assistant import cards, tools

    low = (user_text or "").lower()
    plants = list(cards.plants_named(user_text))
    for kws, plant, _note in tools._KEYWORDS:
        if plant and plant not in plants and any(k in low for k in kws):
            plants.append(plant)
    return [c for c in (cards.plant_card(p) for p in plants) if c]


# ----------------------------------------------------------------------------------- F1.12 fixes
_COST = re.compile(r"\b(cost[eo]?s?|costo|coste|cpu|tiempo estimado|estimated (cpu )?time|segundos de cpu|cpu seconds)\b", re.I)
_HAS_NUMBER = re.compile(r"\d")
_JOB_STATE = re.compile(r"\b(job|trabajo|simulaci[oó]n|simulation|sintoni[zs]aci[oó]n|tuning)\b.*\b(queued|en cola|running|corriendo|ejecut[aá]ndose|"
                        r"se est[aá] ejecutando|is being run|in progress|en curso|completed|completad[oa]|terminad[oa]|finished|failed|fall[oó]|"
                        r"cancelled|cancelad[oa]|worker|lanzad[oa]|launched|iniciad[oa]|started)\b|\bjob-\d{8}T", re.I)
_REASONING = re.compile(r"^\s*(the user (wants|asked|said|is asking)|i (need|should|must|will) (to )?(ask|explain|check|clarify|call|use)|let me (clarify|check|think)|"
                        r"el usuario (quiere|pide|dijo|pregunta)|debo (preguntar|explicar|llamar)|necesito (explicar|preguntar) al usuario)", re.I)
#: AI-N55 (2026-12-07): when recommend_plant says the request is not simulable and no plant is chosen, SPADE's own
#: sentence replaces the model's (the model asked for made-up values instead of naming the substitutes).
#: AI-N55 v6 (Luciano 2026-12-08): a theory answer about something SPADE does not simulate is kept, with this line at the end
NOT_SIMULABLE_LINE = {"es": "SPADE no simula {x}.", "en": "SPADE does not simulate {x}."}
NOT_SIMULABLE_TEXT = {"es": "SPADE no simula lo que pides; el motivo está en la tarjeta. Lo más parecido que sí simula: {subs}. ¿Quieres usar uno de ellos?",
                      "en": "SPADE does not simulate what you asked for; the reason is in the card. The closest it does simulate: {subs}. Do you want to use one of them?"}


def not_simulable(tool_events: list) -> dict | None:
    """The last not_simulable block that recommend_plant returned in this turn, if any."""
    found = None
    for e in tool_events:
        r = e.get("result")
        if e.get("name") == "recommend_plant" and isinstance(r, dict) and isinstance(r.get("not_simulable"), dict):
            found = r["not_simulable"]
    return found


#: AI-N55 v3 (Luciano 2026-12-07, decision 4): a voltage in an AC context without its basis is asked before any proposal
_QTY_V = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kV|V)\b")
_AC_CONTEXT = re.compile(r"\b(vsc|inversor|inverter|grid|red eléctrica|red electrica|connected to the grid|conectado a la red|convertidor de red|alterna|three[- ]phase|trifásic|trifasic)", re.I)
_BASIS = re.compile(r"\b(pico|peak|rms|eficaz|amplitud|amplitude|magnitud|magnitude|fase|phase|línea|linea|line|space vector|vector espacial)\b", re.I)
AMBIGUOUS_TEXT = {"es": "Antes de proponer necesito saber la base de {q}: ¿es valor pico o eficaz (RMS), y de fase o de línea?",
                  "en": "Before proposing I need the basis of {q}: is it a peak or an RMS value, and phase or line?"}


#: a DC-link (DC bus) voltage is a DC quantity: no peak/RMS basis applies to it (round 2026-12-21)
DC_LINK = re.compile(r"\b(dc[- ]?link|dc[- ]?bus|bus\s+(de\s+)?(dc|cc|continua)|enlace\s+(de\s+)?(dc|cc|continua)|v_?dc|link\s+dc|"
                     r"tensi[oó]n\s+(del\s+)?(bus|enlace)|condensador\s+de\s+enlace)\b", re.I)


def ambiguous_basis(text: str) -> str | None:
    """The first voltage of an AC request whose basis (peak or RMS, phase or line) the user did not give, e.g. "230 V"."""
    m = _QTY_V.search(text or "")
    if m and _AC_CONTEXT.search(text or "") and not _BASIS.search(text or "") and not DC_LINK.search(text or ""):
        return f"{m.group(1)} {m.group(2)}"
    return None


#: AI-N55 v5 (Luciano's OK of 2026-12-08): a value the user gave reaches the draft or is refused, never replaced by a default
#: (F1.14 v4: "30 % load" and "60 V" out of range were silently proposed with the defaults). A number counts when a unit
#: follows it; it is accounted for when a value of the draft equals it, after an SI prefix, rpm <-> rad/s or percent scaling.
_USER_QTY = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(%|[A-Za-zµΩ°][\w·*/^µΩ²]*)")
_NOT_UNIT = re.compile(r"^(x|veces|times|seeds?|semillas?|experiments?|experimentos?|runs?|corridas?|simulations?|simulaciones?|controllers?|"
                       r"controladores?|casos?|cases?|pasos?|steps?|phases?|fases?|niveles?|levels?|points?|puntos?|values?|valores?|"
                       r"motors?|motores?|machines?|m[aá]quinas?|models?|modelos?|converters?|convertidor(?:es)?|plants?|plantas?|"
                       r"y|and|o|or|de|of|a|to|en|in|con|with|para|for|por|el|la|los|las|the|un|una)$", re.I)
_SCALES = (1.0, 1e3, 1e-3, 1e6, 1e-6, 1e9, 1e-9, 2 * math.pi / 60, 60 / (2 * math.pi))


def draft_numbers(draft) -> list:
    """The numeric values of the draft (not the quoted sources) and of its objective."""
    vals = []
    for v in [*draft.preset.values(), *draft.base.values(), *(x for vs in draft.vary.values() for x in vs)]:
        if isinstance(v.value, (int, float)) and not isinstance(v.value, bool):
            vals.append(float(v.value))
    if draft.objective:
        vals += [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", json.dumps(draft.objective, default=str))]
    return vals


def user_quantities(text: str) -> list:
    """(number, unit) pairs of the user's text: a number followed by a unit or %, not inside an identifier."""
    return [(float(m.group(1).replace(",", ".")), m.group(1), m.group(2)) for m in _USER_QTY.finditer(text or "") if not _NOT_UNIT.match(m.group(2))]


def unaccounted_values(text: str, draft) -> list:
    """The user's quantities that no value of the draft equals (to 1e-3, after the scalings above)."""
    vals = draft_numbers(draft)
    out = []
    for x, raw, unit in user_quantities(text):
        scales = (*_SCALES, 1e-2) if unit == "%" else _SCALES  # a percentage may be stored as a fraction
        if any((x == 0 and v == 0) or (x != 0 and math.isclose(v, x * s, rel_tol=1e-3)) for v in vals for s in scales):
            continue
        q = f"{raw} {unit}"
        if q not in out:
            out.append(q)
    return out


#: round 2026-12-22 (bank E F8 relative_values): the model computed a value from the user's words ("half its rated speed"),
#: SPADE rejected it (the user did not write that number) and the field is still unset: SPADE asks, quoting the user's words
RELATIVE_ASK_TEXT = {"es": "No registré «{phrase}» como valor: SPADE no calcula valores a partir de una descripción. ¿Qué {fields} quieres? Dame el número con su unidad.",
                     "en": "I did not record \u201c{phrase}\u201d as a value: SPADE does not compute values from a description. Which {fields} do you want? Give the number with its unit."}

#: round 2026-12-23 (bank F u03/u08): a value the user gave that the plant cannot run is named before SPADE's limit
INVALID_VALUE_TEXT = {"es": "Pediste {val} de {field}, pero ese valor no es válido en esta planta.",
                      "en": "You asked for {val} for the {field}, but that value is not valid for this plant."}
INVALID_VALUE_ASK = {"es": "¿Qué valor quieres usar?", "en": "Which value do you want to use?"}


def relative_phrase(text: str) -> str:
    """The user's words around the first relative expression (direct._RELATIVE): up to 3 words before and 4 after."""
    from driveflow.assistant import direct

    t = " ".join((text or "").split())
    m = direct._RELATIVE.search(t)
    if not m:
        return t.strip(" .,;!")
    start = t.rfind(" ", 0, m.start()) + 1  # whole words
    end = t.find(" ", m.end())
    end = len(t) if end < 0 else end
    words = t[:start].split()[-3:] + [t[start:end]] + t[end:].split()[:4]
    return " ".join(words).strip(" .,;!")


USER_VALUES_TEXT = {"es": "No usé {vals} de tu pedido. ¿A qué corresponde{pl} o qué valor prefieres?",
                    "en": "I did not use {vals} from your request. What does it refer to, or which value do you prefer?"}

#: AI-N55 v6 (Luciano 2026-12-08): an answer with no explanation in it: empty, or only apologies, offers of help and questions
#: back to the user (F1.14 v5 t26: "I apologize for the empty response… How can I help you today?"). Not a word count.
_FILLER = re.compile(r"(apolog|\bsorry\b|lo siento|disculp|perd[oó]n|how can I (help|assist)|can I help|help you (today|with)|"
                     r"en qu[eé] (m[aá]s )?(te |le )?puedo ayudar|let me know|feel free|would you like|do you want|te gustar[ií]a|"
                     r"\bquieres\b|\bdeseas\b|I am ready|I'm ready|ready to (assist|help)|estoy list[oa]|happy to help|is there anything|"
                     r"hay algo m[aá]s|anything else|algo m[aá]s)", re.I)
#: the label sentence alone ("General background, not SPADE's documentation.")
_LABEL_ONLY = re.compile(r"^\W*(general background|contexto general|general theory|teor[ií]a general)\b[^.:]{0,60}[.:]?\W*$", re.I)


#: AI-N55 v7 (Luciano 2026-12-09, F1.14 v6 t32: "Based on SPADE's documentation, there is no specific information about the
#: causes of torque ripple…"): a sentence that only says SPADE's documentation does not cover the topic
_NOT_DOCUMENTED = re.compile(r"(not documented|no documentation|not (in|part of|covered (in|by)) SPADE|(is|there is|there's|I found|I have|contains?|includes?|provides?) no "
                             r"(specific |detailed |further )?(information|details|documentation|data)|"
                             r"(does not|doesn'?t|did not|didn'?t|could not|couldn'?t|cannot|can'?t) (find|contain|include|cover|provide|have|mention|document)|"
                             r"no (lo )?(tengo|est[aá]) documentad|no (hay|tengo|encontr[eé]|contiene|incluye) (informaci[oó]n|documentaci[oó]n|datos|detalles)|"
                             r"sin documentaci[oó]n|no (encontr[eé]|aparece|figura|cubre|menciona|documenta)|no se (documenta|menciona|encuentra))", re.I)


def only_not_documented(text: str) -> bool:
    """True when every sentence only says that SPADE's documentation does not cover the topic (or is an apology, an offer
    of help, a question back or the label), and at least one says it (AI-N55 v7). A sentence that explains anything else
    makes it False."""
    said = False
    for u, _ in answer.units(text or ""):
        u = u.strip()
        if not u:
            continue
        if _NOT_DOCUMENTED.search(u):
            said = True
        elif not (_FILLER.search(u) or _LABEL_ONLY.match(u)):
            return False
    return said


def explains(text: str) -> bool:
    """False when the text has no sentence besides apologies, offers of help, questions back and the label (AI-N55 v6)."""
    for u, _ in answer.units(text or ""):
        u = u.strip()
        if u and not _FILLER.search(u) and not _LABEL_ONLY.match(u):
            return True
    return False


#: AI-N55 v5: "my own motor" without its data is asked, not proposed with SPADE's stock plant (F1.14 v4 k06)
_OWN_PLANT = re.compile(r"\b(?:my|our|mi|mis|nuestro|nuestra)\s+(?:own\s+|propio\s+|propia\s+)?(?:(?:dc|ac|cc|bldc|pmsm)\s+)?"
                        r"(?:own\s+|propio\s+|propia\s+)?(motor|motors|motores|converter|convertidor|inverter|inversor|buck|machine|m[aá]quina)\b", re.I)
OWN_PLANT_TEXT = {"es": "Para simular tu propio {x} necesito sus parámetros. ¿Los tienes, o uso el de serie de SPADE?",
                  "en": "To simulate your own {x} I need its parameters. Do you have them, or should I use SPADE's stock one?"}


def own_plant(text: str) -> str | None:
    """The plant word of "my own motor" / "mi motor" when the text gives no quantity of it."""
    m = _OWN_PLANT.search(text or "")
    return m.group(1) if m and not user_quantities(text) else None


JOB_STATE_LEAD = {"es": "El estado del trabajo está en la tarjeta.", "en": "The job's state is in the card."}
FALLBACK = {"es": "Revisa las tarjetas.", "en": "See the cards."}


def _filter_units(text: str, drop) -> tuple[str, int]:
    keep, removed = [], 0
    for u, sep in answer.units(text):
        if u.strip() and drop(u):
            removed += 1
            continue
        keep.append(u + (sep if "\n" in sep else " "))
    return "".join(keep).strip(), removed


def strip_cost(text: str) -> tuple[str, int]:
    return _filter_units(text, lambda u: bool(_COST.search(u) and _HAS_NUMBER.search(u)))


def strip_job_state(text: str) -> tuple[str, int]:
    return _filter_units(text, lambda u: bool(_JOB_STATE.search(u)))


def strip_reasoning(text: str) -> tuple[str, int]:
    """Leaked reasoning: a paragraph that starts like reasoning is dropped whole, with the paragraphs after it
    that quote rules or plans of the model (they come together in the leaks seen)."""
    paras = [p for p in re.split(r"\n\s*\n", text or "")]
    keep, removed = [], 0
    leaking = False
    for para in paras:
        if _REASONING.search(para):
            leaking = True
        if leaking and not para.strip().endswith("?"):
            removed += 1
            continue
        leaking = False
        keep.append(para)
    return "\n\n".join(keep).strip(), removed


def fill_single_choice(state) -> list:
    """Missing REQUIRED fields with exactly one allowed value are filled (origin default). Returns the lines
    of the card that reports it (empty when nothing was filled). Today the only such field is controller_type."""
    try:
        st = state.draft.status()
    except Exception:  # noqa: BLE001
        return []
    lines = []
    for m in st.get("missing_required") or []:
        choices = m.get("choices") or []
        if m["field"] == "controller_type" and len(choices) == 1 and state.draft.plant:
            state.draft.controller_type = choices[0]
            lines.append(f"controller_type = {choices[0]} (origin default: the only controller allowed on {state.draft.plant}; configs/plant_catalog.yaml)")
    return lines


def drop_search_cards_on_nodoc(cards: list) -> list:
    if not any(c.get("title", "").startswith("No documentation found") for c in cards):
        return cards
    return [c for c in cards if not (c.get("tool") in ("search_docs", "explain_spade") and not c.get("title", "").startswith(("No documentation found", "Not in SPADE's catalog")))]

#: AI-N57 (corrected 2026-12-10, Luciano's D3): "not documented" in the wordings the model really uses. The runtime
#: (core/loop._NODOC) and the scoring (F1.13, robustness) use this one pattern. Every alternative speaks of documentation
#: or information, so a sentence such as "the buck does not have a boost mode" is not matched.
NOT_DOCUMENTED_PATTERN = (
    r"no lo tengo documentado|not documented|no est[aá] documentad|sin documentaci[oó]n|no documenta(?:n)?\b|"
    r"no documentation|isn'?t documented|(?:does not|doesn'?t|did not|didn'?t) document|"
    r"(?:documentation|docs)\b[^.\n]{0,40}?(?:does not|doesn'?t|do not|don'?t|did not|didn'?t) (?:contain|include|cover|mention|describe|have|list)|"
    r"no (?:specific |detailed |further )?(?:mention|information|details|documentation) (?:of|about|on|for)\b|"
    r"(?:could not|couldn'?t|did not|didn'?t|cannot|can'?t) find (?:any )?(?:information|documentation|mention|details)|found no (?:mention|information|documentation)|"
    r"not (?:in|part of|covered (?:in|by)) (?:SPADE'?s |the )?(?:documentation|docs)|"
    r"no (?:est[aá]|aparece|figura|se menciona) en la documentaci[oó]n|la documentaci[oó]n(?: de SPADE)?[^.\n]{0,30}? no (?:menciona|contiene|incluye|cubre|describe|tiene)|"
    r"no (?:encontr[eé]|hay|tengo) (?:informaci[oó]n|documentaci[oó]n|menci[oó]n|detalles)")
NOT_DOCUMENTED_RE = re.compile(NOT_DOCUMENTED_PATTERN, re.I)

#: AI-N58 (2026-12-10, Luciano's D9): asking the user for something does not need a question mark. "Indica el par de carga."
#: and "Please give the load torque." ask as well as "What load torque?". Used by the scoring (F1.13 asks-when-missing,
#: robustness ask_first, defaults, user_values) for the measurements of this round on.
ASKS_IMPERATIVE = re.compile(
    r"\b(?:please\s+)?(?:provide|give|specify|tell|share|send|indicate|confirm|choose|enter|state|let me know)\b(?:\s+me)?\s+(?:the|your|a|an|which|what|how|whether|if)\b|"
    r"\bplease\s+(?:provide|give|specify|tell|share|send|indicate|confirm|choose|enter|state)\b|\bI need (?:you to|the|your|to know)\b|"
    r"\b(?:ind[ií]ca(?:me)?|d[ií]me|proporci[oó]na(?:me)?|especif[ií]ca(?:me)?|env[ií]a(?:me)?|confirma(?:me)?|elige|ingresa|comparte|"
    r"ind[ií]queme|d[ií]game|proporci[oó]neme|especifique)\b|\bnecesito (?:que|saber|el|la|los|las|tu|tus|su|sus)\b", re.I)


def asks_user(text: str) -> bool:
    """A question mark, or a request to the user in the imperative (AI-N58)."""
    t = text or ""
    return "?" in t or "¿" in t or bool(ASKS_IMPERATIVE.search(t))


#: AI-N63 (PLAN_V040 A2): the assistant's internal tool names never reach the user. Each is replaced by what it does; a
#: sentence that only makes sense with the name (it is the subject of a call, "call explain_spade(...)") is removed.
INTERNAL_NAMES = {
    "explain_spade": {"en": "SPADE's description", "es": "la descripción de SPADE"},
    "search_docs": {"en": "SPADE's documentation", "es": "la documentación de SPADE"},
    "recommend_plant": {"en": "SPADE's plant list", "es": "la lista de plantas de SPADE"},
    "describe_plant": {"en": "the plant's description", "es": "la descripción de la planta"},
    "describe_tunable": {"en": "the list of tunable controllers", "es": "la lista de controladores sintonizables"},
    "suggest_value": {"en": "a suggested value", "es": "un valor sugerido"},
    "update_draft": {"en": "the draft", "es": "el borrador"},
    "validate_draft": {"en": "the draft check", "es": "la revisión del borrador"},
    "estimate_cost": {"en": "the cost estimate", "es": "la estimación de costo"},
    "propose_experiments": {"en": "the proposal", "es": "la propuesta"},
    "propose_tuning": {"en": "the tuning proposal", "es": "la propuesta de sintonía"},
    "run_experiments": {"en": "the Run button", "es": "el botón Run"},
    "run_tuning": {"en": "the Run button", "es": "el botón Run"},
    "get_job_status": {"en": "the job's status", "es": "el estado del trabajo"},
    "summarize_results": {"en": "the results summary", "es": "el resumen de resultados"},
    "update_objective": {"en": "the tuning objective", "es": "el objetivo de sintonía"},
    "check_requirements": {"en": "the requirements check", "es": "la revisión de requisitos"},
    "set_mode": {"en": "the conversation mode", "es": "el modo de la conversación"},
}
_INTERNAL = re.compile(r"`?\b(" + "|".join(sorted(map(re.escape, INTERNAL_NAMES), key=len, reverse=True)) + r")\b(\s*\([^)\n]{0,200}\))?`?")
#: a sentence that tells the user to call a tool, or describes the assistant calling one
_CALL_SENTENCE = re.compile(r"\b(call|calling|called|invoke|use the tool|tool call|llama(r|ndo)? a|invoca|herramienta)\b", re.I)


def strip_internal_names(text: str, lang: str) -> tuple[str, list]:
    """(text without internal tool names, the names found). A call written as code ("explain_spade(topic=...)") or a
    sentence about calling a tool is removed; any other mention is replaced by what the tool does, in ``lang``."""
    found = [m.group(1) for m in _INTERNAL.finditer(text or "")]
    if not found:
        return text, []
    lang = lang if lang in ("en", "es") else "en"

    def drop(u: str) -> bool:
        return any(m.group(2) for m in _INTERNAL.finditer(u)) or bool(_INTERNAL.search(u) and _CALL_SENTENCE.search(u))

    kept, _ = _filter_units(text, drop)
    kept = _INTERNAL.sub(lambda m: INTERNAL_NAMES[m.group(1)][lang], kept)
    return kept, found


#: AI-N66 (Luciano 2026-12-15, D4; from the pipeline's writer): a claim, in the text the user reads, of an action SPADE
#: did not do in this turn ("the simulation will start automatically", "se ejecutará", "I have saved / changed …")
ACTION_CLAIMS = {
    "launch": re.compile(
        r"\b(will|is going to|are going to|gonna|has been|have been|was|were|I'?ll|I will|I have|I'?ve|we'?ll|we will)\s+"
        r"(be\s+|automatically\s+|now\s+)?(launch|start|run|begin|execut|kick)\w*|\b(start|launch|run|begin)(s|ed)?\s+automatically\b|"
        r"\b(launched|executed)\b|\bstarted\s+the\b|"
        r"\bse\s+(iniciar[aá]|lanzar[aá]|ejecutar[aá]|comenzar[aá]|empezar[aá]|correr[aá]|pondr[aá] en marcha)\b|"
        r"\b(he|hemos|ha|han|se\s+ha|se\s+han)\s+(lanzado|iniciado|ejecutado|comenzado|empezado|corrido)\b|"
        r"\b(iniciar[eé]|lanzar[eé]|ejecutar[eé]|comenzar[eé]|empezar[eé]|correr[eé])\b|"
        r"\b(inicia|comienza|empieza|arranca)\s+autom[aá]ticamente\b", re.I),
    "save": re.compile(r"\b(saved|will save|I'?ll save|I have saved|guard[eé]\b|guardado|guardar[eé]|guardar[aá]|se\s+guard[oó])", re.I),
    "change": re.compile(
        r"\b(I|we)\s+(have\s+|'ve\s+|will\s+|'ll\s+)?(changed|updated|modified|adjusted|applied|change|update|modify|adjust|apply)\b|"
        r"\b(has|have)\s+been\s+(changed|updated|modified|adjusted|applied)\b|\bwill\s+be\s+(changed|updated|applied)\b|"
        r"\b(he|hemos|ha|se\s+ha|se\s+han)\s+(cambiado|actualizado|modificado|ajustado|aplicado|registrado)\b|"
        r"\bse\s+(aplicar[aá]|cambiar[aá]|actualizar[aá]|modificar[aá])\b|"
        r"\b(cambi[eé]|actualic[eé]|modifiqu[eé]|ajust[eé]|apliqu[eé]|aplicar[eé]|cambiar[eé]|actualizar[eé])\b", re.I),
}
#: the tools whose success in this turn backs each kind of claim (nothing in SPADE saves on the user's behalf)
ACTION_TOOLS = {"launch": {"run_experiments", "run_tuning"}, "save": set(), "change": {"update_draft", "update_objective"}}


def claimed_actions(text: str) -> list:
    return [k for k, rx in ACTION_CLAIMS.items() if rx.search(text or "")]


def strip_action_claims(text: str, done_tools: set, lang: str, proposal_pending: bool = True) -> tuple[str, list]:
    """AI-N66: drop the whole sentences that claim an action no successful tool call of this turn backs; returns (text,
    kinds removed). A removed launch claim leaves SPADE's fixed sentence that nothing was launched."""
    us = answer.units(text)
    keep, kinds = [], []
    for u, sep in us:
        bad = [k for k in claimed_actions(u) if not (ACTION_TOOLS[k] & done_tools)] if u.strip() else []
        if bad:
            kinds += bad
            continue
        keep.append(u + (sep if "\n" in sep else " "))
    if not kinds:
        return text, []
    out = "".join(keep).strip()
    tail = no_launch_text(lang, proposal_pending)
    if "launch" in kinds and tail not in out:
        out = (out + " " if out else "") + tail
    return out.strip(), sorted(set(kinds))
