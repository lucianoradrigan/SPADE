"""AI-N72: a tolerant, deterministic match of a request's words against SPADE's features (round hotfix v0.4.1, H1).

Luciano's test of v0.4.0: "quiero usar el PLCS plan estudio pero no se como, me das un resumen y un ejemplo de como
usarlo?". The assistant did not recognise PLECS Plant Studio, explained Tuning Studio instead and showed "No
documentation found" in the same turn. This module finds which SPADE feature a request names, tolerating typos, and
says whether the match is clear, doubtful or absent. It uses no LLM.

**Features:** every entry of SPADE's map (docs/assistant/SPADE_MAP.json, generated from the code by
scripts/build_spade_map.py) of kind page, plant, controller, job or feature, with its name and its Spanish and English
aliases from configs/assistant_synonyms.yaml.

**Method:**
1. Words. The request and every alias are normalised (lower case, accents removed, only letters and digits) and split
   into words; stop words (``usage.STOP`` plus a few request words such as "quiero", "resumen", "example") are dropped.
2. Word similarity. 1 − edit distance / length of the longer word (Levenshtein, with an adjacent transposition
   counted as one edit: "modle"/"model" 0.80). Words of 3 letters or fewer must be equal
   ("PI" is not "PID"); otherwise a pair counts when the similarity is at least ``WORD_SIM`` (0.75: "plcs"/"plecs" 0.80,
   "estudio"/"studio" 0.86, "modelika"/"modelica" 0.88).
3. Alias score. Each word of the alias is weighted by its rarity among all aliases (inverse document frequency), so a
   word that many features share ("studio", "motor", "control") weighs less than "plecs" or "tuning". The score is the
   weighted share of the alias's words found in the request, each counted with its similarity. A feature's score is the
   best of its aliases. An alias written exactly (all its words equal and in order) scores 1 and marks the match exact.
4. Verdict on the best feature:
   - **clear:** score ≥ ``CLEAR`` (0.80) and every other feature at least ``MARGIN`` (0.15) lower;
   - **doubtful:** score ≥ ``DOUBT`` (0.55), or two features within ``MARGIN`` of each other. The assistant asks with
     options (the features within ``MARGIN`` of the best, at most 3);
   - **none:** below ``DOUBT``, unless a word of the request is in the names of two or three features only ("the
     studio": PLECS Plant Studio, Tuning Studio), which is doubtful too (page names only).
   Adjacent request words are also compared written together ("open modelika" against "OpenModelica"). Among exact
   matches, the longer alias wins ("plecs sweep" is the PLECS sweep job). A feature without a page of its own and the
   page that hosts it count as one (``_fold_hosts``): the page is kept.
5. When the assistant uses it (core/loop.py): only for a feature question; a clear match changes the route only when
   a word matched with a typo (similarity < 1); a doubtful match is asked about only when it has a typo or is vague,
   and no usage card was found by the usual path. Names written correctly keep the usual path.

``resolve(text)`` returns the verdict; ``is_feature_question(text)`` says whether the request asks about a feature (what
it is, how to use it, an example, where it is, what it needs, whether something is possible), so that a configuration
request is never rerouted.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache

from driveflow.assistant import spade_map, usage

#: word similarity needed for a pair of words of 4 letters or more
WORD_SIM = 0.75
#: verdict thresholds on the feature score (module docstring)
CLEAR, DOUBT, MARGIN = 0.80, 0.55, 0.15
#: kinds of map entries that are features a user can ask about
KINDS = ("page", "plant", "controller", "job", "feature")

#: request words that carry no feature name (on top of usage.STOP)
EXTRA_STOP = set("""quiero queria quisiera usar usarlo usarla utilizar utilizarlo resumen ejemplo ejemplos como sirve funciona explica
explicame explicar dame das me puedes podrias ayuda ayudame saber se no si pero algo eso esto tiene tienen hace hacer necesito necesita
want wanted use using used summary example examples explain tell show give know dont don does work works help please need needs
what whats is it its can could would there have has about of thing things feature function""".split())

#: a question about a feature: what it is, how to use it, an example, where it is, what it needs, whether it can be done
_ASKS = re.compile(
    r"\b(qu[eé]\s+es|qu[eé]\s+son|para\s+qu[eé]\s+sirve|c[oó]mo\s+(se\s+)?(usa|uso|utiliza|ocupa|ocupo|funciona|hago|puedo)|no\s+s[eé]\s+c[oó]mo|"
    r"resumen|ejemplo|expl[ií]ca|d[oó]nde\s+(est[aá]|encuentro|veo|queda)|qu[eé]\s+necesito|se\s+puede|puedo|hay\s+(alg[uú]n|una?)|"
    r"h[aá]blame\s+de|ayuda\s+con|quiero\s+usar|no\s+(encuentro|hallo|veo)|can'?t\s+find|cannot\s+find|"
    r"what\s+is|what's|what\s+are|how\s+(do|can|does|to)\b|example|summary|explain|where\s+(is|are|can|do)|what\s+do\s+i\s+need|"
    r"is\s+it\s+possible|can\s+(i|spade|it|you)\b|is\s+there|tell\s+me\s+about|help\s+(me\s+)?with|i\s+want\s+to\s+use|don'?t\s+know\s+how)\b",
    re.I)


def _lev(a: str, b: str) -> int:
    """Edit distance with adjacent transpositions counted as one edit (optimal string alignment): "modle" -> "model" is 1."""
    if a == b:
        return 0
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


@lru_cache(maxsize=200_000)
def word_sim(a: str, b: str) -> float:
    """1 − edit distance / longer length; words of 3 letters or fewer must be equal."""
    if a == b:
        return 1.0
    if min(len(a), len(b)) <= 3:
        return 0.0
    if 1.0 - abs(len(a) - len(b)) / max(len(a), len(b)) < WORD_SIM:  # the distance is at least the length difference
        return 0.0
    s = 1.0 - _lev(a, b) / max(len(a), len(b))
    return s if s >= WORD_SIM else 0.0


@lru_cache(maxsize=4096)
def _words_t(text: str) -> tuple:
    return tuple(w for w in spade_map.norm(text).split() if w not in usage.STOP and w not in EXTRA_STOP and (len(w) >= 2 or w.isdigit()))


def _words(text: str) -> list:
    return list(_words_t(text))




@lru_cache(maxsize=1)
def features() -> dict:
    """id -> {name, kind, aliases: [list of word lists]} for every feature of the map."""
    data = json.loads(spade_map.MAP_JSON.read_text(encoding="utf-8"))
    out = {}
    for e in data["entries"]:
        if e["kind"] not in KINDS:
            continue
        aliases = []
        for a in [e["name"], *e.get("es", []), *e.get("en", []), *e.get("match", [])]:  # match: descriptive phrases (H6)
            w = _words(a)
            if w and w not in aliases:
                aliases.append(w)
        out[e["id"]] = {"name": e["name"], "kind": e["kind"], "aliases": aliases, "what": e.get("what", ""), "url": e.get("url"), "vague_name": e.get("vague_name", True),
                        "host_title": e.get("where_page")}
    pages = {f["name"]: fid for fid, f in out.items() if f["kind"] == "page"}
    for f in out.values():  # a feature without a page of its own (kind feature) names the page that hosts it
        f["host"] = pages.get(f.pop("host_title") or "")
    return out


@lru_cache(maxsize=1)
def _idf() -> dict:
    df: dict = {}
    feats = features()
    for f in feats.values():
        for w in {w for a in f["aliases"] for w in a}:
            df[w] = df.get(w, 0) + 1
    n = len(feats)
    return {w: math.log(1 + n / c) for w, c in df.items()}


def _request_words(text: str) -> list:
    """The request's words plus each pair of adjacent words written together ("open modelika" -> "openmodelika")."""
    w = _words(text)
    return w + [a + b for a, b in zip(w, w[1:])]


def _alias_score(alias: list, req: list) -> tuple[float, bool, list]:
    idf = _idf()
    tot = got = 0.0
    used, sims = [], []
    for w in alias:
        best, at = 0.0, None
        for u in req:
            s = word_sim(w, u)
            if s > best:
                best, at = s, u
        wt = idf.get(w, 1.0)
        tot += wt
        got += wt * best
        if at:
            used.append(at)
            sims.append(best)
    exact = bool(alias) and f" {' '.join(alias)} " in f" {' '.join(req)} "
    # rounded: a similarity of exactly CLEAR must not depend on the last bit of the word weights
    return (1.0 if exact else (round(got / tot, 12) if tot else 0.0)), exact, used, sims


@dataclass
class Match:
    verdict: str  # "clear" | "doubtful" | "none"
    best: str | None = None
    score: float = 0.0
    exact: bool = False
    options: list = field(default_factory=list)  # [(id, score)], best first
    words: list = field(default_factory=list)  # the request's words that matched the best feature
    typo: bool = False  # a word of the best feature matched only approximately (similarity < 1)
    vague: bool = False  # no feature reached DOUBT; the options share a word of their page names


def scores(text: str) -> list:
    """[(feature id, score, exact, matched words, words of the exact alias, typo)], best first. Among exact matches the longer
    alias wins ("plecs sweep" names the PLECS sweep job, not only PLECS)."""
    req = _request_words(text)
    out = []
    for fid, f in features().items():
        best = (0.0, False, [], 0, False)
        for a in f["aliases"]:
            sc, ex, used, sims = _alias_score(a, req)
            cand = (sc, ex, used, len(a) if ex else 0, bool(sims) and min(sims) < 1.0)
            if (cand[0], cand[1], cand[3]) > (best[0], best[1], best[3]):
                best = cand
        if best[0] > 0:
            out.append((fid, *best))
    return sorted(out, key=lambda r: (-r[1], -r[4], r[0]))


def _shared_name_words(text: str) -> list:
    """Vague requests ("tell me about the studio"): the pages whose own name has a word of the request, when that word
    belongs to two or three page names only. Used only when no feature reaches DOUBT."""
    req = _words(text)
    hits: dict = {}
    for fid, f in features().items():
        if f["kind"] != "page" or not f["vague_name"]:  # vague_name: false in assistant_synonyms.yaml (2026-12-26)
            continue
        for w in (f["aliases"][0] if f["aliases"] else []):
            if any(word_sim(w, u) for u in req):
                hits.setdefault(w, []).append(fid)
    groups = [sorted(v) for v in hits.values() if 2 <= len(v) <= 3]
    return groups[0] if groups else []


def _fold_hosts(ranked: list) -> list:
    """A feature and the page that hosts it are one thing to the user (PLECS and PLECS Plant Studio): when both are
    ranked, the feature is dropped and the page keeps the better score."""
    feats = features()
    by = {r[0]: r for r in ranked}
    out = []
    for r in ranked:
        host = feats.get(r[0], {}).get("host")
        if host and host in by:
            h = by[host]
            if (r[1], r[2]) > (h[1], h[2]):
                by[host] = (host, *r[1:])
            continue
        out.append(r)
    return sorted((by[r[0]] for r in out), key=lambda r: (-r[1], -r[4], r[0]))


def resolve(text: str) -> Match:
    ranked = _fold_hosts(scores(text))
    if not ranked or ranked[0][1] < DOUBT:
        shared = _shared_name_words(text)
        if shared:
            return Match("doubtful", shared[0], 0.0, False, [(f, 0.0) for f in shared], vague=True)
        return Match("none")
    fid, sc, exact, used, n_words, typo = ranked[0]
    close = [(f, s) for f, s, *_r in ranked if s >= DOUBT and sc - s < MARGIN]
    if sc >= CLEAR and len(close) == 1:
        return Match("clear", fid, sc, exact, close, used, typo)
    if exact and not any(e and n >= n_words for f, s, e, _u, n, _t in ranked[1:]):
        return Match("clear", fid, sc, exact, close[:1], used, typo)
    return Match("doubtful", fid, sc, exact, close[:3], used, typo or any(t for f, s, _e, _u, _n, t in ranked if (f, s) in close))


def is_feature_question(text: str) -> bool:
    """A question about a feature (not a configuration request: a request with a quantity and a unit never is)."""
    from driveflow.assistant import guardrails

    return bool(_ASKS.search(text or "")) and not guardrails.user_quantities(text or "")


#: the clarifying question (AI-N72): the assistant never picks one feature for another; it asks, with the options
CLARIFY = {"es": "¿Te refieres a {opts}? Dime cuál y te explico cómo usarla.",
           "en": "Do you mean {opts}? Tell me which one and I will explain how to use it."}
OR = {"es": " o ", "en": " or "}
SOMETHING_ELSE = {"es": "otra cosa", "en": "something else"}
#: the answer named a feature other than the one the user asked about (AI-N72): replaced, never shown
ABOUT = {"es": "Esto es sobre {name}: la tarjeta muestra para qué sirve y los pasos.",
         "en": "This is about {name}: the card shows what it is for and the steps."}
#: the turn showed "No documentation found" and the answer still described a feature the user did not name (AI-N72)
NODOC = {"es": "No lo tengo documentado en SPADE. Si buscas una página o función concreta, dime su nombre.",
         "en": "This is not documented in SPADE. If you are looking for a specific page or feature, tell me its name."}
#: every answer about PLECS (AI-N72, rule 3): what the code requires, and that real PLECS has never been run in SPADE
#: (src/driveflow/viz/views/plecs_plant_studio.py; docs/VALIDATION_SUMMARY.md §8.2 and §11)
PLECS_NOTE = {
    "es": "Sobre PLECS en SPADE: generar datos necesita PLECS Standalone instalado y con licencia en este computador, con RPC "
          "activado; también puedes subir una FMU exportada desde PLECS (Model Exchange corre sin PLECS; Co-Simulation necesita "
          "PLECS y su licencia). PLECS real nunca se ha ejecutado en SPADE: esas rutas solo se probaron contra un doble de prueba.",
    "en": "About PLECS in SPADE: generating datasets needs PLECS Standalone installed and licensed on this computer, with RPC "
          "enabled; you can also upload an FMU exported from PLECS (Model Exchange runs without PLECS; Co-Simulation needs PLECS "
          "and its licence). Real PLECS has never been run in SPADE: those paths were tested only against a test double."}
PLECS_FEATURES = ("plecs_plant_studio", "job_plecs_sweep")


def clarify_text(m: Match, lang: str) -> str:
    names = [features()[f]["name"] for f, _s in m.options] or [features()[m.best]["name"]]
    if len(names) == 1:
        names.append(SOMETHING_ELSE[lang])
    opts = ", ".join(names[:-1]) + OR[lang] + names[-1]
    return CLARIFY[lang].format(opts=opts)


def names_plecs(text: str) -> bool:
    """The text names PLECS, also with a typo ("PLCS", "plecks")."""
    return any(word_sim("plecs", w) for w in spade_map.norm(text).split())


@lru_cache(maxsize=1)
def _page_names() -> dict:
    return {fid: f["name"] for fid, f in features().items() if f["kind"] == "page"}


def other_pages_named(answer: str, user_text: str, intended: str | None) -> list:
    """Page names that the answer names but neither the user's words (tolerantly) nor the intended feature do."""
    a, u = f" {spade_map.norm(answer)} ", _request_words(user_text)
    out = []
    for fid, name in _page_names().items():
        n = spade_map.norm(name)
        if fid == intended or not n or f" {n} " not in a:
            continue
        al = _words(name)
        if al and _alias_score(al, u)[0] >= DOUBT:
            continue
        out.append(name)
    return out


# ---- round 2026-12-21 (F8 n02 of bank D): "can SPADE …?" about something nothing in SPADE documents ----------------------
#: a yes/no question about what SPADE can do
_CAN_SPADE = re.compile(r"^\W*(can|could|does|do|is\s+there|will)\s+(spade|it|the\s+(platform|tool))\b|"
                        r"^\W*(spade\s+)?(puede|podr[ií]a|permite|tiene|soporta|admite)\b.*\bspade\b|^\W*¿?\s*spade\s+(puede|podr[ií]a|permite|tiene|soporta|admite)\b|"
                        r"^\W*¿?\s*(puede|podr[ií]a)\s+spade\b|^\W*¿?\s*(se\s+puede|hay\s+forma\s+de)\b.*\ben\s+spade\b", re.I)
_QUESTION_WORDS = re.compile(r"\b(can|could|does|do|is|there|will|spade|it|the|platform|tool|puede|podr[ií]a|permite|tiene|soporta|admite|"
                             r"se|hay|forma|de|en|a|an|un|una|el|la|los|las)\b|[¿?¡!.,]", re.I)


def undocumented_capability(text: str) -> str | None:
    """The search query of a "can SPADE …?" question that no page, feature, plant or document of SPADE covers, else None.
    The answer is then NODOC, from the code's own search (no model call)."""
    from driveflow.assistant import tools, usage
    from driveflow.assistant.catalog import search_docs
    from driveflow.assistant.core.policy import SessionState

    if not _CAN_SPADE.search(text or "") or usage.match_pages(text):
        return None
    m = resolve(text)
    if m.verdict == "clear":  # a doubtful match ("PSIM" near "PLECS") still needs the search below to find something
        return None
    st = SessionState()
    if any(x.get("plant") for x in (tools.recommend_plant(st, text).get("matches") or [])):
        return None
    query = " ".join(_QUESTION_WORDS.sub(" ", text).split())
    if len(query.split()) < 2 or (search_docs(st, query=query).get("hits") or []):
        return None
    return query
