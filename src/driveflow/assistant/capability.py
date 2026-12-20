"""AI-N71 (hotfix v0.4.1, H2): questions about what SPADE has are answered from the catalog and the code, not by the
not-simulable guard.

"¿Qué fallas puede detectar SPADE?" got "SPADE no simula lo que pides" (T2.5, cv19): the word "fallas" is a keyword of
the not-simulable guard, which exists so that the chat never sets up a fault. A question about what SPADE detects,
which controllers or plants it has, or what it can do, is a different thing: it is answered deterministically, with a
fixed sentence and a card built from configs/assistant_catalog.yaml and the code. No LLM.

The not-simulable guard keeps applying to requests to simulate something SPADE lacks ("simula un motor de inducción",
"¿puedo simular un convertidor boost?"): ``kind`` only recognises questions that ask for a list of what SPADE has, or
whether SPADE detects or diagnoses faults.
"""

from __future__ import annotations

import re

_Q = r"(qu[eé]|cu[aá]l(?:es)?|which|what|que)"
_FAULTS = r"(fallas?|fallos?|aver[ií]as?|faults?|failures?)"
_DETECT = r"(detect\w*|diagnos\w*|reconoc\w*|reconoz\w*|identific\w*|clasific\w*|classif\w*|recogni[sz]\w*|identif\w*)"
_CTRL = r"(controladores|controles|controllers|controls|estrategias de control|control strategies|algoritmos de control|control algorithms)"
_PLANTS = r"(plantas|plants|sistemas|systems|motores|motors|m[aá]quinas|machines|convertidores|converters)"
_HAS = r"(tiene|tienes|hay|ofrece|soporta|incluye|trae|puedo (usar|simular|elegir)|se pueden? (usar|simular)|est[aá]n disponibles|disponibles|" \
       r"has|have|offer|offers|support|supports|include|includes|are (there|available)|available|can i (use|simulate|choose|pick)|can be (used|simulated))"

PATTERNS = {
    "faults": [re.compile(rf"\b{_Q}\s+(tipos?\s+de\s+|kinds?\s+of\s+|types?\s+of\s+)?{_FAULTS}\b.*\b{_DETECT}", re.I),
               re.compile(rf"\b{_Q}\s+(puede|puedes|can|does)\s+(spade\s+)?{_DETECT}", re.I),
               re.compile(rf"\b(puede|can|does)\s+spade\s+{_DETECT}", re.I),
               re.compile(rf"\b{_DETECT}\b.*\b{_FAULTS}\b.*\bspade\b|\bspade\b.*\b{_DETECT}\b.*\b{_FAULTS}\b", re.I)],
    "controllers": [re.compile(rf"\b{_Q}\s+{_CTRL}\b", re.I), re.compile(rf"\b{_CTRL}\b.*\b{_HAS}\b", re.I)],
    "plants": [re.compile(rf"\b{_Q}\s+(tipos?\s+de\s+|kinds?\s+of\s+|types?\s+of\s+)?{_PLANTS}\b.*\b{_HAS}\b", re.I)],
    "general": [re.compile(r"\b(qu[eé]|que)\s+(puede|puedes|sabe)\s+hacer\b|\bwhat\s+can\s+(spade|you|it|the\s+assistant)\s+do\b|\bqu[eé]\s+(puede|sabe)\s+hacer\s+el\s+asistente\b|"
                           r"\bwhat\s+does\s+spade\s+(do|offer)\b|\bqu[eé]\s+(hace|ofrece)\s+spade\b", re.I)],
}

TEXT = {
    "faults": {"es": "SPADE diagnostica fallas de rodamiento en señales simuladas, en la página AI Diagnostics; la tarjeta muestra "
                     "cuáles y sus límites. Las fallas no se configuran desde el chat: las inyectan las páginas DC Motor y AI Diagnostics.",
               "en": "SPADE diagnoses bearing faults on simulated signals, on the AI Diagnostics page; the card shows which ones and "
                     "their limits. Faults are not set up from the chat: the DC Motor and AI Diagnostics pages inject them."},
    "controllers": {"es": "Estos son los controladores de SPADE y las plantas con que se combinan; la tarjeta los lista desde el código.",
                    "en": "These are SPADE's controllers and the plants each one runs with; the card lists them from the code."},
    "plants": {"es": "Estas son las plantas que SPADE simula (todo es simulado); la tarjeta las lista con sus controladores.",
               "en": "These are the plants SPADE simulates (everything is simulated); the card lists them with their controllers."},
    "general": {"es": "SPADE es una plataforma de simulación (todo es simulado); la tarjeta lista sus páginas y para qué sirve cada una. "
                      "Dime cuál te interesa y te explico cómo usarla.",
                "en": "SPADE is a simulation platform (everything is simulated); the card lists its pages and what each one is for. "
                      "Tell me which one interests you and I will explain how to use it."},
}
SOURCE = "configs/assistant_catalog.yaml; src/driveflow (code)"


def kind(text: str) -> str | None:
    """What a capability question asks for ("faults", "controllers", "plants", "general"), or None. A request with a
    quantity (a configuration) never is one."""
    from driveflow.assistant import guardrails

    t = text or ""
    if guardrails.user_quantities(t):
        return None
    for k, pats in PATTERNS.items():
        if any(p.search(t) for p in pats):
            return k
    return None


def _first(s: str) -> str:
    from driveflow.assistant.spade_map import _first_sentence

    return _first_sentence(s, 200)


def card(k: str) -> dict:
    from driveflow.assistant.catalog import load_catalog
    from driveflow.datagen.scenario import Scenario

    cat = load_catalog()["entries"]
    if k == "faults":
        from driveflow.sim.vibration.bearing_frequencies import FAULT_FREQUENCY_FUNCS

        e = cat["ai_diagnostics"]
        lines = [f"Classes: healthy, {', '.join(FAULT_FREQUENCY_FUNCS)} (bearing faults; ball and cage: synthetic-only, uncalibrated amplitude)",
                 f"Page AI Diagnostics: {_first(e['what'])}", f"When: {e['when']}", *[f"Limit: {x}" for x in e.get("limitations", [])],
                 "Fault injection: the DC Motor and AI Diagnostics pages; the chat simulates the healthy plant."]
        title = "Faults SPADE diagnoses (simulated)"
    elif k == "controllers":
        by = {e["controller_type"]: e for e in cat.values() if e.get("kind") == "controller"}
        lines = []
        for c in sorted({c for c, _p in Scenario._VALID_PAIRS}):
            plants = sorted(p for cc, p in Scenario._VALID_PAIRS if cc == c)
            title_c = by.get(c, {}).get("title", c)
            lines.append(f"{c} ({title_c}): plants {', '.join(plants)}")
        title = "SPADE's controllers"
    elif k == "plants":
        from driveflow.assistant.draft import ASSISTANT_PLANTS

        by = {e.get("plant_config_id"): e for e in cat.values() if e.get("kind") == "plant"}
        lines = []
        for p in ASSISTANT_PLANTS:
            ctrls = sorted(c for c, pp in Scenario._VALID_PAIRS if pp == p)
            lines.append(f"{p} ({by.get(p, {}).get('title', p)}): controllers {', '.join(ctrls)}")
        lines.append(f"PLECS Plant Studio: {_first(cat['plecs_plant_studio']['what'])}")
        title = "Plants SPADE simulates"
    else:
        lines = [f"{e['title']}: {_first(e['what'])}" for e in cat.values() if e.get("kind") == "page"]
        title = "SPADE's pages"
    return {"tool": "catalog", "title": title, "source": SOURCE, "lines": lines}


def answer(k: str, lang: str) -> tuple[str, dict]:
    return TEXT[k][lang], card(k)
