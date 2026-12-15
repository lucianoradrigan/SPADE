"""Stage 1 of the pipeline engine: the router (PLAN_V040 B2; ``docs/assistant/DESIGN_pipeline.md`` §1.2).

Deterministic rules first. When no rule decides, one short LLM call returns ``{intent, confidence}`` under a JSON schema
(Ollama ``format``; no thinking, no tools). The answer is validated and retried once; then, or with a low confidence, the
route is ``clarify``. ``confirm`` comes only from the interface (the Run button, or a bare yes right after a proposal):
neither a rule on the text nor the LLM ever produces it.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

INTENTS = ("theory", "spade_usage", "overview", "configure", "propose", "change_value", "not_simulable", "impossible",
           "not_documented", "conversation", "clarify")
#: the LLM's schema: every intent but confirm (it is not even a choice)
SCHEMA = {"type": "object", "properties": {"intent": {"type": "string", "enum": list(INTENTS)},
                                           "confidence": {"type": "number", "minimum": 0, "maximum": 1}},
          "required": ["intent", "confidence"], "additionalProperties": False}
MIN_CONFIDENCE = 0.5


@dataclass
class Route:
    intent: str
    confidence: float = 1.0
    by: str = "rule"
    latency_s: float = 0.0
    llm_calls: int = 0
    raw: list = field(default_factory=list)


@dataclass
class Context:
    """What the router may know of the conversation (never the model's earlier text)."""
    earlier: list = field(default_factory=list)  # earlier user messages
    has_draft: bool = False
    has_proposal: bool = False
    confirmed_how: str | None = None  # set by the interface only


def _rx(*words: str) -> re.Pattern:
    return re.compile(r"(?<![\w])(?:" + "|".join(words) + r")(?![\w])", re.I)


_GREETING = re.compile(r"^\W*(hi|hello|hey|hi there|good (morning|afternoon|evening)|hola|buen[oa]s (d[ií]as|tardes|noches)|"
                       r"thanks?( you)?|thank you|great,? thank you|cool|nice|ok(ay)?|perfect|bye|see you( later)?|bye,? see you later|"
                       r"gracias|muchas gracias|genial,? gracias|bac[aá]n|perfecto|chao|adi[oó]s|nos vemos|chao,? nos vemos)\W*$", re.I)
_THANKS_LEAD = re.compile(r"^\W*(thanks|thank you|gracias|great|genial|perfect|perfecto)\b[^?]{0,40}$", re.I)
_QUESTION = re.compile(r"^\W*(what|why|how|which|when|where|who|is|are|does|do|can|could|explain|describe|define|tell me|"
                       r"qu[eé]|q|por ?qu[eé]|c[oó]mo|como|cu[aá]l|cu[aá]les|cu[aá]ndo|d[oó]nde|qui[eé]n|explica|expl[ií]came|describe|define|para (qu[eé]|q))\b|"
                       r"^\s*¿|\?\s*$", re.I)
_EXPLAIN = _rx("explain", "explica", "expl[ií]came", "what is", "what are", "what does", "qu[eé] es", "qu[eé] son", "qu[eé] significa",
               "difference", "diferencia", "why", "por qu[eé]", "how does", "how is", "c[oó]mo funciona", "c[oó]mo se", "para qu[eé] sirve")
_SPADE = _rx("spade")
_UI = _rx("gui", "page", "p[aá]gina", "interface", "interfaz", "panel", "button", "bot[oó]n", "export\\w*", "download", "descarg\\w*",
          "mcp", "claude code", "command line", "terminal", "cli", "seed", "semilla", "job", "trabajo", "plots?", "gr[aá]ficos?",
          "runs?", "corridas?", "documentation", "documentaci[oó]n", "assistant", "asistente", "cloud model", "modelo en la nube")
_HOW_DO_I = re.compile(r"\b(how (do|can|should) (i|we)|where (do|can) (i|we)|where (are|is)|can i\b|how to\b|c[oó]mo (hago|puedo|uso|cambio|"
                       r"exporto|comparo|inicio|elijo|cargo|pongo|leo|repito|cancelo|sintonizo|veo|activo|conecto|entro|subo)|d[oó]nde (veo|fijo|quedan|est[aá]|"
                       r"encuentro|subo)|puedo usar)\b", re.I)
_OVERVIEW = re.compile(r"\b(what is spade|qu[eé] es spade|what can (this|spade|you)|qu[eé] puede (simular|hacer)|tour|recorrido|capabilit\w*|"
                       r"lo que (hace|puedes hacer) spade|lo que puedes hacer|plants and controllers|plantas y controladores|who are you|qui[eé]n eres|"
                       r"what is spade good for|para qu[eé] sirve spade|summari[sz]e spade|resume .* spade)\b", re.I)
_SIM_VERB = _rx("simulate", "simulation", "run", "configure", "set up", "set", "setup", "prepare", "try", "drive the", "spin", "use", "model",
                "i want", "i'd like", "i need", "let's try", "torque control", "simula\\w*", "corre", "configura", "arma", "prepara", "prueba",
                "probemos", "haz girar", "haz que", "lleva", "pon", "usa", "quiero", "necesito", "modela", "que el", "que gire", "control de par",
                "simualte", "pide")
_PROPOSE = _rx("propose", "proposal", "show me the plan", "the plan", "prepare it", "put together", "go ahead", "propose it",
               "prop[oó]n\\w*", "propuesta", "mu[eé]strame el plan", "prep[aá]ralo", "arma la corrida", "el plan")
_CHANGE = re.compile(r"^\W*(make it|change|switch|actually|instead|lower|raise|bump|shorten|lengthen|increase|decrease|reduce|put it back|"
                     r"and (set|the|make|use)|use (the|\d)|set the|then|mejor|cambia|en realidad|baja|sube|acorta|alarga|aumenta|reduce|vuelve|"
                     r"y (pon|la|el|que|usa)|entonces|usa (la|el|\d)|que gire|que dure)\b|\b(instead|en vez|mejor|then|entonces)\W*$", re.I)
#: outside SPADE's scope beyond tools._NOT_SIMULABLE (machines and converters): other domains and drive schemes
_OUT_OF_SCOPE = re.compile(r"\b(thermal|t[eé]rmic\w*|batter\w*|bater[ií]\w*|drive cycle|ciclo de manejo|vehicle|veh[ií]culo|wind turbine|"
                           r"aerogenerador|solar|mppt|photovoltaic|fotovoltaic\w*|six-step|seis pasos|hall sensors?|sensores hall|v/f|"
                           r"tensi[oó]n-frecuencia|escalar|as[ií]ncron[ao]s?|stepper|paso a paso)\b", re.I)
_THEORY_START = re.compile(r"^\W*(what|why|how (does|do|is|are|can a|can an)|which|explain|describe|define|"
                           r"qu[eé]|q|por ?qu[eé]|c[oó]mo (se|funciona|elige|produce|desacopla|act[uú]a|influye|afecta)|cu[aá]l|de qu[eé]|para (qu[eé]|q)|explica|expl[ií]came)\b", re.I)
_VAGUE = re.compile(r"^\W*(what about|and the other|y el otro|y la otra|the other one|lo de antes|do the thing|same as)\b", re.I)
#: too vague to act on when nothing is being prepared: a pronoun with no referent, a hesitation, a bare comparative
_NO_REFERENT = re.compile(r"\b(simulate it|run it|do it|do that|use it|sim[uú]lalo|c[oó]rrelo|hazlo|hacerlo|haz eso|eso)\b", re.I)
_HESITATION = re.compile(r"^\W*(h+m+|m{2,}|not sure|no s[eé]|maybe|quiz[aá]s|i don'?t know|ni idea)\b", re.I)
_BARE_COMPARATIVE = re.compile(r"^\W*(faster|slower|more|less|bigger|smaller|m[aá]s r[aá]pido|m[aá]s lento|m[aá]s|menos)\W*$", re.I)
_YOU = _rx("you", "your", "t[uú]", "puedes", "usted")
_NEGATIVE_TIME = re.compile(r"\b(minus|negative|menos|negativ[oa]s?)\s+\w+\s+(seconds?|segundos?|s|ms)\b", re.I)


#: words for the plants beyond tools._KEYWORDS (the router only; recommend_plant is unchanged)
_MORE_PLANT_WORDS = {"dc_perm_ex_v2": ("dc machine", "máquina dc", "maquina dc", "dc drive", "accionamiento dc", "dc de fábrica",
                                       "dc de fabrica", "factory dc", "stock dc", "dc de stock"),
                     "vsc_dpc_v1": ("grid converter", "grid-tied", "grid tied", "grid inverter", "convertidor de red", "conectado a red",
                                    "conectado a la red", "convertidor conectado")}


#: words whose misspellings the router and the extractor read (difflib ratio >= 0.8, words of 4+ letters)
_VOCAB = ("motor", "stock", "buck", "converter", "convertidor", "conversor", "simulate", "simula", "reductor", "inverter", "inversor",
          "current", "corriente", "machine", "máquina")


def _fix_typos(t: str) -> str:
    import difflib

    def fix(m):
        w = m.group(0)
        if len(w) < 4 or w in _VOCAB:
            return w
        best = difflib.get_close_matches(w, _VOCAB, n=1, cutoff=0.8)
        return best[0] if best else w
    t = re.sub(r"[a-záéíóúñ]+", fix, t)
    return re.sub(r"\b(buk|bck)\b", "buck", t)


def _plant_matches(text: str) -> list:
    from driveflow.assistant import tools

    t = _fix_typos(text.lower())
    out = [plant for kws, plant, _ in tools._KEYWORDS if any(k in t for k in kws)]
    out += [plant for plant, kws in _MORE_PLANT_WORDS.items() if plant not in out and any(k in t for k in kws)]
    return out


def _out_of_range(text: str, plants: list) -> bool:
    """A value of the user's text far outside the plant's field range (no LLM, no unit guessing)."""
    from driveflow.assistant import numbers as nb
    from driveflow.assistant.tools import _catalog

    if _NEGATIVE_TIME.search(text):
        return True
    if len(plants) != 1:
        return False
    fields = [f for f in _catalog(plants[0])["fields"] if f.get("unit") and isinstance(f.get("range"), dict) and f["range"]]
    qs = [q for q in nb.extract_quantities(text) if q.unit]
    for q in qs:
        for f in fields:
            try:
                si = nb.to_si(q.value, q.unit, f["unit"])
            except Exception:  # noqa: BLE001 -- the unit does not fit this field
                continue
            rg = f["range"]
            lo, hi = rg.get("min"), rg.get("max")
            if (hi is not None and si > hi * 2) or (lo is not None and si < lo - abs(lo)):
                return True
            if lo is not None and si == lo and rg.get("min_inclusive") is False:
                return True
    stock = _catalog(plants[0]).get("stock_motor")
    if stock:  # ten times the stock motor's limit is no request a drive can take
        for q in qs:
            for key, unit in (("omega", "rad/s"), ("torque", "N*m")):
                try:
                    si = nb.to_si(q.value, q.unit, unit)
                except Exception:  # noqa: BLE001
                    continue
                if si > 10 * float(stock["limits"][key]):
                    return True
    if plants[0] == "buck_v1":  # a step-down converter cannot raise the voltage
        vs = [q.value for q in qs if str(q.unit).upper() == "V"]
        if re.search(r"\b(from|con|desde)\b.*\b(input|entrada)\b|\b(input|entrada)\b", text, re.I) and len(vs) == 2 and vs[0] > vs[1]:
            return True
    return False


_CONTROLLER_NAME = re.compile(r"(?<![a-z0-9])(foc_mtpa|foc_naive|mtpa|naive\s+foc|foc\s+naive|mpc|dpc|pi)(?![a-z0-9])", re.I)
_RATING_WORD = re.compile(r"\b(rated|nominal(?:es)?)\b", re.I)


def _units_in(t: str) -> bool:
    from driveflow.assistant import numbers as nb

    return any(q.unit for q in nb.extract_quantities(t))


def rules(text: str, ctx: Context) -> str | None:
    """The intent a rule decides, or None (then the LLM). Order matters; see DESIGN_pipeline.md §1.2."""
    from driveflow.assistant import tools

    t = (text or "").strip()
    if ctx.confirmed_how:
        return "confirm"
    if _GREETING.match(t) or (_THANKS_LEAD.match(t) and not _SIM_VERB.search(t)):
        return "conversation"
    if _OVERVIEW.search(t):
        return "overview"
    if not (ctx.has_draft or ctx.has_proposal or ctx.earlier) and not _plant_matches(t) and (
            _HESITATION.search(t) or _BARE_COMPARATIVE.match(t) or (_NO_REFERENT.search(t) and len(t.split()) <= 6)):
        return "clarify"
    if _HESITATION.search(t) and len(t.split()) <= 4:
        return "clarify"
    question = bool(_QUESTION.search(t))
    plants = _plant_matches(t)
    sim = bool(_SIM_VERB.search(t))
    if (ctx.has_draft or ctx.has_proposal) and _PROPOSE.search(t) and not plants:
        return "propose"
    if (ctx.has_draft or ctx.has_proposal) and _CHANGE.search(t):
        return "change_value"
    # second round (F1.13 m01, m03, m04): with an experiment being prepared, a short message that only names a controller,
    # or gives ratings / values with units and no question, changes the draft
    if (ctx.has_draft or ctx.has_proposal) and not question and not plants and (
            _CONTROLLER_NAME.search(t) or (_RATING_WORD.search(t) and _units_in(t)) or (len(t.split()) <= 12 and _units_in(t))):
        return "change_value"
    if _SPADE.search(t) or (_UI.search(t) and _HOW_DO_I.search(t)):
        if _HOW_DO_I.search(t) or question:
            return None  # usage or not documented: the LLM decides (SPADE's features are not a closed word list)
    theory_q = (bool(_THEORY_START.search(t)) and len(t.split()) >= 4 and not _VAGUE.search(t) and not _YOU.search(t)
                and ("?" in t or not re.match(r"^\W*(que|q)\b", t, re.I)))  # "Que el PMSM tenga ..." is a wish, not a question
    # second round (pen016): tools.not_simulable_in matches substrings, and "fault" is inside "default(s)"
    if (tools.not_simulable_in(re.sub(r"\bdefaults?\b", "", t, flags=re.I)) or _OUT_OF_SCOPE.search(t)) and not theory_q:
        return "not_simulable"
    if theory_q and not _SPADE.search(t) and not _HOW_DO_I.search(t):
        return "theory"
    if plants or (sim and re.search(r"\b(motor|machine|m[aá]quina|converter|convertidor|conversor|inverter|drive|accionamiento)\b", t, re.I)):
        if _out_of_range(t, plants):
            return "impossible"
        if sim or plants:
            return "configure"
    return None


PROMPT = """You classify one message a user wrote to SPADE's assistant. SPADE is a simulation platform for power electronics and \
electric drives (DC motors, a PMSM, a buck converter, a grid-tied voltage source converter). Reply with JSON only.
Intents:
- theory: a general engineering question (concepts, how something works), not about SPADE's own features;
- spade_usage: how to do something with SPADE's interface, command line, MCP, runs or results;
- overview: what SPADE is or can do in general;
- configure: asks to simulate or set up a plant, with or without values;
- propose: asks SPADE to propose the experiment it is preparing;
- change_value: changes a value or the controller of the experiment already being prepared;
- not_simulable: asks to simulate something SPADE does not have (other machines, converters, thermal, batteries);
- impossible: asks for a value no plant can take (negative time, absurd speed);
- not_documented: asks about a SPADE feature, setting or integration that may not exist;
- conversation: greetings, thanks, goodbyes;
SPADE's documented features (README.md): GUI pages (Overview, Experiment Runs with run history and export, DC Motor with fault injection, PMSM / FOC, VSC / DPC, DC-DC Converters, PLECS Plant Studio, Tuning Studio, RL Lab, AI Diagnostics, Transfer Learning, Edge Deployment with C export for C2000 boards, Model Registry, Assistant, Monitoring, Alert History, Documentation, Algorithm Guide); the `spade` command line; the MCP server for Claude Code; seeds; jobs; local and cloud models for the assistant. A question about one of these is spade_usage; a feature or integration not in this list is not_documented.
- clarify: too vague to act on: it refers to "it" or "that" with nothing earlier to refer to, hesitates, or asks something
  without saying what (a greeting or thanks is conversation, not clarify).
confidence: how sure you are, 0 to 1."""


def _messages(text: str, ctx: Context) -> list:
    earlier = "\n".join(f"- {e}" for e in ctx.earlier[-3:])
    state = f"Experiment being prepared: {'yes' if ctx.has_draft else 'no'}."
    user = (f"Earlier messages of the user:\n{earlier}\n" if earlier else "") + state + f"\nMessage to classify:\n{text}"
    return [{"role": "system", "content": PROMPT}, {"role": "user", "content": user}]


def _parse(content: str) -> tuple[str, float] | None:
    try:
        d = json.loads(content)
        intent, conf = d["intent"], float(d["confidence"])
    except (ValueError, KeyError, TypeError):
        return None
    if intent not in INTENTS or not 0.0 <= conf <= 1.0:
        return None
    return intent, conf


def route(text: str, ctx: Context | None = None, client=None, seed: int = 0) -> Route:
    ctx = ctx or Context()
    t0 = time.perf_counter()
    decided = rules(text, ctx)
    if decided is not None or client is None:
        return Route(decided or "clarify", 1.0 if decided else 0.0, "rule" if decided else "no_rule", time.perf_counter() - t0)
    from driveflow.assistant.pipeline import structured

    r = Route("clarify", 0.0, "llm")
    for _attempt in range(2):  # validate and retry once
        content = structured.ask(client, _messages(text, ctx), SCHEMA, seed=seed)
        r.llm_calls += 1
        r.raw.append(content)
        got = _parse(content)
        if got is not None:
            r.intent, r.confidence = got
            break
    else:
        r.by = "llm_invalid"
    if r.confidence < MIN_CONFIDENCE:
        r.intent = "clarify"
    r.latency_s = time.perf_counter() - t0
    return r
