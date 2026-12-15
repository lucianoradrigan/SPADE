"""Deterministic query rewriting for search_docs: the pipeline engine's glossary (PLAN_V040 B4), brought to the agent
(round 2026-12-15, T3.2, D4).

SPADE's documentation is in English and search_docs matches words, so a Spanish question or a paraphrase ("graphical
interface" for the GUI) often finds nothing. The pipeline tries the user's text, then its content words, then those words
translated / mapped through this glossary. No model is involved; a word missing here simply stays as it is.
"""
from __future__ import annotations

import re
import unicodedata

#: Spanish → English (accents removed before lookup)
ES_EN = {
    "corrida": "run", "corridas": "runs", "lance": "launched", "lancé": "launched", "resultados": "results", "resultado": "results",
    "exportar": "export", "exporto": "export", "exporta": "export", "descargar": "download", "descargo": "download",
    "grafico": "plot", "graficos": "plots", "grafica": "plot", "graficas": "plots", "figuras": "figures",
    "planta": "plant", "plantas": "plants", "interfaz": "interface", "grafica_interfaz": "GUI", "pagina": "page", "paginas": "pages",
    "duracion": "duration", "simulacion": "simulation", "semilla": "seed", "semillas": "seeds", "repito": "reproduce",
    "repetir": "reproduce", "reproducir": "reproduce", "modelo": "model", "modelos": "models", "nube": "cloud",
    "asistente": "assistant", "borrador": "draft", "panel": "panel", "terminal": "CLI command line", "consola": "CLI",
    "sintonizo": "tune tuning", "sintonizar": "tune tuning", "controlador": "controller", "controladores": "controllers",
    "parametros": "parameters", "motor": "motor", "propio": "own custom", "cargo": "load", "cargar": "load",
    "fallas": "fault", "falla": "fault", "inyeccion": "injection", "modulo": "module", "activo": "enable",
    "codigo": "code", "microcontrolador": "microcontroller embedded edge", "genera": "generate export",
    "escalon": "step", "carga": "load", "trabajos": "jobs", "trabajo": "job", "cola": "queue", "experimento": "experiment",
    "experimentos": "experiments", "terminado": "finished", "documentacion": "documentation", "instalar": "install",
    "instalo": "install", "iniciar": "start", "inicio": "start", "abrir": "open", "abro": "open", "elijo": "choose select",
    "elegir": "choose select", "clave": "key", "licencia": "license", "complemento": "plugin", "usar": "use", "uso": "use",
}
#: paraphrases → the documentation's own words (English, after translation)
SYNONYMS = {
    "graphical": "spade gui", "interface": "spade gui", "gui": "spade gui", "plots": "results plots", "plot": "results plots",
    "figures": "results plots", "cloud": "cloud models", "microcontroller": "C2000 export", "code": "C2000 export",
    "embedded": "C2000 export", "terminal": "spade command", "cli": "spade command", "tune": "tuning", "runs": "runs history",
    "launched": "runs history",
}
_STOP = {"spade", "como", "where", "what", "with", "from", "that", "this", "para", "donde", "puedo", "quedan", "veo",
         "how", "can", "does", "the", "una", "unos", "the", "mis", "mi", "my", "your", "hay"}


def _plain(word: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", word.lower()) if unicodedata.category(c) != "Mn")


def content_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]{3,}", text) if _plain(w) not in _STOP]


def queries(text: str) -> list[str]:
    """The search queries to try in order (duplicates removed): the text, its content words, the mapped words."""
    words = content_words(text)
    mapped = []
    for w in words:
        en = ES_EN.get(_plain(w), w)
        mapped.append(en)
    focused = [SYNONYMS[part.lower()] for m in mapped for part in m.split() if part.lower() in SYNONYMS]
    out = []
    for q in (text, " ".join(words), " ".join(mapped), *focused):
        if q and q not in out:
            out.append(q)
    return out


def translated(text: str) -> list[str]:
    """Round 2026-12-15 (T3.2): the queries to try, in order, when the user's own words find nothing: the content words
    mapped to the documentation's English words (``ES_EN``), then each focused phrase of ``SYNONYMS`` on its own. Empty when
    nothing maps."""
    words = content_words(text)
    translated_words = [ES_EN[_plain(w)] for w in words if _plain(w) in ES_EN and ES_EN[_plain(w)].lower() != _plain(w)]
    if not translated_words:
        return []  # an English query, or Spanish words the glossary does not know: nothing to add (no paraphrase guessing)
    mapped = [ES_EN.get(_plain(w), w) for w in words]
    focused = [SYNONYMS[part.lower()] for m in translated_words for part in m.split() if part.lower() in SYNONYMS]
    out = []
    joined = " ".join(mapped)
    if joined:
        out.append(joined)
    for q in focused:
        if q not in out:
            out.append(q)
    return out
