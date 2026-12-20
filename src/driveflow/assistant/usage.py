"""Usage cards: "how do I …?" answered from SPADE's own code (AI-N55 v8, change 1, Luciano's D4 of 2026-12-14).

A question about using SPADE ("How do I compare two runs?", "¿Dónde veo el historial de experimentos?") is not general
theory. It gets a **usage card** for the page that does it, and the model only adds one sentence. Nothing here uses the
LLM:

- **what the page is for:** the page's ``what`` and ``when`` in configs/assistant_catalog.yaml;
- **its controls:** the labels of the Streamlit widgets of the page's view (``st.selectbox("Controller", …)``,
  ``st.button("Start tuning")``, ``st.tabs([...])``), read from src/driveflow/viz/views/<view>.py with ``ast``, in
  source order;
- **names in English and Spanish:** the page title and the first Spanish name of configs/assistant_synonyms.yaml;
- **Spanish words of the question:** bridged to the interface's English words by configs/assistant_usage_terms.yaml,
  a fixed table.

``match_pages(text)`` scores every page by the question's words (documented weights and threshold below);
``card(page_id, text, lang)`` builds the card.
"""

from __future__ import annotations

import ast
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
VIEWS = REPO / "src/driveflow/viz/views"
TERMS = REPO / "configs/assistant_usage_terms.yaml"

#: "how do I …?", "where do I …?", "is there a way to …?", "¿cómo exporto …?", "¿dónde veo …?", "¿puedo …?". A Spanish
#: "cómo" followed by a verb in the first person ("exporto", "veo", "descargo") is a usage question too.
USAGE_Q = re.compile(
    r"^\W*(how\s+(do|can|could|should|would)\s+i\b|how\s+to\b|where\s+(do|can|could|should)\s+i\b|where\s+(is|are)\s+(the\s+)?\w+|"
    r"is\s+there\s+a\s+way\s+to\b|can\s+i\b|which\s+page\b|what\s+page\b|in\s+which\s+page\b|on\s+which\s+page\b|"
    r"c[oó]mo\s+(puedo|podr[ií]a|se\s+puede|hago|hacer)\b|c[oó]mo\s+\w+o\b|d[oó]nde\s+\w+|hay\s+(alguna\s+)?(forma|manera)\b|"
    r"puedo\b|qu[eé]\s+p[aá]gina\b|en\s+qu[eé]\s+p[aá]gina\b)", re.I)
#: AI-N72 / plan 2026-12-19 (F0.2): "quiero usar el PLECS studio" and "no sé cómo usar X" are about using SPADE, anywhere in the text
USAGE_ANY = re.compile(
    r"\b(quiero|quisiera|me\s+gustar[ií]a)\s+(usar|utilizar|probar|ocupar)\b|\bno\s+s[eé]\s+c[oó]mo\s+(usar|utilizar|se\s+usa)\b|"
    r"\bay[uú]dame\s+a\s+(usar|utilizar)\b|\bc[oó]mo\s+(se\s+)?(usa|utiliza|uso|utilizo|ocupa|ocupo)\b|\bdame\s+(un\s+)?ejemplo|"
    r"\bqu[eé]\s+par[aá]metros\s+(le\s+)?(pongo|poner|ponerle|uso)\b|"
    r"\bi\s+(want|would\s+like|'d\s+like)\s+to\s+(use|try)\b|\b(do\s*n[o']?t|do\s+not)\s+know\s+how\s+to\s+use\b|\bhelp\s+me\s+use\b|"
    r"\bhow\s+(do\s+i|to|can\s+i)\s+use\b|\bgive\s+me\s+an?\s+example\b|\bwhat\s+parameters\s+(should|do)\s+i\b", re.I)

#: the widget calls whose first argument is a label shown on the page
_INPUTS = ("selectbox", "radio", "multiselect", "file_uploader", "select_slider")
_ACTIONS = ("button", "form_submit_button", "download_button")
_NAV = re.compile(r"(previous|next|refresh|continue|back\b|^◀|▶$)", re.I)
_SKIP_INPUT = re.compile(r"^(seed|random seed|reason|search)\b", re.I)

STOP = set("""a an the of to in on for with and or is are be do does did i my me can could should would how where what which there
way it this that see from into at by spade page pages tab using use want need about some any
el la los las un una unos unas de del al en con por para y o que como donde cual cuales es son se mi mis me yo puedo hago
hay forma manera alguna algun esta este estan veo ver uso usar pagina paginas spade""".split())
#: plan 2026-12-19 (F0.2): the words of a request for help, not of a feature ("dame ejemplo de utilizaciones, qué parámetros
#: ponerle"). Only the page match skips them; STOP (shared with feature_match) is unchanged.
REQUEST_WORDS = set(
    """quiero quisiera utilizo utilizar utiliza utilizaciones utilizacion usa usos ocupar probar dame ejemplo ejemplos parametro parametros
    poner ponerle pongo ayudame ayuda sabes se no help example examples parameters parameter put set try like would give""".split())

#: weights of a question word found in a page's names, in its controls, or in its catalog text (match_pages)
W_NAME, W_CONTROL, W_TEXT = 3, 2, 1
#: relevance threshold (documented in ai_n55_v8_criteria.md): the best page needs a score of THRESHOLD and must cover
#: at least COVERAGE of the question's own words (so a question about something SPADE does not have, "How do I export to
#: PSIM?", gets no card); a second page is added only when it passes both and is within MARGIN of the best
THRESHOLD, COVERAGE, MARGIN = 3, 0.5, 1


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def is_usage_question(text: str) -> bool:
    """A question about using SPADE, from the user's words alone. A request with a quantity and a unit is a
    configuration, not a usage question ("How do I simulate the DC motor at 100 rad/s?")."""
    from driveflow.assistant import guardrails

    t = (text or "").strip()
    return bool(USAGE_Q.search(t) or USAGE_ANY.search(t)) and not guardrails.user_quantities(t)


@lru_cache(maxsize=1)
def _terms() -> list:
    data = yaml.safe_load(TERMS.read_text(encoding="utf-8"))["terms"]
    return sorted(((norm(k), norm(v)) for k, v in data.items()), key=lambda kv: -len(kv[0]))


def _bridge(word: str) -> str:
    for key, en in _terms():
        if (len(key) >= 5 and word.startswith(key)) or word == key:
            return en
    return word


def _stem(word: str) -> str:
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):  # runs -> run, alerts -> alert
        word = word[:-1]
    return word[:5] if len(word) > 5 else word


def words(text: str, bridge: bool = True) -> set:
    out = set()
    for w in norm(text).split():
        if w in STOP or w in REQUEST_WORDS or len(w) < 2 or w.isdigit():
            continue
        for x in (_bridge(w) if bridge else w).split():
            if x not in STOP and x not in REQUEST_WORDS:
                out.add(_stem(x))
    return out


def _view_file(entry: dict) -> Path | None:
    for mod in yaml.safe_load(str(entry.get("implemented_by") or "[]")) if isinstance(entry.get("implemented_by"), str) else entry.get("implemented_by") or []:
        if str(mod).startswith("driveflow.viz.views."):
            p = VIEWS / (str(mod).rsplit(".", 1)[1] + ".py")
            if p.exists():
                return p
    return None


def controls(path: Path) -> list:
    """(kind, label) of every widget with a literal label in a view, in source order. Tabs give one entry per tab."""
    out = []
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.args):
            continue
        kind, a = n.func.attr, n.args[0]
        if kind in (*_INPUTS, *_ACTIONS) and isinstance(a, ast.Constant) and isinstance(a.value, str):
            out.append((n.lineno, kind, a.value))
        elif kind == "tabs" and isinstance(a, ast.List):
            labels = [e.value for e in a.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            labels = [re.sub(r":material/[a-z_]+:\s*", "", x).strip() for x in labels]
            out += [(n.lineno + i / 100, "tab", x) for i, x in enumerate(labels) if x]
    return [(k, " ".join(lbl.split())) for _ln, k, lbl in sorted(out, key=lambda r: r[0])]


@lru_cache(maxsize=1)
def pages() -> dict:
    """page id -> {title, es, url, what, when, controls} for every page of the catalog."""
    from driveflow.assistant import spade_map
    from driveflow.assistant.catalog import load_catalog

    syn = spade_map.synonyms()
    out = {}
    for k, e in load_catalog()["entries"].items():
        if e.get("kind") != "page":
            continue
        stem = Path(str(e.get("page", ""))).stem
        view = _view_file(e)
        s = syn.get(k) or {}
        out[k] = {"title": str(e.get("title", k)), "es": list(s.get("es") or [])[:1], "aliases": [*(s.get("es") or []), *(s.get("en") or [])],
                  "url": "/" if stem == "overview" else f"/{stem}", "what": str(e.get("what", "")), "when": str(e.get("when", "")),
                  "controls": controls(view) if view else []}
    return out


@lru_cache(maxsize=1)
def _index() -> dict:
    idx = {}
    for k, p in pages().items():
        idx[k] = {"name": words(" ".join([p["title"], *p["aliases"]])), "control": words(" ".join(lbl for _k, lbl in p["controls"])),
                  "text": words(p["what"] + " " + p["when"])}
    return idx


def scores(text: str) -> dict:
    """page id -> (score, coverage): the weighted sum over the question's words, and the share of them the page has."""
    q = words(text)
    out = {}
    for k, ix in _index().items():
        s = hit = 0
        for w in q:
            v = W_NAME if w in ix["name"] else W_CONTROL if w in ix["control"] else W_TEXT if w in ix["text"] else 0
            s += v
            hit += v > 0
        out[k] = (s, hit / len(q) if q else 0.0)
    return out


_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,}\b")


@lru_cache(maxsize=1)
def _vocabulary() -> set:
    out = set()
    for ix in _index().values():
        out |= ix["name"] | ix["control"] | ix["text"]
    return out


def unknown_acronyms(text: str) -> list:
    """Acronyms of the question (FPGA, OPC, PSIM, MPPT) that no page's names, controls or description contain: the
    question is about something SPADE does not have, so no usage card is shown ("not documented" stays possible)."""
    vocab = _vocabulary()
    return [a for a in _ACRONYM.findall(text or "") if a != "SPADE" and _stem(a.lower()) not in vocab]


def match_pages(text: str) -> list:
    """The page (or two) whose names, controls and description the question names, best first; [] when none passes
    THRESHOLD and COVERAGE."""
    if unknown_acronyms(text):
        return []
    ok = [(k, s) for k, (s, cov) in scores(text).items() if s >= THRESHOLD and cov >= COVERAGE]
    ranked = sorted(ok, key=lambda kv: (-kv[1], kv[0]))
    if not ranked:
        return []
    out = [ranked[0][0]]
    if len(ranked) > 1 and ranked[0][1] - ranked[1][1] <= MARGIN:
        out.append(ranked[1][0])
    return out


def _first_sentence(t: str) -> str:
    from driveflow.assistant.spade_map import _first_sentence

    return _first_sentence(t, limit=200)


_TXT = {
    "en": {"title": "How to: {name}", "open": "Open the {name} page (menu, or the URL {url}).", "choose": "Choose {labels}.",
           "press": "Press {label}.", "see": "See the result in {labels}.", "for": "For your question: {label}.",
           "what": "what it is for", "when": "when", "steps": "steps", "and": "and"},
    "es": {"title": "Cómo: {name}", "open": "Abre la página {name} (menú, o la URL {url}).", "choose": "Elige {labels}.",
           "press": "Pulsa {label}.", "see": "Mira el resultado en {labels}.", "for": "Para tu pregunta: {label}.",
           "what": "para qué sirve", "when": "cuándo", "steps": "pasos", "and": "y"},
}


def _q(label: str) -> str:
    return f"«{label}»"


def _join(labels: list, lang: str) -> str:
    labels = [_q(x) for x in labels]
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + f" {_TXT[lang]['and']} " + labels[-1]


def steps(page_id: str, text: str, lang: str) -> list:
    """3 to 5 steps from the page's controls, in source order: open the page, choose its first inputs, press its first
    action, see its tabs; plus the control the question names, when there is one."""
    p, T = pages()[page_id], _TXT[lang]
    name = p["title"] + (f" ({p['es'][0]})" if lang == "es" and p["es"] and norm(p["es"][0]) != norm(p["title"]) else "")
    out = [T["open"].format(name=name, url=p["url"])]
    ctrls = p["controls"]
    first_action = next((i for i, (k, lbl) in enumerate(ctrls) if k in _ACTIONS and not _NAV.search(lbl)), None)
    before = ctrls[:first_action] if first_action is not None else ctrls
    inputs = [lbl for k, lbl in before if k in _INPUTS and not _SKIP_INPUT.search(lbl)][:2]
    if inputs:
        out.append(T["choose"].format(labels=_join(inputs, lang)))
    if first_action is not None:
        out.append(T["press"].format(label=_q(ctrls[first_action][1])))
    tabs = [lbl for k, lbl in ctrls if k == "tab"][:4]
    if tabs:
        out.append(T["see"].format(labels=_join(tabs, lang)))
    q = words(text)
    named = [lbl for k, lbl in ctrls if words(lbl) & q and _q(lbl) not in " ".join(out)]
    if named:
        out.append(T["for"].format(label=_q(named[0])))
    return out[:5]


def card(page_id: str, text: str, lang: str) -> dict:
    p, T = pages()[page_id], _TXT[lang]
    name = p["title"] + (f" ({p['es'][0]})" if lang == "es" and p["es"] and norm(p["es"][0]) != norm(p["title"]) else "")
    lines = [f"{T['what']}: {_first_sentence(p['what'])}"]
    if p["when"]:
        lines.append(f"{T['when']}: {_first_sentence(p['when'])}")
    lines += [f"{i}. {s}" for i, s in enumerate(steps(page_id, text, lang), 1)]
    return {"tool": "usage", "title": T["title"].format(name=name), "lines": lines, "source": "configs/assistant_catalog.yaml",
            "page": page_id, "url": p["url"]}
