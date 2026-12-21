"""AI-N69 (hotfix v0.4.1, H3): a deterministic guard on the final text for the expansions of SPADE's acronyms.

The model wrote "Discontinuous Position Control (DPC)" and the acronym collision "DPC (Direct Power Control)" (T2.5,
cv01, cv04, cv07). In SPADE, DPC is differentiable predictive control (configs/assistant_catalog.yaml,
``controller_DPC``), and MPC is model predictive control (``controller_MPC``). The collision, direct power control, has
the same acronym but is not implemented in SPADE (catalog entry ``acronym_direct_power_control``).

Rules, applied to the text the user reads (no LLM):
1. an expansion written next to the acronym, "X (DPC)" or "DPC (X)", that is not SPADE's expansion is replaced by it,
   in the answer's language; the same for MPC;
2. the acronym collision "direct power control" (also "control directo de potencia") elsewhere is replaced by SPADE's
   DPC expansion, unless its sentence says that it is not what SPADE implements (a clarification);
3. when the user asked about the acronym collision (direct power control), the text is not rewritten by rule 2 (they
   asked about the other method); the clarification line ``CLARIFY`` is appended once instead.

How the expansion next to "(DPC)" is found: among the 4 words before it, an English form ends with "control" and starts
at the first word with the acronym's initial (3 letters or more: "Direct Power Control", the collision); a Spanish
form starts at the first "control" ("Control Predictivo de Momento").
"""

from __future__ import annotations

import re
import unicodedata

EXPANSION = {"DPC": {"en": "differentiable predictive control", "es": "control predictivo diferenciable"},
             "MPC": {"en": "model predictive control", "es": "control predictivo basado en modelo"}}
ACCEPTED = {"DPC": {"differentiable predictive control", "control predictivo diferenciable", "neural differentiable predictive control",
                    "control predictivo diferenciable neuronal"},
            "MPC": {"model predictive control", "model based predictive control", "control predictivo basado en modelo",
                    "control predictivo basado en modelos", "control predictivo por modelo", "control predictivo de modelo",
                    "control predictivo con modelo", "linear model predictive control", "control predictivo lineal"}}
CLARIFY = {"es": "En SPADE, DPC es control predictivo diferenciable; el direct power control (control directo de potencia) no está implementado en SPADE.",  # acronym collision
           "en": "In SPADE, DPC is differentiable predictive control; direct power control is not implemented in SPADE."}  # acronym collision
_DIRECT = re.compile(r"\b(direct\s+power\s+control|control\s+directo\s+de\s+potencia)\b", re.I)
_NEGATION = re.compile(r"\b(not|isn'?t|is\s+not|no\s+es|no\s+est[aá]|no\s+corresponde|no\s+se\s+refiere|no\s+implementa|distint[oa]|different|"
                       r"no\s+confundir|not\s+to\s+be\s+confused|doesn'?t|does\s+not|no\s+lo\s+implementa|ni\b)\b", re.I)
_WORD = r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][\wÁÉÍÓÚÜÑáéíóúüñ-]*"


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return re.sub(r"[^a-z]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def _case(new: str, old: str) -> str:
    return new[0].upper() + new[1:] if old[:1].isupper() else new


def _before_span(words: list, acr: str) -> int | None:
    """Index in ``words`` where the expansion before "(ACR)" starts, or None."""
    last = words[-4:]
    off = len(words) - len(last)
    if not last:
        return None
    if _norm(last[-1]) == "control":  # English form: "<D…> … Control"
        for i, w in enumerate(last):
            if len(w) >= 3 and _norm(w).startswith(acr[0].lower()):
                return off + i
        return None
    for i, w in enumerate(words[-5:]):  # Spanish form: "Control …"
        if _norm(w) == "control":
            return len(words) - len(words[-5:]) + i
    return None


def fix(text: str, lang: str, user_text: str = "") -> tuple[str, list]:
    """The text with SPADE's expansions, and the list of replaced expansions."""
    fixed: list = []
    out = text or ""
    for acr in EXPANSION:
        good = EXPANSION[acr][lang]

        def after(m: re.Match) -> str:  # "DPC (X)"
            x = m.group(2)
            if "control" not in _norm(x) or _norm(x) in ACCEPTED[acr]:
                return m.group(0)
            fixed.append(x)
            return f"{m.group(1)} ({good})"

        out = re.sub(rf"\b({acr})\s*\(([^()\n]{{3,60}})\)", after, out)
        pieces, pos = [], 0
        for m in re.finditer(rf"\(\s*{acr}\s*\)", out):
            head = out[pos:m.start()]
            tail_words = list(re.finditer(_WORD, head[-80:]))
            words = [w.group(0) for w in tail_words]
            # the expansion must touch the parenthesis (only spaces between them)
            if words and head[-80:][tail_words[-1].end():].strip() == "":
                i = _before_span(words, acr)
                if i is not None:
                    start = len(head) - len(head[-80:]) + tail_words[i].start()
                    old = head[start:].rstrip()
                    if _norm(old) not in ACCEPTED[acr]:
                        fixed.append(old)
                        head = head[:start] + _case(good, old) + " "
            pieces.append(head + m.group(0))
            pos = m.end()
        out = "".join(pieces) + out[pos:]
    if _DIRECT.search(user_text or ""):
        if (_DIRECT.search(out) or re.search(r"\bDPC\b", user_text or "")) and CLARIFY[lang] not in out:
            out = out.rstrip() + "\n\n" + CLARIFY[lang]
            fixed.append("clarification")
        return out, fixed
    parts = re.split(r"((?<=[.!?])\s+)", out)  # the separators are kept, so the line breaks survive
    for k in range(0, len(parts), 2):
        if _DIRECT.search(parts[k]) and not _NEGATION.search(parts[k]):
            fixed += [m.group(0) for m in _DIRECT.finditer(parts[k])]
            parts[k] = _DIRECT.sub(lambda m: _case(EXPANSION["DPC"][lang], m.group(0)), parts[k])
    return "".join(parts), fixed


#: round 2026-12-20: "¿qué significa la sigla DPC?" / "what does MPC stand for?" asks only for the meaning of one of
#: SPADE's acronyms; SPADE answers it from EXPANSION, without a model call (the model gave the collision, 41 s)
_MEANING = re.compile(r"\b(sigla|siglas|acr[oó]nimo|acronym|stand\w*\s+for|significa\w*|quiere\s+decir|mean\w*|de\s+qu[eé]\s+viene|"
                      r"qu[eé]\s+abrevia|abreviatura|abbreviat\w*|short\s+for)\b", re.I)
_OTHER_ASK = re.compile(r"\b(d[oó]nde|where|c[oó]mo|how|usa\w*|use|uso|simul\w*|run|corre|por\s+qu[eé]|why|ejemplo|example)\b", re.I)
#: what each acronym names in SPADE (configs/plant_catalog.yaml: the VSC's DPC neural controller; PI or MPC on the DC motors)
MEANING_TEXT = {
    "DPC": {"es": "En SPADE, DPC significa control predictivo diferenciable (differentiable predictive control): el controlador "
                  "neuronal del convertidor VSC. El direct power control (control directo de potencia) no está implementado en SPADE.",  # acronym collision
            "en": "In SPADE, DPC stands for differentiable predictive control: the neural controller of the VSC converter. "
                  "Direct power control is not implemented in SPADE."},  # acronym collision
    "MPC": {"es": "En SPADE, MPC significa control predictivo basado en modelo (model predictive control): uno de los dos "
                  "controladores de los motores DC, junto al PI.",
            "en": "In SPADE, MPC stands for model predictive control: one of the two controllers of the DC motors, with PI."},
}


def meaning_question(text: str) -> str | None:
    """The acronym (DPC or MPC) whose meaning alone the text asks, or None."""
    t = text or ""
    found = [a for a in EXPANSION if re.search(rf"\b{a}\b", t)]
    collision_q = found == ["DPC"] and _DIRECT.search(t) and re.search(r"[?¿]", t)  # "¿DPC es control directo de potencia?"
    if len(found) != 1 or not (_MEANING.search(t) or collision_q) or _OTHER_ASK.search(t) or (_DIRECT.search(t) and found != ["DPC"]):
        return None
    return found[0]


def meaning_answer(acr: str, lang: str) -> str:
    return MEANING_TEXT[acr][lang]
