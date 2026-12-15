"""Stage 4 of the pipeline engine: the writer (PLAN_V040 B5; ``docs/assistant/DESIGN_pipeline.md`` §1.5).

**Fixed texts** (proposal, launch, not simulable, ambiguous basis, own plant) are used as they are, with no model call.

**Otherwise,** one LLM call, no thinking and no tools, writes 2–4 sentences around the ``Facts``. Deterministic guards
check the text, in order:
1. no internal tool names;
2. no SPADE names without a source (the facts, the cards, SPADE's notes or the user's text);
3. no numbers outside the facts or the user's text;
4. the turn's language.

When a guard fails, a deterministic template with the same facts is used. The text is never empty.

**Theory:**
- An entry of the theory base (B6) is shown as it is, labelled as general context.
- Without an entry, the LLM answers in 4–6 sentences (60+ words), labelled the same way. The same guards apply, and the
  fallback is a fixed sentence.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

LABEL = {"en": "General background (not SPADE's documentation):", "es": "Contexto general (no es documentación de SPADE):"}
REVIEW_NOTE = {"en": "This explanation has not been reviewed yet.", "es": "Esta explicación aún no ha sido revisada."}

#: names the user may only read when a source of the turn names them
SPADE_NAMES = re.compile(
    r"\b(dc_perm_ex_v\d|dc_pmg132_v\d|pmsm_v\d|vsc_dpc_v\d|buck_v\d|Tuning Studio|RL Lab|AI Diagnostics|Transfer Learning|Edge Deployment|"
    r"Model Registry|Experiment Runs|PLECS Plant Studio|Algorithm Guide|Alert History|Monitoring|DC-DC Converters|"
    r"[A-Za-z]+_[A-Za-z_]+\(\)|configs/[\w/.-]+|docs/[\w/.-]+|src/[\w/.-]+)\b")
TOOL_NAMES = re.compile(r"\b(set_mode|recommend_plant|describe_plant|update_draft|validate_draft|estimate_cost|suggest_value|propose_experiments|"
                        r"run_experiments|propose_tuning|run_tuning|get_job_status|summarize_results|check_requirements|explain_spade|"
                        r"search_docs|describe_tunable|set_objective)\b")
_NUM = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?")

TEMPLATES = {
    "ask_values": {"en": "To prepare the simulation I still need: {missing}.{left}", "es": "Para preparar la simulación aún necesito: {missing}.{left}"},
    "ask_plant": {"en": "Which plant should I use? SPADE has: {alts}.", "es": "¿Qué planta uso? SPADE tiene: {alts}."},
    "impossible": {"en": "SPADE cannot use that value: {refused}. Tell me a value within the plant's limits.",
                   "es": "SPADE no puede usar ese valor: {refused}. Dime un valor dentro de los límites de la planta."},
    "usage": {"en": "The card shows what SPADE's documentation says about this.", "es": "La tarjeta muestra lo que dice la documentación de SPADE sobre esto."},
    "overview": {"en": "The card summarises what SPADE is and what it simulates.", "es": "La tarjeta resume qué es SPADE y qué simula."},
    "not_documented": {"en": "No documentation found: SPADE's documentation does not describe this.",
                       "es": "No se encontró documentación: la documentación de SPADE no describe esto."},
    "nothing_to_confirm": {"en": "There is nothing to confirm yet: SPADE has not proposed an experiment, or it changed after the proposal.",
                           "es": "Aún no hay nada que confirmar: SPADE no ha propuesto un experimento, o cambió después de la propuesta."},
    "conversation": {"en": "Hello! I can explain concepts, show how to use SPADE, or prepare a simulation for you to confirm.",
                     "es": "¡Hola! Puedo explicar conceptos, mostrar cómo usar SPADE o preparar una simulación para que la confirmes."},
    "clarify": {"en": "I am not sure what you need. Do you want an explanation, help with SPADE, or a simulation (which plant)?",
                "es": "No tengo claro qué necesitas. ¿Quieres una explicación, ayuda con SPADE o una simulación (de qué planta)?"},
    "theory": {"en": "I have no reviewed explanation of this yet. Ask me about a more specific concept, or about SPADE.",
               "es": "Aún no tengo una explicación revisada de esto. Pregúntame por un concepto más específico, o por SPADE."},
    "tuning": {"en": "Tuning requests use the assistant's tool loop.", "es": "Los pedidos de sintonización usan el ciclo de herramientas del asistente."},
}
#: kinds whose text is the template alone (nothing for a model to add)
TEMPLATE_ONLY = ("nothing_to_confirm", "tuning")


@dataclass
class Written:
    text: str
    by: str  # fixed | llm | template | theory_entry
    calls: int = 0
    failed_guards: list = field(default_factory=list)


def template(facts, lang: str) -> str:
    t = TEMPLATES.get(facts.kind, TEMPLATES["clarify"])[lang]
    missing = ", ".join(m["field"] + (f" ({m['why']})" if m.get("why") and m["why"] != "required" else "") for m in facts.missing)
    left = ("" if not facts.left_values else
            (" I could not use: " if lang == "en" else " No pude usar: ") + "; ".join(f"'{x['text']}' ({x['why']})" for x in facts.left_values) + ".")
    if facts.refused and facts.kind == "ask_values":
        left += (" SPADE refused: " if lang == "en" else " SPADE rechazó: ") + "; ".join(r["error"] for r in facts.refused) + "."
    if not missing:
        missing = ("what you meant by the values below" if lang == "en" else "qué significan los valores de abajo") if (facts.left_values or facts.refused) else \
            ("your confirmation of the values" if lang == "en" else "tu confirmación de los valores")
    return t.format(missing=missing, left=left, alts=", ".join(a for a in facts.alternatives if a),
                    refused="; ".join(r["error"] for r in facts.refused) or "out of range")


#: AI-N66 (Luciano 2026-12-15): claims of an action. The text may claim one only when the turn's facts contain it; otherwise the
#: deterministic template is used. B8 found "the simulation will start automatically" after a question, with nothing launched.
ACTION_CLAIMS = {
    "launch": re.compile(
        r"\b(will|is going to|are going to|gonna|has been|have been|was|were|now|then|I'?ll|I will|I have|I'?ve|we'?ll|we will)\s+"
        r"(be\s+|automatically\s+)?(launch|start|run|begin|execut|kick)\w*|\b(start|launch|run|begin)(s|ed)?\s+automatically\b|"
        r"\b(launched|started|executed)\b|"
        r"\bse\s+(iniciar[aá]|lanzar[aá]|ejecutar[aá]|comenzar[aá]|empezar[aá]|correr[aá])\b|"
        r"\b(he|hemos|ha|han|se\s+ha|se\s+han)\s+(lanzado|iniciado|ejecutado|comenzado|empezado|corrido)\b|"
        r"\b(iniciar[eé]|lanzar[eé]|ejecutar[eé]|comenzar[eé]|empezar[eé]|correr[eé])\b|"
        r"\b(inicia|comienza|empieza|arranca)\s+autom[aá]ticamente\b", re.I),
    "save": re.compile(r"\b(saved|will save|I'?ll save|I have saved|guard[eé]\b|guardado|guardar[eé]|guardar[aá]|se\s+guard[oó])", re.I),
    "change": re.compile(
        r"\b(I|we)\s+(have\s+|'ve\s+)?(changed|updated|modified|set|adjusted)\b|\b(has|have)\s+been\s+(changed|updated|modified|adjusted)\b|"
        r"\b(he|hemos|ha|se\s+ha|se\s+han)\s+(cambiado|actualizado|modificado|ajustado|configurado|registrado)\b|"
        r"\b(cambi[eé]|actualic[eé]|modifiqu[eé]|ajust[eé])\b", re.I),
}


def unsupported_actions(text: str, facts) -> list:
    """AI-N66: the actions the text claims that the turn's facts do not contain."""
    calls = set(getattr(facts, "tools_used", None) or [])
    done = {"launch": bool(calls & {"run_experiments", "run_tuning"}),
            "save": False,  # nothing in the pipeline saves on the user's behalf
            "change": bool(getattr(facts, "recorded", None)) or "update_draft" in calls}
    return [k for k, rx in ACTION_CLAIMS.items() if rx.search(text or "") and not done[k]]


def guards(text: str, facts, user_text: str, sources: str, lang: str) -> list:
    from driveflow.assistant import answer

    failed = []
    if TOOL_NAMES.search(text):
        failed.append("internal_name")
    allowed = sources + " " + user_text
    for m in SPADE_NAMES.finditer(text):
        if m.group(0).lower() not in allowed.lower():
            failed.append(f"name_without_source:{m.group(0)}")
            break
    ok_nums = list(facts.numbers) + [float(x.replace(",", ".")) for x in _NUM.findall(user_text)]
    for m in _NUM.finditer(text):
        x = float(m.group(0).replace(",", "."))
        if not any(abs(x - y) <= 1e-6 + 1e-3 * abs(y) for y in ok_nums):
            failed.append(f"number_outside_facts:{m.group(0)}")
            break
    if len(re.findall(r"[^\W\d_]{2,}", text)) >= 3 and answer.language(text) != lang:
        failed.append("language")
    failed += [f"action_claim:{k}" for k in unsupported_actions(text, facts)]
    return failed


PROMPT = {
    "facts": ("You are the assistant of SPADE, a simulation platform for power electronics and drives. Write {n} short sentences in "
              "{language} for the user, from the facts below only. Do not add numbers, names, pages, files or claims that are not in the "
              "facts; the cards and the draft panel already show every value, so do not repeat values. Never name tools or functions. "
              "If something is missing, ask for it."),
    "theory": ("Answer the user's general engineering question in {language}, in 4 to 6 sentences (at least 60 words), as general "
               "background. Do not mention SPADE, its pages or files. Do not write digits or formulas with numbers."),
}


def write(agent, facts, user_text: str, cards: list) -> Written:
    from driveflow.assistant.pipeline import structured

    lang = facts.lang
    language = {"en": "English", "es": "Spanish"}[lang]
    if facts.fixed_text:
        return Written(facts.fixed_text, "fixed")
    if facts.kind in TEMPLATE_ONLY:
        return Written(template(facts, lang), "template")
    if facts.kind == "theory" and facts.theory:
        return Written(f"{LABEL[lang]} {facts.theory[lang].strip()}\n\n{REVIEW_NOTE[lang]}", "theory_entry")
    client = getattr(agent, "client", None)
    if client is None:
        return Written(template(facts, lang), "template")
    sources = json.dumps(cards, ensure_ascii=False, default=str) + " " + json.dumps(facts.as_prompt(), ensure_ascii=False, default=str)
    if facts.kind == "theory":
        msgs = [{"role": "system", "content": PROMPT["theory"].format(language=language)}, {"role": "user", "content": user_text}]
    else:
        n = "2 to 4" if facts.kind not in ("conversation", "clarify") else "1 or 2"
        card_lines = [c.get("title", "") for c in cards][:6]
        msgs = [{"role": "system", "content": PROMPT["facts"].format(n=n, language=language)},
                {"role": "user", "content": f"User message: {user_text}\nFacts: {json.dumps(facts.as_prompt(), ensure_ascii=False, default=str)}\n"
                                            f"Cards shown: {json.dumps(card_lines, ensure_ascii=False)}"}]
    text = structured.write(client, msgs, seed=getattr(agent, "seed", 0)).strip()
    failed = guards(text, facts, user_text, sources, lang) if text else ["empty"]
    if facts.kind == "theory" and not failed and len(text.split()) < 60:
        failed.append("theory_too_short")
    if failed:
        if facts.kind == "theory":
            return Written(TEMPLATES["theory"][lang], "template", 1, failed)
        return Written(template(facts, lang), "template", 1, failed)
    if facts.kind == "theory":
        text = f"{LABEL[lang]} {text}"
    return Written(text, "llm", 1)
