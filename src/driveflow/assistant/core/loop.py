"""The bounded tool loop of the assistant and its trace (task F1.3).

One user turn: the model gets the conversation and ONLY the tools ``policy.visible_tools`` allows
now; every tool call goes through ``policy.check_call`` before it runs; every result (or error) goes
back to the model as a ``tool`` message. The turn ends when the model answers without calling a
tool, or when a limit of configs/assistant.yaml is hit:

- ``max_tool_calls_per_turn``, ``max_model_calls_per_turn``, ``max_tokens_per_turn``;
- three failed tool calls in a row (invalid JSON, refused by the policy, an exception in the tool):
  the turn ends with a message to the user instead of looping.

Errors are never dropped: the model sees them. ``AgentTrace`` keeps every message, call, result
and limit; ``draft_events`` is the record ``draft.audit_trace`` replays (no-invention check).

Loop guards (F1.1 round 2, agreed with Luciano 2026-11-04; designed by reading the F1.1 conversations,
docs/audit/assistant/f1_1_model_choice_round2_rule.md), each switchable in ``guards``:

- ``reject_repeats``: a call identical (tool + arguments) to an earlier one of the same turn is refused;
- ``per_turn_caps``: at most N calls of a tool per turn (search_docs 2, explain_spade 2);
- ``final_answer``: when a limit stops the turn, or the model ends with an empty text, one more model
  call WITHOUT tools asks it to answer with what it has; no turn ends with an empty answer;
- ``objective_needs_plant``: update_objective is hidden until the draft has a plant (policy);
- ``nudge_draft``: in configuration/objective mode, a text-only answer while the draft and objective
  did not change in the turn gets, once, a note to use update_draft / update_objective or to ask;
- ``nudge_docs``: when the user asks about something of SPADE (a finding ID, a page, a tool, "SPADE"),
  a text-only answer before any search_docs / explain_spade gets, once, a note to look it up; an answer
  that then cites no source gets, once, a note to cite it or to say "no lo tengo documentado".

Round 3 (Luciano, 2026-11-04; round 2 found false statements in every configuration):

- ``cards``: explain_spade / search_docs / describe_plant results become verbatim cards with their source
  (``TurnResult.cards``, cards.py), shown by the interface; the model is told to add at most two
  sentences, and a long answer next to cards gets, once, a note to shorten it; plants named in the
  answer get a catalog card;
- ``verified_cite``: the citation of an answer about SPADE must be a docs/ path that exists or a finding
  ID that exists (glossary.verified_citation); otherwise one note;
- ``nodoc_rule``: "no lo tengo documentado" only after search_docs found nothing for two distinct
  queries in the turn; otherwise one note;
- ``glossary_trigger``: the look-up nudge also fires on the generated glossary's terms (glossary.py).

F1.9 (Luciano, 2026-11-04; F1.1 round 3 not met, model pinned for the internal demo):

- ``spade_answer_cards``: for a question about SPADE the user reads the cards plus at most ONE context
  sentence, kept only if its numbers, IDs, parameter names and negations are in the cards (answer.py);
  the card carries the source, so no citation note is sent;
- ``strip_draft_numbers``: in configuration/objective mode, sentences of the final text that contain a
  number of the draft are removed; the draft panel shows the values with their origin chips;
- ``update_draft_retries``: after 1 + N failed update_draft calls in a turn, the turn ends with one
  final call without tools that asks the user for what is missing;
- ``final_think``: the final calls WITHOUT tools are sent with this ``think`` (False): thinking only on
  the calls that choose tools. The "brief" note (an extra model call) is removed.

Demo fixes (Luciano, 2026-11-08):

- before every model call the loop reads the state of the session's jobs (``job_refresher``, default
  ``tools.refresh_jobs``), so the result tools appear only once a job is terminal (policy);
- a result tool refused or failing because its job is still running is NOT an error for the avatar:
  the loop emits the job's state (``running``), never ``error``;
- ``Agent.job_updates()`` is what the interface calls after processing jobs (worker button, /worker,
  the page's 2 s refresh): it reads the jobs, emits their events and, for a job that reached a
  terminal state, returns a fixed assistant message (no model call) with the results card.

AI-N30 harness fixes (Luciano, 2026-11-08, item 3(b); designed by reading F1.11, declared), guard ``harness_v2``:

- the card + one checked sentence answer (``spade_answer``) only in question / undetermined mode; in
  configuration / objective mode a documentation card no longer replaces the assistant's question (F1.11 m02);
- missing REQUIRED draft fields are asked by the interface with a question card (guardrails.missing_card);
- the model's sentences about what SPADE can / cannot do are replaced by the tools' own words in a card,
  and launch / running claims without a launch are removed (guardrails.py);
- in question mode the plants the user names get their catalog card;
- loop notes are sent with the ``system`` role, so the model does not answer them as the user's words
  (F1.11 c06, c08, c10, m01).

Speed guards (request of Luciano, 2026-12-06; docs/audit/assistant/latency_2026-12-06.md §6). All three are
OFF in ``DEFAULT_GUARDS`` and ``GUARDS_OFF``: they change what the user reads or how the model reasons, so they
are switched on only after the paired F1.13 check (docs/audit/assistant/speed_2026-12-06_criteria.md) and
Luciano's OK:

- ``proposal_fixed_text``: a turn whose tool calls produced a proposal (propose_*) or a launch (run_*) ends with a
  fixed sentence (``FIXED_TEXT``) instead of one more model call; the proposal / job card carries the values;
- ``empty_fixed_text``: a model reply that is empty after the turn changed the draft or produced cards ends with a
  fixed sentence instead of the extra final call (an empty reply in any other case keeps the final call);
- ``think_policy``: ``"selective"`` sends ``think: false`` on the tool-choosing calls while the session is in
  ``undetermined`` or ``question`` mode (routing and documentation look-ups); ``None`` keeps ``think`` as configured.

Notes go to the model as a user-role message marked as coming from SPADE, never from the user; they
carry no numbers and are not evidence for the draft (the ledger only records real user messages).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Callable

from driveflow.assistant import events as ev
from driveflow.assistant.core.llm import LLMClient, ModelNotAvailable, RuntimeUnavailable, ToolCall
from driveflow.assistant.core.policy import MODES, RESULT_TOOL_KIND, TERMINAL_JOB_STATES, SessionState, check_call, jobs_running, visible_tools

DEFAULT_TURN_LIMITS = {"max_tool_calls_per_turn": 12, "max_model_calls_per_turn": 16, "max_tokens_per_turn": 60_000}
MAX_CONSECUTIVE_ERRORS = 3
#: round 2026-12-20 (latency, guard direct_proposal): a turn that already used this many model calls and whose draft became
#: ready proposes at once; a shorter turn keeps the model's own proposal and context sentences (F6)
EARLY_PROPOSE_AFTER_CALLS = 3
#: F1.1 round 2: the guards configs/assistant.yaml enables (``guards``). Agent(guards=None) keeps them all off.
DEFAULT_GUARDS = {"reject_repeats": True, "per_turn_caps": {"search_docs": 2, "explain_spade": 2}, "final_answer": True,
                  "objective_needs_plant": True, "nudge_draft": True, "nudge_docs": True,
                  "cards": True, "verified_cite": True, "nodoc_rule": True, "glossary_trigger": True,
                  "spade_answer_cards": True, "strip_draft_numbers": True, "update_draft_retries": 2, "final_think": False, "harness_v2": True,
                  "proposal_fixed_text": False, "empty_fixed_text": False, "think_policy": None,
                  "theory_answers": True, "not_simulable_text": True, "language_note": True, "defining_values_text": True,
                  "request_limits": True, "auto_propose": True, "user_values": True, "theory_general_first": True,
                  "unused_values_end": True, "theory_retry": True, "not_simulable_theory": True, "theory_nodoc_retry": True,
                  "theory_classification_v7": True, "usage_cards": True, "internal_names": True, "field_names": True, "examples": True, "proposal_template": True, "results_in_chat": True, "natural_output": True,
                  "action_claims": True, "feature_match": True, "capability_answers": True, "acronym_expansions": True, "confirmation_text": True,
                  "direct_proposal": True, "basis_default": True}
GUARDS_OFF = {"reject_repeats": False, "per_turn_caps": {}, "final_answer": False, "objective_needs_plant": False, "nudge_draft": False, "nudge_docs": False,
              "cards": False, "verified_cite": False, "nodoc_rule": False, "glossary_trigger": False,
              "spade_answer_cards": False, "strip_draft_numbers": False, "update_draft_retries": None, "final_think": None, "harness_v2": False,
              "proposal_fixed_text": False, "empty_fixed_text": False, "think_policy": None,
              "theory_answers": False, "not_simulable_text": False, "language_note": False, "defining_values_text": False,
              "request_limits": False, "auto_propose": False, "user_values": False, "theory_general_first": False,
              "unused_values_end": False, "theory_retry": False, "not_simulable_theory": False, "theory_nodoc_retry": False,
              "theory_classification_v7": False, "usage_cards": False, "internal_names": False, "field_names": False, "examples": False, "proposal_template": False, "results_in_chat": False, "natural_output": False,
              "action_claims": False, "feature_match": False, "capability_answers": False, "acronym_expansions": False, "confirmation_text": False,
              "direct_proposal": False, "basis_default": False}
#: AI-N57 (corrected 2026-12-10, Luciano's D3): guardrails.NOT_DOCUMENTED_RE, the wider pattern shared with the scoring
#: (before: five Spanish / English phrases)
from driveflow.assistant.guardrails import NOT_DOCUMENTED_RE as _NODOC  # noqa: E402

log = logging.getLogger(__name__)
NOTE_PREFIX = "[SPADE runtime note, not from the user] "
#: not a request to simulate something unnamed: how/why questions, comparisons, sweeps, examples, objectives (round 2026-12-21)
_ASKS_TO_SIMULATE = re.compile(r"\b(simul(a|ar|e|ate|o|en)|sim[uú]la(me|lo|la)|corre|correr|run|lanza\w*|launch|ejecuta\w*|prueba|probar|try)\b", re.I)
_NOT_WHICH = re.compile(r"\b(d[oó]nde|where|guarda\w*|stored?|resultados?|results?|historial|history|c[oó]mo|how|por\s+qu[eé]|why|expl[ií]ca\w*|explain\w*|qu[eé]\s+es|what\s+is|compar\w*|vs|versus|barrido|sweep|"
                        r"ejemplo\w*|example\w*|objetivo|objective|tun\w*|sintoniza\w*|entrena\w*|train\w*|dato\w*|data)\b", re.I)
NOTES = {
    "final": "Stop calling tools. Answer the user now, in their language, with what you already have; say what is missing.",
    "empty": "Your last message to the user was empty. Answer the user now, in their language, in a few sentences.",
    "draft": "You answered without recording anything. If the user gave what you need, record it now with update_draft (configuration) or "
             "update_objective (objective); if something required is missing, ask the user for it.",
    # plan 2026-12-19 D3 (F7.3 finding, guard proposal_template): values the user did not give are completed by SPADE with
    # their default or nominal value, marked; the model records and proposes instead of asking for them
    "draft_d3": "You answered without recording anything. Record now with update_draft the plant, the controller and the values "
                "the user gave. Do not ask for values the user did not give: SPADE completes them with their default or nominal "
                "value, marks them and asks whether to keep them. Then call propose_experiments. Ask only if the plant is unclear "
                "or a value has no representative default (for example the user's own motor without its data).",
    "docs": "The user asked about SPADE. Look it up with search_docs or explain_spade before answering; answer only from what they return.",
    "cite": "Cite the source you used: a docs/ path or a finding ID that the tools returned. If the tools returned nothing relevant, say \"no lo tengo documentado\".",
    "verified": "Your citation is not a docs/ path or a finding ID that exists. Cite one that the tools returned (e.g. docs/VALIDATION_SUMMARY.md or AI-N12).",
    "nodoc": "You said it is not documented, but search_docs returned results (or you ran fewer than two different queries). Answer from those results and cite them, "
             "or run one more, different search_docs query first.",
    "language": "The user writes in {lang}. Write every message of this turn in {lang}.",
    "theory": "This is a general theory question. Answer it in {lang}: explain it in two or three short paragraphs from general engineering "
              "knowledge, saying that it is general background and not SPADE's documentation, with no numbers about SPADE; then, in one "
              "sentence, what SPADE offers on the topic if explain_spade finds it.",
    "theory_general": "The user asked a general theory question, and your answer starts with what SPADE offers. Answer the question "
                      "itself first, in {lang}: two or three short paragraphs of general engineering background; then at most one sentence "
                      "on SPADE.",
    "theory_retry": "The user asked a general theory question and your last message did not answer it. Answer the question now, in "
                    "{lang}: two or three short paragraphs of general engineering background, saying that it is general background and "
                    "not SPADE's documentation. Do not apologise and do not offer other help.",
    "theory_context": "SPADE's documentation has related entries: {ids}. Answer the general question first; you may then name them in one "
                      "sentence, citing the ID, if search_docs confirms they are related.",
    "usage": "The user asks how to do something in SPADE. SPADE shows them the usage card below, built from SPADE's own code; do not "
             "repeat its steps and do not call tools. Answer in {lang} with ONE sentence that names the page and what it does there.\n{card}",
    "usage_search": "The user asks how to do something in SPADE: this is not a general theory question. Look it up with search_docs; if "
                    "SPADE does not document it, say so in one sentence.",
    "feature": "The user means SPADE's {kind} \"{name}\" (their words had a typo). Answer about it, and only about it, from "
               "explain_spade or search_docs; do not describe another feature.",
    # plan 2026-12-19 (F6, guard natural_output, docs/assistant/STYLE.md): theory in 4 to 6 sentences of plain prose
    "theory_natural": "This is a general theory question. Answer it in {lang} in 4 to 6 plain sentences of general engineering knowledge, "
                      "as a colleague would explain it, without headings or bullet lists; say once that it is general background, not SPADE's "
                      "documentation, and give no numbers about SPADE. Then, in one sentence, what SPADE offers on the topic if explain_spade finds it.",
    "ask": "update_draft failed several times in this turn. Stop retrying: ask the user, in their language, for what is missing or unclear.",
}
#: plan 2026-12-19 (F3): "Change something and repeat"
REPEAT_TEXT = {"lead": {"es": "Volví a poner la última simulación como propuesta. Dime qué cambiar; no se lanza nada sin tu confirmación.",
                        "en": "I put the last simulation back as a proposal. Tell me what to change; nothing runs without your confirmation."},
               "unknown": {"es": "No encuentro esa simulación en esta conversación.", "en": "I cannot find that simulation in this conversation."}}
#: plan 2026-12-19 (F2): a context sentence that only announces the proposal repeats the template's lead
PROPOSAL_WORDS = re.compile(r"\b(propuesta|propongo|proponer|proposal|propose|proposed)\b", re.I)
#: speed guards (2026-12-06): fixed sentences without numbers; the cards and the draft panel carry the values
FIXED_TEXT = {
    "proposal": {"en": "Proposal ready: the card and the draft panel show every value and where it comes from. "
                       "To confirm it, press Run or answer yes; if something should change, tell me.",
                 "es": "Propuesta lista: la tarjeta y el panel del borrador muestran cada valor y su origen. "
                       "Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo."},
    "launch": {"en": "Confirmed. The progress and the results will appear in the card for this request.",
               "es": "Confirmado. El avance y los resultados aparecerán en la tarjeta de este pedido."},
    "empty": {"en": "I updated what you see in the cards and the draft panel. Tell me what to change, or ask me to propose it.",
              "es": "Actualicé lo que ves en las tarjetas y en el panel del borrador. Dime qué cambiar, o pídeme que lo proponga."},
}
EMPTY_FALLBACK = "The assistant could not produce an answer; please rephrase. / El asistente no pudo generar una respuesta; reformula el pedido."
#: fixed assistant messages of Agent.job_updates (no numbers: the results are in the card)
JOB_DONE = {
    "es": {"completed": "El job {job} terminó. Los resultados (simulados) están en la tarjeta.",
           "partially_completed": "El job {job} terminó con algunas condiciones fallidas. Los resultados (simulados) están en la tarjeta.",
           "failed": "El job {job} falló; no hay resultados.", "cancelled": "El job {job} se canceló; no hay resultados."},
    "en": {"completed": "Job {job} finished. The (simulated) results are in the card.",
           "partially_completed": "Job {job} finished with some failed conditions. The (simulated) results are in the card.",
           "failed": "Job {job} failed; there are no results.", "cancelled": "Job {job} was cancelled; there are no results."},
}
_SPADE_REF = re.compile(r"\b(S-\d+|AI-N\d+|AI-\d+|F\d\.\d+|FE-\d+|SPADE)\b", re.I)
#: AI-N55: the model's own label for an answer from general engineering knowledge (system prompt, "General theory")
_GENERAL = re.compile(r"(general background|general engineering knowledge|not (from )?SPADE.s documentation|conocimiento general|contexto general|"
                      r"informaci[oó]n general|explicaci[oó]n general|no (es |proviene de |viene de |sale de )?(de )?(la )?documentaci[oó]n (oficial )?de SPADE)", re.I)

#: AI-N55 v2: an answer that cites SPADE's own files is not general background
_SPADE_SOURCE = re.compile(r"(configs/|docs/|README|\.ya?ml\b|\.md\b|\b(Fuente|Source)\s*:)", re.I)
#: AI-N55: shown before a general-theory answer when the model's own label did not survive the guardrails
THEORY_LABEL = {"es": "Contexto general (no es documentación de SPADE):", "en": "General background (not SPADE's documentation):"}

#: AI-N55: a question about general theory (how / why / what is …) that does not name SPADE or one of its findings
#: AI-N55 v7 (Luciano 2026-12-09, F1.14 v6 t32 "What causes torque ripple…", approved as a general rule): causal openers
_THEORY_CAUSAL = re.compile(r"^\W*(what\s+causes|what\s+makes|what\s+happens\s+(when|if)|what\s+is\s+the\s+cause|what\s+are\s+the\s+causes|"
                            r"why\s+does|why\s+do|why\s+is|why\s+are|how\s+does|how\s+do|"
                            r"qu[eé]\s+causa|qu[eé]\s+provoca|qu[eé]\s+origina|qu[eé]\s+pasa\s+(cuando|si)|a\s+qu[eé]\s+se\s+debe|"
                            r"cu[aá]l(es)?\s+(es|son)\s+las?\s+causas?|por\s+qu[eé]|c[oó]mo\s+funciona|c[oó]mo\s+afecta)\b", re.I)
_THEORY_Q = re.compile(r"^\W*(what\s+is|what\s+are|what'?s|how\s+does|how\s+do|how\s+is|why|explain|describe|difference|what\s+is\s+the\s+difference|"
                       r"qu[eé]\s+es|qu[eé]\s+son|c[oó]mo\s+funciona|c[oó]mo\s+se|por\s+qu[eé]|expl[ií]ca|expl[ií]came|describe|cu[aá]l\s+es\s+la\s+diferencia|diferencia|"
                       # AI-N55 v2 (post-hoc, from t04 of the first check): more ways to ask the same
                       r"qu[eé]\s+diferencia|en\s+qu[eé]\s+se\s+diferencia|para\s+qu[eé]\s+sirve|cu[aá]ndo\s+conviene|when\s+should)\b", re.I)


_GENERIC_TITLE_WORDS = {"dc", "ac", "motor", "motors", "pmsm", "foc", "vsc", "dpc", "dc-dc", "converter", "converters", "overview", "transfer",
                        "learning", "monitoring", "documentation", "assistant", "/", "-"}
_PAGE_WORD = re.compile(r"\b(page|pages|tab|view|screen|sidebar|p[aá]gina|p[aá]ginas|pesta[nñ]a|vista|pantalla|men[uú])\b", re.I)


def _names_spade_concept(text: str) -> bool:
    """The question names a page or a job of SPADE by its title (e.g. "Tuning Studio", "Experiment Runs"): then it is a
    question about SPADE, not general theory."""
    from driveflow.assistant import catalog

    low = catalog._norm(text or "")
    titles = [catalog._norm(e.get("title", "")) for e in catalog.load_catalog()["entries"].values() if e.get("kind") in ("page", "job")]
    hits = [t for t in titles if t and f" {t} " in f" {low} "]
    # AI-N55 v4 (F1.14 t13): a title made only of general engineering words ("DC Motor", "VSC / DPC") names the page only
    # when the question also speaks of a page, a tab or a view; "why does a DC motor slow down" is theory
    return any(not set(t.split()) <= _GENERIC_TITLE_WORDS or _PAGE_WORD.search(text or "") for t in hits)


def _label_theory(text: str, lang: str) -> str:
    """The general-background label goes before the general part only. A mixed answer (AI-N55 v4, F1.14 t04/t18: general
    explanation, then what SPADE offers citing its files) keeps the SPADE part after the label's paragraph, in its own
    paragraph; an answer that starts with SPADE's files gets no label (it would be false there)."""
    from driveflow.assistant import answer

    units = list(answer.units(text))
    first = next((i for i, (u, _sep) in enumerate(units) if _SPADE_SOURCE.search(u) or _SPADE_REF.search(u)), None)
    if first is None:
        return THEORY_LABEL[lang] + "\n\n" + text
    if first == 0:
        return text
    general = "".join(u + sep for u, sep in units[:first]).strip()
    rest = "".join(u + sep for u, sep in units[first:]).strip()
    return THEORY_LABEL[lang] + "\n\n" + general + "\n\n" + rest


#: AI-N55 v5 (Luciano's OK of 2026-12-08): a question is theory by exclusion too, not only by a list of phrasings (F1.14 v4: "¿Qué
#: ventajas tiene…?", "¿Cómo afecta…?" were missed). Excluded: asking SPADE to do something, using the application, the user's
#: own setup (first person), and any quantity with a unit (a configuration request).
_ACTION_WORDS = re.compile(r"\b(simul\w*|run|runs|ejecut\w*|corr[eao]\w*|lanz\w*|launch\w*|propon\w*|propos\w*|configur\w*|set\s+up|tun\w*|"
                           r"sintoniz\w*|ajust\w*|export\w*|descarg\w*|download\w*|guard\w*|save\w*|upload\w*|sub[eio]\w*|carg\w*|load\s+the|"
                           r"bot[oó]n|button|click|clic|página|pagina|page|pestaña|tab|sidebar|archivo|file|instal\w*|resultados?|results?|job|jobs|"
                           r"trabajos?|draft|borrador|tarjeta|card|spade)\b", re.I)
_FIRST_PERSON = re.compile(r"\b(i|i'm|my|me|mine|yo|mi|mis|me|puedo|hago|tengo|quiero|necesito|can\s+you|puedes)\b", re.I)


def _gr_only_not_documented(text: str) -> bool:
    from driveflow.assistant import guardrails

    return guardrails.only_not_documented(text)


def _gr_explains(text: str) -> bool:
    from driveflow.assistant import guardrails

    return guardrails.explains(text)


def _names_finding(text: str) -> bool:
    from driveflow.assistant import glossary

    return any(str(h.get("file", "")).startswith("docs/") for h in (glossary.lookup(text or "") or []))


def _starts_with_spade(text: str) -> bool:
    """The first sentence of the answer is about SPADE's files or offer (AI-N55 v5)."""
    from driveflow.assistant import answer

    first = next((u for u, _sep in answer.units(text or "") if u.strip()), "")
    if _GENERAL.search(first):  # "Esto es contexto general, no documentación de SPADE": the label, not SPADE
        return False
    return bool(first and (_SPADE_SOURCE.search(first) or _SPADE_REF.search(first) or re.search(r"\bSPADE\b|tool result", first)))


def is_theory_question(text: str, v7: bool = False) -> bool:
    """Deterministic, from the user's text alone. A SPADE identifier or a finding ID (S-19, AI-N12) makes it a question about
    SPADE. With ``v7`` (guard theory_classification_v7, Luciano 2026-12-09): causal openers in English and Spanish count
    as theory, and a glossary match with a finding no longer reclassifies the question (it adds context instead,
    Agent.user_turn); only naming the finding's ID does."""
    t = text or ""  # a SPADE identifier (dc_pmg132_v2, FOC_MTPA, run_experiments) makes it a question about SPADE
    if _SPADE_REF.search(t) or re.search(r"\b[A-Za-z]+_[A-Za-z0-9_]+\b", t):
        return False
    if _THEORY_Q.search(t):
        return True
    if v7 and _THEORY_CAUSAL.search(t):  # a causal opener about the user's own run ("the overshoot I get at 100 rad/s") is not theory
        from driveflow.assistant import guardrails as _g

        return not (_FIRST_PERSON.search(t) or _g.user_quantities(t) or _ACTION_WORDS.search(t))
    from driveflow.assistant import guardrails as _gr

    asks = "?" in t or t.lstrip().startswith("¿")
    # nor a question that names one of SPADE's findings through the glossary (the abstention threshold: AI-N12)
    return bool(asks and not _ACTION_WORDS.search(t) and not _FIRST_PERSON.search(t) and not _gr.user_quantities(t)
                and (v7 or not _names_finding(t)))


def finding_context(text: str) -> list:
    """AI-N55 v7: the findings (docs/) the glossary links to a theory question, as context for the answer."""
    from driveflow.assistant import glossary

    return [h["id"] for h in (glossary.lookup(text or "") or []) if str(h.get("file", "")).startswith("docs/")]


def _says_nodoc(text: str | None, guards: dict) -> bool:
    """"Not documented", ignoring the general-background label of AI-N55 ("no es documentación de SPADE")."""
    t = text or ""
    if guards.get("theory_answers"):
        t = _GENERAL.sub("", t)
    return bool(_NODOC.search(t))


_CITED = re.compile(r"(docs/|\.md\b|\.ya?ml\b|no lo tengo documentado|not documented|fuente|source|según|according to|p[aá]gina|page)", re.I)
STOP_MESSAGES = {
    "errors": "The assistant stopped after 3 failed tool calls in a row; please rephrase. / El asistente se detuvo tras 3 llamadas fallidas seguidas; reformula el pedido.",
    "max_tool_calls_per_turn": "The assistant reached its limit of tool calls for one turn. / El asistente llegó al límite de llamadas a herramientas en un turno.",
    "max_model_calls_per_turn": "The assistant reached its limit of steps for one turn. / El asistente llegó al límite de pasos en un turno.",
    "max_tokens_per_turn": "The assistant reached its token limit for one turn. / El asistente llegó al límite de tokens en un turno.",
    "update_draft_retries": "The draft could not be updated; please give the missing value. / No pude actualizar el borrador; indica el valor que falta.",
}


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON schema of the arguments (an object)
    fn: Callable[..., dict]  # fn(state, **arguments) -> JSON-serialisable dict

    def schema(self) -> dict:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


class ToolFailure(Exception):
    """Raised by a tool for an expected refusal; its message goes back to the model."""


def _set_mode(state: SessionState, mode: str) -> dict:
    if mode not in MODES[1:]:
        raise ToolFailure(f"mode must be one of {list(MODES[1:])}")
    state.mode = mode
    return {"mode": mode, "tools_now": visible_tools(state)}


SET_MODE = Tool("set_mode", "Set what the user wants: 'configuration' (simulate something concrete), 'objective' (find controller settings that meet "
                "requirements) or 'question' (a question about SPADE). Call it as soon as it is clear; ask the user if it is not.",
                {"type": "object", "properties": {"mode": {"type": "string", "enum": list(MODES[1:])}}, "required": ["mode"], "additionalProperties": False}, _set_mode)


@dataclass
class TurnResult:
    text: str
    stopped: str | None = None  # None, "errors", or the name of the limit that stopped the turn
    cards: list = field(default_factory=list)  # verbatim SPADE data shown by the interface (round 3, cards.py)
    model_calls: int = 0
    tool_calls: int = 0
    tokens: int = 0


@dataclass
class AgentTrace:
    events: list = field(default_factory=list)
    draft_events: list = field(default_factory=list)
    agent_events: list = field(default_factory=list)  # FE-1: the AgentEvents of the session, as dicts

    def add(self, kind: str, **data) -> None:
        self.events.append({"kind": kind, **data})


class Agent:
    def __init__(self, client: LLMClient, tools: list, *, system_prompt: str = "", state: SessionState | None = None, limits: dict | None = None, seed: int = 0,
                 on_event: Callable[[ev.AgentEvent], None] | None = None, guards: dict | None = None):
        self.client = client
        self.tools = {t.name: t for t in [SET_MODE, *tools]}
        self.state = state or SessionState()
        self.limits = {**DEFAULT_TURN_LIMITS, **{k: v for k, v in (limits or {}).items() if k in DEFAULT_TURN_LIMITS}}
        self.seed = seed
        self.messages: list[dict] = [{"role": "system", "content": system_prompt}] if system_prompt else []
        self.trace = AgentTrace()
        self.on_event = on_event
        # Library default: guards off (the recorded cassettes of the tests predate them); the CLI and the
        # Assistant page pass configs/assistant.yaml ``guards`` (= DEFAULT_GUARDS).
        self.guards = {**GUARDS_OFF, **(guards or {})}
        self.state.objective_needs_plant = bool(self.guards["objective_needs_plant"])
        #: reads the session's jobs from the job service; returns their transitions (tools.refresh_jobs)
        self.job_refresher: Callable[[SessionState], list] | None = None

    def _emit(self, event: ev.AgentEvent) -> None:
        self.trace.agent_events.append(event.to_dict())
        if self.on_event is not None:
            self.on_event(event)

    # --- interface layer ---------------------------------------------------------------------
    def user_turn(self, text: str, *, confirmed_how: str | None = None) -> TurnResult:
        """One user message. ``confirmed_how`` is set ONLY by the interface (Run button, or a yes
        typed right after a proposal); the model has no way to set it."""
        seq = self.state.next_seq()
        self.state.last_user_seq = seq
        self._emit(ev.TurnStarted(message_seq=seq))
        self.state.ledger.add_user_message(seq, text)
        self.messages.append({"role": "user", "content": text})
        self.trace.add("user", seq=seq, text=text)
        from driveflow.assistant import answer

        # AI-N56: one language per conversation; a message without a clear signal (a button, "RUN", an identifier) keeps it
        self.lang = getattr(self, "lang", None) if confirmed_how is not None and getattr(self, "lang", None) else answer.turn_language(text, getattr(self, "lang", None))
        role = "system" if self.guards.get("harness_v2") else "user"
        lang_name = {"es": "Spanish", "en": "English"}[self.lang]
        if self.guards.get("language_note"):
            self.messages.append({"role": role, "content": NOTE_PREFIX + NOTES["language"].format(lang=lang_name)})
            self.trace.add("note", key="language", lang=self.lang)
        self._turn_block = None  # AI-N55 v3: what the user's own words make impossible or ambiguous in this turn
        from driveflow.assistant import guardrails as _gr0

        if _gr0._BASIS.search(text or ""):  # the user gave the basis: nothing is assumed any more
            self._basis_assumed = None
        #: AI-N55 v5: the user's quantities of this turn, checked against the draft before any proposal
        self._turn_user_text = text if confirmed_how is None else ""
        self._unaccounted: list = []
        # AI-N71 (hotfix v0.4.1, H2): a question about what SPADE has (faults it diagnoses, controllers, plants, what it does)
        # is answered from the catalog and the code (capability.py), not by the not-simulable guard
        self._capability = None
        is_cmd = text.strip().startswith(("/example ", "/repeat "))  # F2 / F3: buttons of the cards, handled below
        if is_cmd:  # a button's message carries an identifier, not values the user wrote
            self._turn_user_text = ""
        if self.guards.get("capability_answers") and confirmed_how is None and not is_cmd:
            from driveflow.assistant import capability

            self._capability = capability.kind(text)
            if self._capability:
                self.trace.add("note", key="capability", asks=self._capability)
        if self.guards.get("request_limits") and confirmed_how is None and not self._capability and not is_cmd:
            from driveflow.assistant import guardrails as _gr, tools as _tools

            ns = _tools.not_simulable_in(text)
            amb = _gr.ambiguous_basis(text)
            if ns:
                self._turn_block = {"kind": "not_simulable", **ns}
            elif amb and self.guards.get("basis_default"):
                # Luciano 2026-12-21 (D3 over AI-N55 v3): the voltage is read on SPADE's own basis (the magnitude of the
                # rotating reference vector |v_ref|), marked in the proposal, and the user is asked whether to keep it
                self._basis_assumed = amb
                self.trace.add("note", key="basis_default", quantity=amb)
            elif amb:
                self._turn_block = {"kind": "ambiguous", "quantity": amb}
            elif _gr.own_plant(text):  # AI-N55 v5
                self._turn_block = {"kind": "own_plant", "plant_word": _gr.own_plant(text)}
            elif self.guards.get("direct_proposal") and self._plant_unnamed(text):
                # round 2026-12-21 (bank B b10): "me gustaría simular un convertidor" names no plant and none is set: there is
                # no representative plant (D3), so no proposal until the user says which one
                self._turn_block = {"kind": "plant_unnamed"}
            if self._turn_block:
                self.trace.add("note", key="request_limits", block=self._turn_block)
        v7 = bool(self.guards.get("theory_classification_v7"))
        # AI-N55 v8 (Luciano's D4 of 2026-12-14), change 1: "how do I …?" / "¿cómo hago …?" is about using SPADE, never theory.
        # A page that does it gets a usage card built from the code (usage.py); the model adds one sentence.
        self._usage_q, self._usage_cards = False, []
        if self.guards.get("usage_cards") and confirmed_how is None and not is_cmd:
            from driveflow.assistant import usage

            if usage.is_usage_question(text):
                self._usage_q = True
                pids = usage.match_pages(text)
                if not pids and self.guards.get("direct_proposal"):
                    # round 2026-12-20: no page passes the usage threshold ("dónde veo las corridas"), but the tolerant
                    # feature match names one page clearly: that page's usage card
                    from driveflow.assistant import feature_match as _fm

                    m0 = _fm.resolve(text)
                    if (m0.verdict == "clear" and not m0.typo and m0.best and _fm.features().get(m0.best, {}).get("kind") == "page"
                            and m0.best in usage.pages()):  # a typo keeps the AI-N72 path (feature guards)
                        pids = [m0.best]
                self._usage_cards = [usage.card(pid, text, self.lang) for pid in pids]
                if self._usage_cards:
                    shown = "\n".join(f"[{c['title']}] " + " ".join(c["lines"]) for c in self._usage_cards)
                    self.messages.append({"role": role, "content": NOTE_PREFIX + NOTES["usage"].format(lang=lang_name, card=shown)})
                else:
                    self.messages.append({"role": role, "content": NOTE_PREFIX + NOTES["usage_search"]})
                self.trace.add("note", key="usage", pages=[c["page"] for c in self._usage_cards])
        # AI-N72 (hotfix v0.4.1, H1): a feature named with a typo ("PLCS plan estudio") is matched tolerantly against SPADE's
        # map (feature_match.py, deterministic). Doubtful (with a typo, or vague) and no usage card: SPADE asks with the options,
        # without a model call. Clear with a typo: the answer is about that feature (its usage card for a page), replacing a
        # card the usual path took from the misspelled words. Names written correctly keep the usual path.
        self._feature, self._clarify = None, None
        if self.guards.get("feature_match") and confirmed_how is None and not is_cmd:
            from driveflow.assistant import feature_match as fm

            had = [c["page"] for c in self._usage_cards]
            if fm.is_feature_question(text):
                m = fm.resolve(text)
                kinds = {fm.features()[f]["kind"] for f, _s in m.options} or ({fm.features()[m.best]["kind"]} if m.best else set())
                concept = is_theory_question(text, v7) and kinds <= {"plant", "controller"}  # a theory question about a concept
                if m.verdict == "doubtful" and (m.typo or m.vague) and not concept and not had:
                    self._clarify = fm.clarify_text(m, self.lang)
                    self.trace.add("note", key="feature_clarify", options=[f for f, _s in m.options])
                elif m.verdict == "clear" and m.typo and not concept and had != [m.best]:
                    f, self._feature = fm.features()[m.best], m.best
                    self.trace.add("note", key="feature_match", feature=m.best, score=round(m.score, 3), words=m.words)
                    if had:  # the usual path picked another page from the misspelled words: its note is withdrawn
                        self.messages.pop()
                        self._usage_cards = []
                        self.trace.add("note", key="feature_match_replaces_usage", pages=had)
                    if f["kind"] == "page" and self.guards.get("usage_cards"):
                        from driveflow.assistant import usage

                        self._usage_q, self._usage_cards = True, [usage.card(m.best, text, self.lang)]
                        shown = "\n".join(f"[{c['title']}] " + " ".join(c["lines"]) for c in self._usage_cards)
                        self.messages.append({"role": role, "content": NOTE_PREFIX + NOTES["usage"].format(lang=lang_name, card=shown)})
                    else:
                        self.messages.append({"role": role, "content": NOTE_PREFIX + NOTES["feature"].format(name=f["name"], kind=f["kind"])})
        # plan 2026-12-19 (F2): "/example <id>" is the "Prepare in the draft" button of an examples card; a request for ready
        # examples or for steps gets the examples (or the guide) card and a fixed sentence, without a model call
        self._example_cmd, self._example_answer, self._repeat_job = None, None, None
        if self.guards.get("examples") and confirmed_how is None and not self._clarify and not self._capability:
            from driveflow.assistant import examples as X

            m = X.PREPARE_CMD.match(text.strip())
            rep = re.match(r"^/repeat\s+(\S+)\s*$", text.strip())
            if rep:  # F3: "Change something and repeat": the launched draft back as a proposal, nothing launched
                self._example_cmd = None
                self._repeat_job = rep.group(1)
            elif m:
                ex = X.get(m.group(1))
                self._example_cmd = m.group(1) if ex and X.preparable(ex) else None
                if ex and not self._example_cmd:  # a comparison or a fault: opened in its page, never guessed by the model
                    self._example_answer = (X.NOT_PREPARABLE[self.lang], [X.card(ex["page"], self.lang)])
                elif not ex:
                    self._example_answer = (X.UNKNOWN_EXAMPLE[self.lang], [X.overview_card(self.lang)])
                self.trace.add("note", key="example_prepare", example=m.group(1), preparable=bool(self._example_cmd))
            else:
                self._example_answer = X.answer_for(text, self.lang)
                if self._example_answer:
                    self.trace.add("note", key="examples", cards=[c.get("page") or c.get("feature") for c in self._example_answer[1]])
        self._acronym_q = None
        if (self.guards.get("acronym_expansions") and self.guards.get("direct_proposal") and confirmed_how is None and not is_cmd
                and not self._clarify and not self._capability):
            from driveflow.assistant import acronyms as _acr

            self._acronym_q = _acr.meaning_question(text)
        self._nodoc_q = None
        if (self.guards.get("direct_proposal") and self.guards.get("feature_match") and confirmed_how is None and not is_cmd
                and not self._clarify and not self._capability and not self._acronym_q and not self._usage_q):
            from driveflow.assistant import feature_match as _fm

            self._nodoc_q = _fm.undocumented_capability(text)
        self._direct_ops = None
        if (self.guards.get("direct_proposal") and self.guards.get("proposal_template") and confirmed_how is None and not is_cmd
                and not self._clarify and not self._capability and not self._example_answer and not self._example_cmd
                and not self._repeat_job and not self._usage_q and not getattr(self, "_turn_block", None)):
            from driveflow.assistant import direct

            self._direct_ops = direct.plan(text, self.state)
            if self._direct_ops:
                self.trace.add("note", key="direct_request", ops=self._direct_ops)
        self._theory_q = bool(self.guards.get("theory_answers") and confirmed_how is None and not self._usage_q and not is_cmd
                              and is_theory_question(text, v7) and not _names_spade_concept(text))
        if self._theory_q:  # AI-N55: a general theory question is answered, labelled, in the user's language
            self.messages.append({"role": role, "content": NOTE_PREFIX + NOTES["theory_natural" if self.guards.get("natural_output") else "theory"].format(lang=lang_name)})
            self.trace.add("note", key="theory")
            ctx = finding_context(text) if v7 else []
            if ctx:  # AI-N55 v7: a glossary match adds context, it does not reclassify the question
                self.messages.append({"role": role, "content": NOTE_PREFIX + NOTES["theory_context"].format(ids=", ".join(ctx))})
                self.trace.add("note", key="theory_context", findings=ctx)
        self.trace.draft_events.append({"role": "user", "seq": seq, "text": text})
        self._confirm_turn = None
        if confirmed_how is not None:
            ok = self.state.confirm(seq, confirmed_how)
            self.trace.add("confirmation", seq=seq, how=confirmed_how, recorded=ok)
            if ok:
                self._emit(ev.UserConfirmed(draft_hash=self.state.confirmation.draft_hash, message_seq=seq))
                from driveflow.assistant import confirmation_text as ct

                if self.guards.get("confirmation_text") and ct.reply_kind(text) == "yes":
                    # a bare yes or the Run button ("/run"); "sí, y que dure 2 s" keeps the model's path (the draft may change)
                    self._confirm_turn = "launch"
            elif self.guards.get("confirmation_text"):
                from driveflow.assistant import confirmation_text as ct

                self._confirm_turn = ct.state_kind(self.state, "yes")
        elif self.guards.get("confirmation_text"):
            from driveflow.assistant import confirmation_text as ct

            reply_kind = ct.reply_kind(text)
            proposed_before = self.state.proposal is not None or bool(self.state.jobs) or any(
                e["kind"] == "tool_result" and e.get("name") in ev.PROPOSAL_TOOLS for e in self.trace.events)
            if reply_kind and proposed_before:  # AI-N70: a bare yes / go ahead / no is answered from the state, never by the model
                self._confirm_turn = ct.state_kind(self.state, reply_kind)
            elif reply_kind == "no" and self.guards.get("direct_proposal"):
                self._turn_block = {"kind": "declined_nothing"}
            # before any proposal, "sí" / "ok" answers the assistant's question ("¿lo propongo?"): the usual path
        try:
            res = self._run()
        except (RuntimeUnavailable, ModelNotAvailable) as exc:
            self._emit(ev.RuntimeUnavailableEvent(reason=str(exc)))
            self._emit(ev.TurnEnded(stopped="runtime_unavailable"))
            raise
        self._user_view(res)
        self._emit(ev.TurnEnded(stopped=res.stopped))
        return res

    def _user_view(self, res: TurnResult) -> None:
        """Plan 2026-12-19 (F0.3): what the user reads names fields by their human name and unit, never by the
        identifier (field_names.py, a fixed table)."""
        if not self.guards.get("field_names"):
            return
        from driveflow.assistant import answer, field_names as fn

        before = res.text
        res.text = answer.renumber(fn.humanize(res.text, self.lang))
        for c in res.cards:
            c["title"] = fn.humanize(str(c.get("title", "")), self.lang)
            c["lines"] = [fn.humanize(str(x), self.lang) for x in c.get("lines", [])]
            for sec in c.get("sections", []):
                sec["lines"] = [fn.humanize(str(x), self.lang) for x in sec.get("lines", [])]
        if res.text != before:
            self.trace.add("postprocess", what="field_names", raw=before, shown=res.text)

    # --- the loop ------------------------------------------------------------------------------
    def _spade_reference(self, text: str) -> bool:
        if _SPADE_REF.search(text or ""):
            return True
        if self.guards.get("glossary_trigger"):
            from driveflow.assistant import glossary

            if glossary.lookup(text):
                return True
        low = (text or "").lower()
        return any(name in low for name in self.tools if "_" in name)

    def _note(self, key: str, res: TurnResult) -> None:
        role = "system" if self.guards.get("harness_v2") else "user"
        note = NOTES[key]
        if "{lang}" in note:
            note = note.format(lang={"es": "Spanish", "en": "English"}[getattr(self, "lang", None) or "en"])
        self.messages.append({"role": role, "content": NOTE_PREFIX + note})
        self.trace.add("note", key=key)

    def _run(self) -> TurnResult:
        res = TurnResult(text="")
        self._turn_event_start = len(self.trace.events)
        errors_in_row = 0
        self._turn_calls: dict = {}
        self._turn_counts: dict = {}
        self._turn_searches: list = []  # (normalised query, number of hits) of search_docs in this turn
        self._draft_failures = 0
        self._res = res
        start_hash, start_obj = self.state.draft.hash(), json.dumps(self.state.draft.objective, sort_keys=True, default=str)
        user_text = next((m["content"] for m in reversed(self.messages) if m["role"] == "user"), "")
        asks_spade = self.guards["nudge_docs"] and self._spade_reference(user_text)
        nudged: set = set()
        if getattr(self, "_usage_cards", None):  # v8: the usage card is the source; no look-up or citation nudge
            res.cards.extend(self._usage_cards)
            asks_spade = False
        if getattr(self, "_confirm_turn", None):  # AI-N70: the text after a confirmation word comes from the real state
            return self._confirmation_turn(res)
        if getattr(self, "_clarify", None):  # AI-N72: a doubtful feature name is asked about, with options; no model call
            res.text = self._clarify
            self.messages.append({"role": "assistant", "content": res.text})
            self.trace.add("fixed_answer", what="feature_clarify", text=res.text)
            return res
        if getattr(self, "_capability", None):  # AI-N71: answered from the catalog and the code, no model call
            return self._capability_answer(res, user_text)
        if getattr(self, "_repeat_job", None):  # F3: the user's click on "Change something and repeat"
            return self._repeat(res, self._repeat_job)
        if getattr(self, "_example_cmd", None):  # F2: the user's click on "Prepare in the draft"
            return self._prepare_example(res, self._example_cmd)
        if getattr(self, "_example_answer", None):  # F2: ready examples or a guide, no model call
            return self._examples_turn(res, user_text)
        block = getattr(self, "_turn_block", None)
        if block and block["kind"] == "declined_nothing":  # round 2026-12-21: a bare "no" with nothing proposed, no model call
            from driveflow.assistant import answer as _answer, confirmation_text as _ct

            res.text = _ct.TEXT["declined_nothing"][getattr(self, "lang", None) or _answer.language(user_text)]
            self.messages.append({"role": "assistant", "content": res.text})
            self.trace.add("fixed_answer", what="declined_nothing", text=res.text)
            return res
        if block and block["kind"] == "plant_unnamed":  # round 2026-12-21: SPADE asks which plant, with its options, no model call
            from driveflow.assistant import defining

            from driveflow.assistant import answer as _answer

            res.text = defining.which_plant_text(user_text, getattr(self, "lang", None) or _answer.language(user_text))
            if self.guards.get("cards"):  # the options' source: one line per plant from the catalog (F1.13 m05 of bank D)
                from driveflow.assistant import cards as _cards
                from driveflow.datagen.plant_catalog import describe_plant

                res.cards.append({"tool": "catalog", "title": "SPADE's plants", "source": _cards.PLANT_SOURCE,
                                  "lines": [f"{p}: {describe_plant(p)['title']}" for p in defining.which_plant_ids(user_text)]})
            self.messages.append({"role": "assistant", "content": res.text})
            self.trace.add("fixed_answer", what="which_plant", text=res.text)
            return res
        if getattr(self, "_acronym_q", None):  # round 2026-12-20: the meaning of SPADE's DPC / MPC, no model call
            from driveflow.assistant import acronyms

            res.text = acronyms.meaning_answer(self._acronym_q, self.lang)
            self.messages.append({"role": "assistant", "content": res.text})
            self.trace.add("fixed_answer", what="acronym_meaning", acronym=self._acronym_q, text=res.text)
            return res
        if getattr(self, "_nodoc_q", None):  # round 2026-12-21: "can SPADE …?" that nothing in SPADE documents, no model call
            from driveflow.assistant import feature_match as _fm

            if self.guards.get("cards"):
                res.cards.append({"tool": "search_docs", "title": f"No documentation found for: {self._nodoc_q}", "source": "docs/, README.md", "lines": []})
            res.text = _fm.NODOC[self.lang if self.lang in _fm.NODOC else "en"]
            self.messages.append({"role": "assistant", "content": res.text})
            self.trace.add("fixed_answer", what="undocumented_capability", query=self._nodoc_q, text=res.text)
            return res
        if getattr(self, "_direct_ops", None):  # round 2026-12-20: a direct request SPADE can propose by itself, no model call
            done = self._direct_turn(res, user_text)
            if done is not None:
                return done
        while True:
            if res.model_calls >= self.limits["max_model_calls_per_turn"]:
                return self._stop(res, "max_model_calls_per_turn")
            if res.tokens >= self.limits["max_tokens_per_turn"]:
                return self._stop(res, "max_tokens_per_turn")
            self._refresh_jobs()
            names = visible_tools(self.state)
            schemas = [self.tools[n].schema() for n in names if n in self.tools]
            self._emit(ev.LlmCall(phase="start"))
            if self.guards.get("think_policy") == "selective" and self.state.mode in ("undetermined", "question"):
                reply = self.client.chat(self.messages, schemas, seed=self.seed, think=False)
            else:
                reply = self.client.chat(self.messages, schemas, seed=self.seed)
            res.model_calls += 1
            res.tokens += (reply.prompt_tokens or 0) + (reply.completion_tokens or 0)
            self._emit(ev.LlmCall(phase="end", tokens=(reply.prompt_tokens or 0) + (reply.completion_tokens or 0)))
            self.messages.append(reply.to_message())
            self.trace.add("model", visible_tools=names, text=reply.text, tool_calls=[{"name": c.name, "arguments": c.arguments, "error": c.error} for c in reply.tool_calls],
                           prompt_tokens=reply.prompt_tokens, completion_tokens=reply.completion_tokens, latency_s=reply.latency_s)
            if not reply.tool_calls:
                looked_up = any(self._turn_counts.get(t) for t in ("search_docs", "explain_spade"))
                changed = self.state.draft.hash() != start_hash or json.dumps(self.state.draft.objective, sort_keys=True, default=str) != start_obj
                worked = any(n not in ("set_mode", "explain_spade", "search_docs", "recommend_plant", "describe_plant", "describe_tunable", "suggest_value")
                             for n in self._turn_counts)
                if (self.guards["nudge_draft"] and "draft" not in nudged and self.state.mode in ("configuration", "objective") and not changed
                        and not worked and self.state.proposal is None and not self.state.jobs):
                    nudged.add("draft")
                    d3 = self.guards.get("proposal_template") and self.state.mode == "configuration"
                    self._note("draft_d3" if d3 else "draft", res)
                    continue
                if (self.guards.get("theory_retry") and getattr(self, "_theory_q", False) and "theory_retry" not in nudged
                        and (not _gr_explains(reply.text)
                             or (self.guards.get("theory_nodoc_retry") and _gr_only_not_documented(reply.text)))):
                    # AI-N55 v6 (Luciano 2026-12-08): ONE retry when a theory answer is empty or explains nothing (apologies, offers
                    # of help); never because of its length. v7 (Luciano 2026-12-09, F1.14 v6 t32): also when it only says that
                    # SPADE's documentation does not cover the topic. The same single retry and note; a question that names SPADE
                    # or one of its identifiers is not a theory question (is_theory_question), so its "not documented" stays.
                    nudged.add("theory_retry")
                    self._note("theory_retry", res)
                    continue
                if asks_spade and not looked_up and "docs" not in nudged:
                    nudged.add("docs")
                    self._note("docs", res)
                    continue
                if (self.guards.get("theory_general_first") and getattr(self, "_theory_q", False) and "theory_general" not in nudged
                        and _starts_with_spade(reply.text) and (self.guards.get("theory_classification_v7") or not _names_finding(user_text))):
                    # AI-N55 v5 (F1.14 v4 t01): the general explanation comes first; not when the question names one of SPADE's
                    # findings (a glossary hit in docs/, e.g. the abstention threshold: AI-N12)
                    nudged.add("theory_general")
                    self._note("theory_general", res)
                    continue
                if (self.guards.get("nodoc_rule") and "nodoc" not in nudged and _says_nodoc(reply.text, self.guards) and not self._nodoc_allowed()
                        and not getattr(self, "_theory_q", False)):  # AI-N55: a theory answer may say SPADE does not document it
                    nudged.add("nodoc")
                    self._note("nodoc", res)
                    continue
                if asks_spade and looked_up and reply.text.strip() and not _NODOC.search(reply.text) and not self.guards.get("spade_answer_cards"):
                    if self.guards.get("verified_cite"):
                        from driveflow.assistant import glossary

                        if "verified" not in nudged and not glossary.verified_citation(reply.text):
                            nudged.add("verified")
                            self._note("verified", res)
                            continue
                    elif "cite" not in nudged and not _CITED.search(reply.text):
                        nudged.add("cite")
                        self._note("cite", res)
                        continue
                if not reply.text.strip() and self.guards["final_answer"]:
                    if self.guards.get("empty_fixed_text") and (changed or res.cards):
                        return self._fixed_answer(res, "empty", asks_spade, user_text)
                    return self._final_answer(res, "empty", stopped=None)
                res.text = reply.text if reply.text.strip() or not self.guards["final_answer"] else EMPTY_FALLBACK
                self._postprocess(res, asks_spade, user_text)
                return res
            done_kind = None
            for i, call in enumerate(reply.tool_calls):
                if res.tool_calls >= self.limits["max_tool_calls_per_turn"]:
                    for skipped in reply.tool_calls[i:]:
                        self._tool_message(skipped, {"error": "not executed: tool-call limit of this turn reached"})
                    return self._stop(res, "max_tool_calls_per_turn")
                res.tool_calls += 1
                self._emit(ev.ToolCallEvent(phase="start", tool=call.name))
                result, failed = self._execute(call)
                if call.name == "update_draft" and failed:
                    self._draft_failures += 1
                    retries = self.guards.get("update_draft_retries")
                    if retries is not None and self._draft_failures > retries:
                        self._tool_message(call, result)
                        for skipped in reply.tool_calls[i + 1:]:
                            self._tool_message(skipped, {"error": "not executed: update_draft failed too many times; ask the user"})
                        return self._final_answer(res, "ask", stopped="update_draft_retries")
                self._emit(ev.ToolCallEvent(phase="end", tool=call.name, ok=not failed))
                if not failed and isinstance(result, dict) and "error" not in result:
                    if call.name in ev.PROPOSAL_TOOLS:
                        done_kind = done_kind or "proposal"
                    elif call.name in ev.LAUNCH_TOOLS and result.get("job_id"):
                        done_kind = "launch"
                self._emit_outcome(call.name, result, failed)
                self._tool_message(call, result)
                block = getattr(self, "_turn_block", None)
                if (failed and call.name in ev.PROPOSAL_TOOLS and block and block["kind"] == "ambiguous"
                        and self.guards.get("direct_proposal")):
                    # round 2026-12-20 (latency): the turn's answer is SPADE's fixed basis question (_harness_v2), so the
                    # turn ends at the first refused proposal instead of letting the model retry it (F7.3: 14 calls, 44 s)
                    for skipped in reply.tool_calls[i + 1:]:
                        self._tool_message(skipped, {"error": "not executed: SPADE asks the user first"})
                    self.trace.add("fixed_answer", what="ambiguous_basis_early", text="")
                    res.text = ""
                    self._postprocess(res, asks_spade, user_text)
                    self.messages.append({"role": "assistant", "content": res.text})
                    return res
                if (failed and call.name in ev.PROPOSAL_TOOLS and self.guards.get("direct_proposal") and self.guards.get("user_values")
                        and self._provenance_rejected()):
                    # round 2026-12-22 (bank E F8 r04: 5 refused proposals, 26 s): SPADE asks for the value it could not take from
                    # the user's words (_harness_v2, RELATIVE_ASK_TEXT); the model does not retry the proposal
                    for skipped in reply.tool_calls[i + 1:]:
                        self._tool_message(skipped, {"error": "not executed: SPADE asks the user first"})
                    self.trace.add("fixed_answer", what="relative_ask_early", text="")
                    res.text = ""
                    self._postprocess(res, asks_spade, user_text)
                    self.messages.append({"role": "assistant", "content": res.text})
                    return res
                errors_in_row = errors_in_row + 1 if failed else 0
                if errors_in_row >= MAX_CONSECUTIVE_ERRORS:
                    for skipped in reply.tool_calls[i + 1:]:
                        self._tool_message(skipped, {"error": "not executed: the turn stopped after repeated errors"})
                    return self._stop(res, "errors")
            if done_kind and self.guards.get("proposal_fixed_text"):
                return self._fixed_answer(res, done_kind, asks_spade, user_text)
            if not done_kind and res.model_calls >= EARLY_PROPOSE_AFTER_CALLS and self._early_propose(reply.tool_calls):
                # round 2026-12-20 (latency): the draft became ready in this batch, so SPADE proposes now and the turn ends
                # with its template (_proposal_template) instead of more model calls whose text the template replaces
                return self._fixed_answer(res, "proposal", asks_spade, user_text)

    def _execute(self, call: ToolCall) -> tuple[dict, bool]:
        if call.error:
            out = {"error": f"{call.error}; send the arguments as a JSON object matching the tool's schema"}
            self.trace.add("tool_error", name=call.name, error=out["error"], raw_arguments=call.raw_arguments)
            return out, True
        if call.name not in self.tools:
            out = {"error": f"unknown tool {call.name!r}; available: {visible_tools(self.state)}"}
            self.trace.add("tool_error", name=call.name, error=out["error"])
            return out, True
        key = (call.name, json.dumps(call.arguments, sort_keys=True, default=str))
        if self.guards["reject_repeats"] and key in getattr(self, "_turn_calls", {}):
            out = {"error": f"identical {call.name} call already made in this turn; use its result above instead of repeating it"}
            self.trace.add("tool_refused", name=call.name, arguments=call.arguments, reason="repeat")
            return out, True
        cap = (self.guards.get("per_turn_caps") or {}).get(call.name)
        counts = getattr(self, "_turn_counts", {})
        if cap is not None and counts.get(call.name, 0) >= cap:
            out = {"error": f"limit of {cap} {call.name} calls per turn reached; answer with what you already have"}
            self.trace.add("tool_refused", name=call.name, arguments=call.arguments, reason="cap")
            return out, True
        if hasattr(self, "_turn_calls"):
            self._turn_calls[key] = True
            counts[call.name] = counts.get(call.name, 0) + 1
        refusal = check_call(self.state, call.name)
        block = getattr(self, "_turn_block", None)
        if not refusal and block and call.name in ("propose_experiments", "propose_tuning"):
            refusal = (f"SPADE cannot propose this request: {block['reason']}. Tell the user and offer the closest alternative."
                       if block["kind"] == "not_simulable" else
                       f"the user wants their own {block['plant_word']}: ask for its parameters, or whether to use SPADE's stock one, before proposing"
                       if block["kind"] == "own_plant" else
                       "the user has not said which plant to simulate: ask which one, with SPADE's options (recommend_plant), before proposing"
                       if block["kind"] == "plant_unnamed" else
                       f"the basis of {block['quantity']} is ambiguous: ask the user whether it is peak or RMS, phase or line, before proposing")
        if not refusal and call.name in ("propose_experiments", "propose_tuning") and self.guards.get("user_values"):
            from driveflow.assistant import guardrails as _gr

            missing = _gr.unaccounted_values(getattr(self, "_turn_user_text", ""), self.state.draft)
            if missing:  # AI-N55 v5: never propose with a default in place of a value the user gave
                self._unaccounted = missing
                refusal = (f"the user's values {', '.join(missing)} are not in the draft. Record each one with update_draft if it maps to a "
                           "field; if it cannot be used (out of range, unclear what it refers to), tell the user why and ask. "
                           "Never propose with a default in its place.")
                if hasattr(self, "_turn_calls"):
                    self._turn_calls.pop(key, None)  # once the values are recorded, the same proposal may be made again
        if not refusal and call.name in ("propose_experiments", "propose_tuning") and self.guards.get("user_values") and self.guards.get("direct_proposal"):
            rejected = self._provenance_rejected()
            if rejected:  # round 2026-12-22: never propose with a default in place of a value SPADE could not take from the user
                refusal = (f"{', '.join(rejected)}: the value you computed from the user's words was rejected (the user did not write "
                           "that number). Do not propose with a default in its place: ask the user which value they want, quoting their words.")
                if hasattr(self, "_turn_calls"):
                    self._turn_calls.pop(key, None)
        if refusal:
            self.trace.add("tool_refused", name=call.name, arguments=call.arguments, reason=refusal)
            return {"error": refusal}, True
        try:
            result = self.tools[call.name].fn(self.state, **call.arguments)
        except ToolFailure as exc:
            self.trace.add("tool_error", name=call.name, arguments=call.arguments, error=str(exc))
            self._record_patch(call, {"ok": False})
            return {"error": str(exc)}, True
        except TypeError as exc:  # wrong or missing arguments
            self.trace.add("tool_error", name=call.name, arguments=call.arguments, error=str(exc), code_error=True)
            log.warning("assistant tool %s: bad arguments %s: %s", call.name, call.arguments, exc)  # AI-N74: the detail goes to the log
            return {"error": f"bad arguments: {exc}"}, True
        except Exception as exc:  # noqa: BLE001 -- a tool bug must not end the session; the model sees it
            self.trace.add("tool_error", name=call.name, arguments=call.arguments, error=f"{type(exc).__name__}: {exc}", code_error=True)
            log.exception("assistant tool %s failed", call.name)
            return {"error": f"{type(exc).__name__}: {exc}"}, True
        self.state.ledger.add_tool_result(call.name, call.id, result)
        if call.name == "search_docs" and isinstance(result, dict) and hasattr(self, "_turn_searches"):
            self._turn_searches.append((" ".join(sorted(str(call.arguments.get("query", "")).lower().split())), len(result.get("hits") or [])))
        if self.guards.get("cards") and isinstance(result, dict):
            from driveflow.assistant import cards

            new = cards.card_from_tool(call.name, call.arguments, result)
            if new and hasattr(self, "_res"):
                self._res.cards.extend(new)
                theory = getattr(self, "_theory_q", False) and call.name in ("explain_spade", "search_docs")
                # AI-N55 v4 (F1.14 t06): "add at most one sentence" cut general-theory answers to a line
                result = {**result, "shown_to_user": cards.SHOWN_NOTE_THEORY if theory else cards.SHOWN_NOTE}
        self.trace.add("tool_result", name=call.name, arguments=call.arguments, result=result)
        self.trace.draft_events.append({"role": "tool", "name": call.name, "call_id": call.id, "result": result})
        self._record_patch(call, result)
        failed = isinstance(result, dict) and result.get("ok") is False
        return result, failed

    # --- jobs ----------------------------------------------------------------------------------
    def _refresh_jobs(self) -> list:
        if not self.state.jobs:
            return []
        fn = self.job_refresher
        if fn is None:
            from driveflow.assistant.tools import refresh_jobs as fn
        changes = fn(self.state)
        for c in changes:
            self._emit(ev.JobEvent(job_id=str(c["job_id"]), state=str(c["to"]), done=c.get("done"), total=c.get("total")))
        return changes

    def job_updates(self, lang: str | None = None) -> list:
        """Interface layer: read the jobs (after the worker ran, or on the page's refresh), emit their
        events and return one fixed message per job that reached a terminal state since the last read:
        [{"job_id", "state", "text", "cards"}]. No model call; the numbers are only in the card, which
        comes from the same tool the model would call (summarize_results / check_requirements). The
        message is also appended to the conversation so the model knows the job ended."""
        from driveflow.assistant import answer, cards

        # the language of the conversation (the last message may be "/run" or the button)
        lang = lang or answer.language(" ".join(m["content"] for m in self.messages if m["role"] == "user" and not m["content"].startswith(NOTE_PREFIX)))
        out = []
        for c in self._refresh_jobs():
            if c["to"] not in TERMINAL_JOB_STATES:
                continue
            tool = next((t for t, k in RESULT_TOOL_KIND.items() if k == c.get("kind")), None)
            new_cards, err = [], None
            if c["to"] in ("completed", "partially_completed") and tool in self.tools:
                try:
                    result = self.tools[tool].fn(self.state, job_id=c["job_id"])
                    new_cards = cards.card_from_tool(tool, {"job_id": c["job_id"]}, result)
                    self.state.ledger.add_tool_result(tool, f"job_updates:{c['job_id']}", result)
                    self._emit(ev.ResultsReady(run_id=str(result.get("run_id", ""))))
                except ToolFailure as exc:
                    err = str(exc)
            text = JOB_DONE[lang][c["to"]].format(job=c["job_id"]) + (f" ({err})" if err and not self.guards.get("results_in_chat") else "")
            if self.guards.get("results_in_chat") and c.get("kind") == "scenario_sweep":
                # plan 2026-12-19 (F3): the result card (plots, metrics in Python, a summary from its own numbers); a failure is
                # told in plain words and its detail goes to the log
                from driveflow.assistant import results_card as rc

                if err:
                    log.error("results of job %s: %s", c["job_id"], err)
                try:
                    rcard = rc.from_job(c["job_id"], lang)
                    self.state.ledger.add_tool_result("results_card", f"job_updates:{c['job_id']}", {"metrics": rcard["metrics"], "lines": rcard["lines"]})
                    new_cards = [x for x in new_cards if not x.get("title", "").startswith("Results")] + [rcard]
                    text = rcard["summary"] if c["to"] in ("completed", "partially_completed") else rc.FAILED[lang].format(job=c["job_id"])
                except Exception as exc:  # noqa: BLE001 -- never a trace in the chat
                    log.exception("result card of job %s failed: %s", c["job_id"], exc)
                    if c["to"] not in ("completed", "partially_completed"):
                        text = rc.FAILED[lang].format(job=c["job_id"])
            self.messages.append({"role": "assistant", "content": text})
            self.trace.add("job_update", job_id=c["job_id"], state=c["to"], text=text, cards=[x["title"] for x in new_cards])
            out.append({"job_id": c["job_id"], "state": c["to"], "text": text, "cards": new_cards})
        return out

    def _emit_outcome(self, tool: str, result: dict, failed: bool) -> None:
        """The UI-level events a tool result implies (FE-1)."""
        if failed and (tool in RESULT_TOOL_KIND or tool == "get_job_status") and jobs_running(self.state):
            # Demo fixes: asking for results (or the status again) while the job runs is not an error;
            # the avatar stays "running". The model still gets the refusal as the tool's result.
            j = next(j for j in reversed(self.state.jobs) if j.get("status") not in TERMINAL_JOB_STATES)
            self._emit(ev.JobEvent(job_id=str(j["job_id"]), state=str(j.get("status") or "running")))
            return
        if failed:
            msg = ""
            if isinstance(result, dict):
                msg = str(result.get("error") or (result.get("errors") or [{}])[0].get("error", ""))
            self._emit(ev.ErrorEvent(where=f"tool:{tool}", message=msg[:300]))
            return
        if not isinstance(result, dict):
            return
        if tool in ev.PROPOSAL_TOOLS:
            cost = result.get("cost") or {}
            n = len(result["experiments"]) if isinstance(result.get("experiments"), list) else None
            self._emit(ev.ProposalReady(draft_hash=str(result.get("draft_hash", "")), n_experiments=n, est_wall_s=cost.get("est_cpu_s")))
        elif tool in ev.LAUNCH_TOOLS:
            self._emit(ev.JobEvent(job_id=str(result.get("job_id", "")), state="queued", done=0, total=result.get("n_conditions") or result.get("evaluations")))
        elif tool == "get_job_status":
            p = result.get("progress") or {}
            self._emit(ev.JobEvent(job_id=str(result.get("job_id", "")), state=str(result.get("state", "")), done=p.get("done"), total=p.get("total")))
        elif tool in ev.RESULT_TOOLS:
            self._emit(ev.ResultsReady(run_id=str(result.get("run_id", ""))))

    def _record_patch(self, call: ToolCall, result: dict) -> None:
        if call.name == "update_draft" and isinstance(call.arguments, dict) and "ops" in call.arguments:
            # Inserted before the tool's own result so the replay sees the evidence in the same order.
            ev = {"role": "patch", "ops": call.arguments["ops"], "accepted": bool(result.get("ok"))}
            if self.trace.draft_events and self.trace.draft_events[-1].get("call_id") == call.id:
                self.trace.draft_events.insert(len(self.trace.draft_events) - 1, ev)
            else:
                self.trace.draft_events.append(ev)

    def _tool_message(self, call: ToolCall, result: dict) -> None:
        self.messages.append({"role": "tool", "tool_name": call.name, "content": json.dumps(result, ensure_ascii=False, default=str)})

    def _stop(self, res: TurnResult, why: str) -> TurnResult:
        if self.guards["final_answer"]:
            return self._final_answer(res, "final", stopped=why)
        res.stopped, res.text = why, STOP_MESSAGES[why]
        self.messages.append({"role": "assistant", "content": res.text})
        self.trace.add("stopped", reason=why)
        return res

    def _nodoc_allowed(self) -> bool:
        """'Not documented' only after search_docs found nothing for two distinct queries (round 3)."""
        empty = {q for q, n in getattr(self, "_turn_searches", []) if n == 0}
        return len(empty) >= 2

    def _plant_cards(self, res: TurnResult) -> None:
        if not self.guards.get("cards"):
            return
        from driveflow.assistant import cards

        have = {c["title"] for c in res.cards}
        for plant in cards.plants_named(res.text):
            c = cards.plant_card(plant)
            if c and c["title"] not in have:
                res.cards.append(c)
                have.add(c["title"])

    def _fixed_answer(self, res: TurnResult, kind: str, asks_spade: bool, user_text: str) -> TurnResult:
        """Speed guards: end the turn with FIXED_TEXT[kind] (no model call), then the usual post-processing."""
        from driveflow.assistant import answer

        res.text = FIXED_TEXT[kind][(getattr(self, "lang", None) if self.guards.get("language_note") else None) or answer.language(user_text)]
        self.trace.add("fixed_answer", what=kind, text=res.text)
        self.messages.append({"role": "assistant", "content": res.text})
        self._postprocess(res, asks_spade, user_text)
        return res

    def _final_answer(self, res: TurnResult, note: str, stopped: str | None) -> TurnResult:
        """One model call WITHOUT tools so the user gets an answer with what the turn has (guard
        ``final_answer``); a still-empty reply falls back to a fixed message, never to nothing."""
        res.stopped = stopped
        if stopped:
            self.trace.add("stopped", reason=stopped)
        self._note(note, res)
        self._emit(ev.LlmCall(phase="start"))
        think = self.guards.get("final_think")
        reply = self.client.chat(self.messages, [], seed=self.seed, **({"think": think} if think is not None else {}))
        res.model_calls += 1
        res.tokens += (reply.prompt_tokens or 0) + (reply.completion_tokens or 0)
        self._emit(ev.LlmCall(phase="end", tokens=(reply.prompt_tokens or 0) + (reply.completion_tokens or 0)))
        self.trace.add("model", visible_tools=[], text=reply.text, tool_calls=[], prompt_tokens=reply.prompt_tokens,
                       completion_tokens=reply.completion_tokens, latency_s=reply.latency_s, final=True)
        text = reply.text.strip() if not reply.tool_calls else ""
        res.text = text or (STOP_MESSAGES[stopped] if stopped else EMPTY_FALLBACK)
        self.messages.append({"role": "assistant", "content": res.text})
        if text:
            user_text = next((m["content"] for m in reversed(self.messages) if m["role"] == "user" and not m["content"].startswith(NOTE_PREFIX)), "")
            self._postprocess(res, self.guards["nudge_docs"] and self._spade_reference(user_text), user_text)
        else:
            self._plant_cards(res)
            if not stopped and self.guards.get("direct_proposal") and self.guards.get("spade_answer_cards"):
                # round 2026-12-22 (bank E e42): documentation cards that share no word with the question are not shown
                from driveflow.assistant import answer as _answer

                asked = next((m["content"] for m in reversed(self.messages) if m["role"] == "user" and not m["content"].startswith(NOTE_PREFIX)), "")
                if (getattr(self, "lang", None) or _answer.language(asked)) == "en":
                    self._drop_offtopic_doc_cards(res, asked)
            if not stopped and self.guards.get("direct_proposal") and self.guards.get("spade_answer_cards") and any(
                    c.get("tool") in ("search_docs", "explain_spade") and c.get("lines") for c in res.cards):
                # round 2026-12-21 (F8 pk08 of bank D): an empty final reply with documentation cards shown points to the
                # cards in the user's language, not the bilingual "could not produce an answer"
                from driveflow.assistant import answer

                lang = getattr(self, "lang", None) or answer.language(next((m["content"] for m in reversed(self.messages) if m["role"] == "user"
                                                                            and not m["content"].startswith(NOTE_PREFIX)), ""))
                res.text = answer.CARD_ONLY[lang]
                self.messages[-1]["content"] = res.text
                self.trace.add("postprocess", what="empty_reply_cards", shown=res.text)
        return res

    def _postprocess(self, res: TurnResult, asks_spade: bool, user_text: str) -> None:
        """F1.9: what the user reads (answer.py). The model's own text stays in the trace."""
        from driveflow.assistant import answer

        raw, lang = res.text, (getattr(self, "lang", None) if self.guards.get("language_note") else None) or answer.language(user_text)
        if self._auto_propose(res, lang):
            raw = res.text
        dropped_all = False
        if self.guards.get("direct_proposal") and self.guards.get("spade_answer_cards") and lang == "en":
            dropped_all = self._drop_offtopic_doc_cards(res, user_text)
        doc_cards = [c for c in res.cards if c.get("tool") in ("search_docs", "explain_spade")]
        v2 = self.guards.get("harness_v2")
        spade_mode = self.state.mode in ("question", "undetermined") if v2 else True
        theory = (self.guards.get("theory_answers") and spade_mode and not _SPADE_REF.search(user_text or "") and not getattr(self, "_usage_q", False)
                  and (getattr(self, "_theory_q", False) or (_GENERAL.search(raw or "") and not _says_nodoc(raw, self.guards))))
        if theory:  # AI-N55: general background labelled as such is kept whole (the user did not ask about SPADE itself)
            self.trace.add("postprocess", what="theory_answer", raw=raw)
        elif dropped_all and asks_spade and spade_mode:  # round 2026-12-22 (bank E e42): no card answers the question
            from driveflow.assistant import feature_match as _fm

            res.text = _fm.NODOC[lang]
            res.cards.append({"tool": "search_docs", "title": f"No documentation found for: {(user_text or '').strip()[:80]}",
                              "source": "docs/, README.md", "lines": []})
            self.trace.add("postprocess", what="offtopic_doc_cards_nodoc", raw=raw, shown=res.text)
        elif self.guards.get("spade_answer_cards") and asks_spade and doc_cards and spade_mode:
            res.text, kept = answer.spade_answer(raw, doc_cards, lang)
            self.trace.add("postprocess", what="spade_answer", raw=raw, kept_sentence=kept)
        elif self.guards.get("strip_draft_numbers") and self.state.mode in ("configuration", "objective"):
            text, removed = answer.strip_draft_numbers(raw, self.state.draft)
            if removed:
                res.text = text or answer.SEE_PANEL[lang]
                self.trace.add("postprocess", what="strip_draft_numbers", raw=raw, removed=removed, shown=res.text)
        if v2:
            self._harness_v2(res, user_text, lang)
        if theory and res.text.strip() and not _GENERAL.search(res.text):
            res.text = _label_theory(res.text, lang)
        if (self.guards.get("defining_values_text") and not self.guards.get("proposal_template") and self.state.proposal is not None
                and self._proposed_this_turn()):
            from driveflow.assistant import defining

            got = defining.sentence_and_card(self.state.draft, lang)
            if got:  # Luciano 2026-12-07: propose with the defaults marked, name the defining values, ask whether to change them
                res.text = (res.text.rstrip() + "\n\n" if res.text.strip() else "") + got[0]
                res.cards.append(got[1])
                self.trace.add("postprocess", what="defining_values", shown=got[0])
        if getattr(self, "_usage_cards", None) and res.text.strip():  # v8: one sentence; the card carries the steps
            first = next((x for x in answer.sentences(_GENERAL.sub("", res.text)) if x.strip()), "")
            if first and first.strip() != res.text.strip():
                self.trace.add("postprocess", what="usage_one_sentence", raw=res.text, shown=first)
                res.text = first.strip()
        if self.guards.get("feature_match") and res.text:
            self._feature_guards(res, user_text, lang)
        if self.guards.get("action_claims") and res.text:  # AI-N66: no claim of an action this turn did not do
            from driveflow.assistant import guardrails as gr

            events = self.trace.events[getattr(self, "_turn_event_start", 0):]
            done = {e["name"] for e in events if e["kind"] == "tool_result"
                    and not (isinstance(e.get("result"), dict) and (e["result"].get("ok") is False or "error" in e["result"]))}
            before = res.text
            text, kinds = gr.strip_action_claims(res.text, done, lang, self._proposal_pending())
            if kinds:
                res.text = text or (answer.SEE_PANEL[lang] if self.state.mode in ("configuration", "objective")
                                    else self._card_only_or(EMPTY_FALLBACK, res, lang))
                self.trace.add("postprocess", what="action_claims", raw=before, removed=kinds, shown=res.text)
        if self.guards.get("acronym_expansions") and res.text:  # AI-N69: SPADE's expansions of DPC and MPC
            from driveflow.assistant import acronyms

            before = res.text
            res.text, fixed = acronyms.fix(res.text, lang, user_text)
            if fixed:
                self.trace.add("postprocess", what="acronym_expansions", raw=before, replaced=fixed, shown=res.text)
        if self.guards.get("internal_names") and res.text:  # AI-N63: internal tool names never reach the user
            from driveflow.assistant import guardrails as gr

            before = res.text
            text, found = gr.strip_internal_names(res.text, lang)
            if found:
                res.text = text.strip() or self._card_only_or(EMPTY_FALLBACK, res, lang)
                self.trace.add("postprocess", what="internal_names", raw=before, removed=found, shown=res.text)
        if self.guards.get("feature_match"):
            self._plecs_note(res, user_text, lang)
        if self.guards.get("proposal_template"):
            self._proposal_template(res, lang)
        self._plant_cards(res)

    def _proposal_template(self, res: TurnResult, lang: str) -> None:
        """Plan 2026-12-19 (F2, D3): a proposal made in this turn is shown with SPADE's template (defining.proposal_text): the
        values with their human name, unit and origin ("tú" / "nominal" / "por defecto"), how to confirm and one short question.
        The model keeps at most one context sentence, and only one without numbers or questions."""
        from driveflow.assistant import answer, defining

        if self.state.proposal is None or not self._proposed_this_turn():
            return
        fixed = {FIXED_TEXT["proposal"][x] for x in ("es", "en")} | {answer.SEE_PANEL[x] for x in ("es", "en")}
        first = next((x.strip() for x in answer.sentences(res.text or "") if x.strip()), "")
        def safe(x: str) -> bool:
            return bool(x) and x not in fixed and not any(f.startswith(x) for f in fixed) and len(x) <= 200 \
                and not re.search(r"\d|\?|¿", x) and not x.rstrip().endswith(":") and not PROPOSAL_WORDS.search(x)

        if self.guards.get("natural_output"):  # F6: up to 3 leading context sentences, each one safe (no numbers, no questions)
            keep = []
            for x in (y.strip() for y in answer.sentences(res.text or "") if y.strip()):
                if len(keep) == 3 or not safe(x):
                    break
                keep.append(x)
            context = " ".join(keep)
        else:
            context = first if safe(first) else ""
        basis = getattr(self, "_basis_assumed", None)
        text = defining.proposal_text(self.state.draft, lang, context, basis_assumed=bool(basis))
        if text is None:
            return
        if basis and self.state.draft.plant == "vsc_dpc_v1":
            self._basis_assumed = None  # said once, in this proposal
        from driveflow.assistant import guardrails as gr

        if gr.JOB_STATE_LEAD[lang] in (res.text or ""):  # SPADE's own sentence about an earlier job stays
            text = gr.JOB_STATE_LEAD[lang] + "\n\n" + text
        before = res.text
        res.text = text
        res.cards[:] = [c for c in res.cards if c.get("tool") != "defining"] + [defining.proposal_card(self.state.draft, lang)]
        self.trace.add("postprocess", what="proposal_template", raw=before, shown=res.text)

    def _confirmation_turn(self, res: TurnResult) -> TurnResult:
        """AI-N70 (hotfix v0.4.1, H4): after "sí" / "dale" / "go ahead" / "ok" / "no", or the Run button, the text is a
        fixed template for the real state (confirmation_text.py). A recorded confirmation launches through today's path:
        the proposal's launch tool, run by SPADE through ``_execute`` and ``check_call`` (which still require the user's
        confirmation of this draft hash). The model is not called in this turn."""
        from driveflow.assistant import confirmation_text as ct, defining
        from driveflow.assistant.core.llm import ToolCall
        from driveflow.assistant.core.policy import LAUNCH_TOOLS

        lang, kind = self.lang, self._confirm_turn
        if kind == "launch":
            tool = self.state.proposal.tool if self.state.proposal is not None else LAUNCH_TOOLS.get(self.state.mode)
            call = ToolCall(name=tool, arguments={}, id="spade-confirmed-launch")
            res.tool_calls += 1
            self._emit(ev.ToolCallEvent(phase="start", tool=tool))
            result, failed = self._execute(call)
            failed = failed or not (isinstance(result, dict) and result.get("job_id"))
            self._emit(ev.ToolCallEvent(phase="end", tool=tool, ok=not failed))
            self._emit_outcome(tool, result, failed)
            if failed and self.guards.get("proposal_template"):
                # AI-N76: the reason stays in the log and the trace; the user never reads tool or mode names. A proposal made
                # stale by a later change is proposed again from the current draft (nothing is launched)
                why = str((result or {}).get("error", ""))
                log.info("confirmed launch refused: %s", why)
                p = self.state.proposal
                if p is not None and p.draft_hash != self.state.draft.hash() and self.state.mode == "configuration":
                    again, refail = self._execute(ToolCall(name="propose_experiments", arguments={}, id="spade-stale-propose"))
                    if not refail and isinstance(again, dict) and "draft_hash" in again:
                        res.text = ct.TEXT["stale"][lang]
                        card = defining.proposal_card(self.state.draft, lang)
                        res.cards.extend([card] if card else [])
                    else:
                        res.text = ct.TEXT["launch_refused"][lang]
                else:
                    res.text = ct.TEXT["launch_refused"][lang]
            elif failed:
                res.text = ct.TEXT["launch_failed"][lang].format(why=str((result or {}).get("error", ""))[:200])
            else:
                res.text = ct.TEXT["launched"][lang].format(run=result["job_id"])
                self.messages.append({"role": "system" if self.guards.get("harness_v2") else "user",
                                      "content": NOTE_PREFIX + f"SPADE launched the confirmed proposal as job {result['job_id']}; the user sees it in Experiment Runs."})
        else:
            res.text = ct.TEXT[kind][lang]
        self.messages.append({"role": "assistant", "content": res.text})
        self.trace.add("fixed_answer", what=f"confirmation_{kind}", text=res.text)
        return res

    def _feature_guards(self, res: TurnResult, user_text: str, lang: str) -> None:
        """AI-N72 (hotfix v0.4.1, H1), deterministic rules on the text the user reads:
        1. an answer about a feature the user did not name is replaced (never a silent substitution);
        2. a turn that shows "No documentation found" may not describe a feature the user did not name;
        Rule 3 (every answer about PLECS ends with what the code requires and that real PLECS has never been run in SPADE)
        is ``_plecs_note``, applied after every other guard so that none of them trims it."""
        from driveflow.assistant import feature_match as fm

        intended = getattr(self, "_feature", None)
        if self.state.mode in ("question", "undetermined") or not self.guards.get("harness_v2"):
            others = fm.other_pages_named(res.text, user_text, intended)
            nodoc = any(c.get("title", "").startswith("No documentation found") for c in res.cards)
            if others and intended:
                before = res.text
                res.text = fm.ABOUT[lang].format(name=fm.features()[intended]["name"])
                self.trace.add("postprocess", what="feature_substitution", raw=before, others=others, shown=res.text)
            elif others and nodoc and not _GENERAL.search(res.text):
                before = res.text
                res.text = fm.NODOC[lang]
                self.trace.add("postprocess", what="feature_nodoc", raw=before, others=others, shown=res.text)

    def _plecs_note(self, res: TurnResult, user_text: str, lang: str) -> None:
        """AI-N72 rule 3: an answer about PLECS ends with FEATURE_MATCH.PLECS_NOTE (fixed text from the code's facts)."""
        from driveflow.assistant import feature_match as fm

        if (getattr(self, "_feature", None) in fm.PLECS_FEATURES or fm.names_plecs(user_text) or fm.names_plecs(res.text)) \
                and fm.PLECS_NOTE[lang] not in res.text:
            before = res.text
            res.text = res.text.rstrip() + "\n\n" + fm.PLECS_NOTE[lang]
            self.trace.add("postprocess", what="plecs_note", raw=before, shown=res.text)

    def _capability_answer(self, res: TurnResult, user_text: str) -> TurnResult:
        """AI-N71 (hotfix v0.4.1, H2): a fixed sentence and a card from configs/assistant_catalog.yaml and the code. When
        the question also names something SPADE does not simulate (not a fault), one fixed line says so."""
        from driveflow.assistant import capability, guardrails as gr, tools as _tools

        lang = self.lang
        res.text, c = capability.answer(self._capability, lang)
        res.cards.append(c)
        res.cards.extend(x for x in gr.plant_cards_for_question(user_text) if x["title"] not in {y["title"] for y in res.cards})
        name = _tools.not_simulable_name(user_text)
        if name and not _tools.not_simulable_in(user_text)["reason"].startswith("faults"):
            res.text += "\n\n" + gr.NOT_SIMULABLE_LINE[lang].format(x=name[lang])
        if self.guards.get("feature_match") and hasattr(self, "_plecs_note"):  # with AI-N72: answers that name PLECS carry its note
            self._plecs_note(res, user_text, lang)
        self.messages.append({"role": "assistant", "content": res.text})
        self.trace.add("fixed_answer", what=f"capability_{self._capability}", text=res.text)
        return res

    def _examples_turn(self, res: TurnResult, user_text: str) -> TurnResult:
        text, cards = self._example_answer
        res.text = text
        if self.guards.get("usage_cards"):  # F7.3 finding: the page's usage card comes with its examples (how, then examples)
            from driveflow.assistant import usage

            have = {c.get("page") for c in res.cards if c.get("tool") == "usage"}
            for c in cards:
                p = c.get("page")
                if c.get("tool") == "examples" and p and p not in have and p in usage.pages():
                    res.cards.append(usage.card(p, user_text, self.lang))
                    have.add(p)
        res.cards.extend(cards)
        if self.guards.get("feature_match"):
            self._plecs_note(res, user_text, self.lang)
        self.messages.append({"role": "assistant", "content": res.text})
        self.trace.add("fixed_answer", what="examples", text=res.text)
        return res

    def _repeat(self, res: TurnResult, job_id: str) -> TurnResult:
        """F3: the draft of a launched job (its snapshot, taken at launch) becomes the proposal again; the user changes what
        they want and confirms as always. Nothing is launched here."""
        from driveflow.assistant.core.llm import ToolCall
        from driveflow.assistant.draft import Draft

        lang = self.lang
        job = next((j for j in self.state.jobs if j.get("job_id") == job_id and j.get("draft_snapshot")), None)
        if job is None:
            res.text = REPEAT_TEXT["unknown"][lang]
            self.messages.append({"role": "assistant", "content": res.text})
            return res
        self.state.draft = Draft.from_dict(job["draft_snapshot"])
        self.state.mode = "configuration"
        self.state.proposal, self.state.confirmation = None, None
        result, failed = self._execute(ToolCall(name="propose_experiments", arguments={}, id="spade-repeat-propose"))
        if failed:
            res.text = REPEAT_TEXT["unknown"][lang]
        else:
            self._proposal_template(res, lang)
            res.text = REPEAT_TEXT["lead"][lang] + "\n\n" + res.text
        self.messages.append({"role": "assistant", "content": res.text})
        self.trace.add("fixed_answer", what="repeat", job=job_id, text=res.text)
        return res

    def _prepare_example(self, res: TurnResult, example_id: str) -> TurnResult:
        """F2: fill the draft with a ready example through the same checked tools (its values enter the Ledger as the
        result of SPADE's example library, origin 'suggested') and propose it. Nothing is launched: the proposal waits for
        the user's confirmation as any other."""
        from driveflow.assistant import examples as X, objective
        from driveflow.assistant.core.llm import ToolCall

        ex, lang = X.get(example_id), self.lang
        lr = X.ledger_result(ex)
        self.state.ledger.add_tool_result("examples", f"example:{example_id}", lr)
        self.trace.add("tool_result", name="examples", arguments={"example": example_id}, result=lr)
        self.state.proposal, self.state.confirmation = None, None
        self.state.draft = type(self.state.draft)()
        tuning = ex["kind"] == "tuning"
        steps = [ToolCall(name="set_mode", arguments={"mode": "objective" if tuning else "configuration"}, id="spade-example-mode")]
        ops = ([{"op": "set_plant", "plant": ex["plant"]}, {"op": "set_controller", "controller_type": ex["controller"]}] if tuning
               else X.draft_ops(ex))
        steps.append(ToolCall(name="update_draft", arguments={"ops": ops}, id="spade-example-draft"))
        for call in steps:
            result, failed = self._execute(call)
            if failed or (isinstance(result, dict) and result.get("errors")):
                log.error("example %s could not be prepared: %s", example_id, result)
                res.text = X.PREPARE_FAILED[lang]
                self.messages.append({"role": "assistant", "content": res.text})
                return res
        if tuning:
            try:
                r = objective.from_example(self.state, ex, lr["source"])
                self.trace.add("tool_result", name="examples_objective", arguments={"example": example_id}, result=r)
            except ToolFailure as exc:
                log.error("example %s objective rejected: %s", example_id, exc)
                res.text = X.PREPARE_FAILED[lang]
                return res
        result, failed = self._execute(ToolCall(name="propose_tuning" if tuning else "propose_experiments", arguments={}, id="spade-example-propose"))
        if failed:
            res.text = X.PREPARE_FAILED[lang]
            return res
        res.text = X.PREPARED[lang].format(title=ex["title"][lang])
        if not tuning:
            self._proposal_template(res, lang)
            res.text = X.PREPARED[lang].format(title=ex["title"][lang]) + "\n\n" + res.text
        self.messages.append({"role": "assistant", "content": res.text})
        self.trace.add("fixed_answer", what="example_prepared", example=example_id, text=res.text)
        return res

    def _auto_propose(self, res: TurnResult, lang: str) -> bool:
        """AI-N55 v3 (Luciano 2026-12-07, decision 4): the draft is complete with coherent defaults but the model only asked;
        SPADE makes the proposal through the same checked path (it never launches). Not when this turn is blocked."""
        from driveflow.assistant.core.llm import ToolCall
        from driveflow.assistant.core.policy import draft_ready

        salvaged = self._salvage_rejected_patch() if self.guards.get("direct_proposal") else []
        p = self.state.proposal
        # AI-N77 (F7.3, t39): a proposal made stale by a change in this conversation is proposed again from the current draft
        # (guard proposal_template); the user confirms the new hash as always, nothing is launched here
        stale = bool(p is not None and self.guards.get("proposal_template") and p.draft_hash != self.state.draft.hash())
        # round 2026-12-20: a turn stopped only because update_draft failed may still propose once the salvage recorded the values
        stopped_ok = not res.stopped or (salvaged and res.stopped == "update_draft_retries")
        base = (self.guards.get("auto_propose") and stopped_ok and self.state.mode == "configuration" and (p is None or stale)
                and not getattr(self, "_turn_block", None) and not self._proposed_this_turn())
        if base and self.guards.get("proposal_template") and self.state.draft.plant and self.state.draft.controller_type is None:
            # plan 2026-12-19 D3 (F7.3 finding): the single allowed controller (AI-N55 v4, guardrails.fill_single_choice) is
            # filled before the proposal is considered, not after it, so that the defaults can be proposed
            from driveflow.assistant import guardrails as gr

            filled = gr.fill_single_choice(self.state)
            if filled:
                res.cards.append({"tool": "filled", "title": "SPADE filled these values", "source": "configs/plant_catalog.yaml (single allowed value)", "lines": filled})
                self.trace.add("postprocess", what="fill_single_choice", lines=filled, before="auto_propose")
        if not (base and draft_ready(self.state)):
            return False
        call = ToolCall(name="propose_experiments", arguments={}, id="spade-auto-propose")
        result, failed = self._execute(call)
        if failed or not (isinstance(result, dict) and "draft_hash" in result):
            return False
        self.messages.append({"role": "system" if self.guards.get("harness_v2") else "user",
                              "content": NOTE_PREFIX + "SPADE proposed the experiment from the draft (the card is shown); the user must confirm it before anything runs."})
        res.text = FIXED_TEXT["proposal"][lang] if self.guards.get("proposal_fixed_text") else res.text
        self.trace.add("postprocess", what="auto_propose", shown=res.text)
        return True

    def _direct_turn(self, res: TurnResult, user_text: str) -> TurnResult | None:
        """Guard ``direct_proposal`` (direct.py): the operations of a direct simulation request go through the same checked
        tools as the model's: set_mode, update_draft (each number checked against the user's words), propose_experiments.
        The turn ends with SPADE's proposal template and nothing is launched. When a step is refused, the model handles the
        turn from the state reached, told what SPADE recorded (None is returned)."""
        from driveflow.assistant import guardrails as gr
        from driveflow.assistant.core.llm import ToolCall
        from driveflow.assistant.core.policy import draft_ready

        st, role = self.state, ("system" if self.guards.get("harness_v2") else "user")
        if st.mode != "configuration":
            _r, failed = self._execute(ToolCall(name="set_mode", arguments={"mode": "configuration"}, id="spade-direct-mode"))
            if failed:
                return None
        result, failed = self._execute(ToolCall(name="update_draft", arguments={"ops": self._direct_ops}, id="spade-direct-draft"))
        why = None
        if failed:
            why = "update_draft refused: " + "; ".join(str(e.get("error")) for e in (result.get("errors") or []) if isinstance(e, dict))
        elif not draft_ready(st) or gr.unaccounted_values(user_text, st.draft):
            why = "the draft is not ready to propose"
        else:
            result, failed = self._execute(ToolCall(name="propose_experiments", arguments={}, id="spade-direct-propose"))
            if failed or not (isinstance(result, dict) and "draft_hash" in result):
                why = f"propose_experiments refused: {result.get('error') if isinstance(result, dict) else result}"
        if why:
            self.messages.append({"role": role, "content": NOTE_PREFIX + f"SPADE tried to record this request by itself ({why}). "
                                  f"Mode: {st.mode}; draft plant: {st.draft.plant}. Continue from this state."})
            self.trace.add("postprocess", what="direct_request_fallback", reason=why)
            return None
        self.messages.append({"role": role, "content": NOTE_PREFIX + "SPADE proposed the experiment from the draft (the card is "
                              "shown); the user must confirm it before anything runs."})
        if self.guards.get("cards"):
            from driveflow.assistant import cards

            c = cards.plant_card(st.draft.plant)
            if c and c["title"] not in {x["title"] for x in res.cards}:
                res.cards.insert(0, c)
        self.trace.add("postprocess", what="direct_request")
        return self._fixed_answer(res, "proposal", False, user_text)

    def _plant_unnamed(self, text: str) -> bool:
        """A request to simulate when no plant is set and no user turn of this conversation names one (round 2026-12-21)."""
        from driveflow.assistant import direct, tools as _tools

        st = self.state
        from driveflow.assistant import defining as _df

        kind = (_df._CONVERTER_WORD.search(text or "") or _df._MOTOR_WORD.search(text or "")
                or re.search(r"\b(planta|plant|sistema|system|algo|something|simulaci[oó]n|simulation)\b", text or "", re.I))
        if (st.draft.plant is not None or st.proposal is not None or not _ASKS_TO_SIMULATE.search(text or "") or _NOT_WHICH.search(text or "")
                or not kind or "run_experiments" in (text or "")):
            return False
        said = " ".join(m["content"] for m in self.messages if m.get("role") == "user" and isinstance(m.get("content"), str)
                        and not m["content"].startswith(NOTE_PREFIX))
        return not any(m.get("plant") for m in (_tools.recommend_plant(st, said + " " + text).get("matches") or []))

    def _early_propose(self, calls: list) -> bool:
        """Guard ``direct_proposal``: after a batch with a successful update_draft that leaves the draft ready (configuration
        mode, no proposal, no request limit, every value the user gave recorded), SPADE proposes through the checked tool.
        Nothing is launched; the user confirms as always. False (and no trace of the attempt in the repeat check) otherwise."""
        from driveflow.assistant import guardrails as gr
        from driveflow.assistant.core.llm import ToolCall
        from driveflow.assistant.core.policy import draft_ready

        st = self.state
        if not (self.guards.get("direct_proposal") and self.guards.get("auto_propose") and self.guards.get("proposal_template")):
            return False
        if st.mode != "configuration" or st.proposal is not None or getattr(self, "_turn_block", None):
            return False
        events = self.trace.events[getattr(self, "_turn_event_start", 0):]
        if not any(e["kind"] == "tool_result" and e.get("name") == "update_draft" and isinstance(e.get("result"), dict)
                   and e["result"].get("ok") for e in events):
            return False
        if self.state.draft.plant and self.state.draft.controller_type is None:
            filled = gr.fill_single_choice(st)
            if filled:
                self._res.cards.append({"tool": "filled", "title": "SPADE filled these values", "source": "configs/plant_catalog.yaml (single allowed value)", "lines": filled})
        if not draft_ready(st) or gr.unaccounted_values(getattr(self, "_turn_user_text", ""), st.draft):
            return False
        call = ToolCall(name="propose_experiments", arguments={}, id="spade-early-propose")
        result, failed = self._execute(call)
        if failed or not (isinstance(result, dict) and "draft_hash" in result):
            getattr(self, "_turn_calls", {}).pop((call.name, json.dumps(call.arguments, sort_keys=True, default=str)), None)
            return False
        self.messages.append({"role": "system" if self.guards.get("harness_v2") else "user",
                              "content": NOTE_PREFIX + "SPADE proposed the experiment from the draft (the card is shown); the user must confirm it before anything runs."})
        self.trace.add("postprocess", what="early_propose")
        return True

    def _proposal_pending(self) -> bool:
        """AI-N78: a proposal the user can confirm now (same hash as the draft). With the guard ``direct_proposal`` off this
        is always True, the sentence of v0.4.1."""
        if not self.guards.get("direct_proposal"):
            return True
        p = self.state.proposal
        return bool(p is not None and p.draft_hash == self.state.draft.hash())

    def _salvage_rejected_patch(self) -> list:
        """Round 2026-12-20 (guard ``direct_proposal``): a direct simulation request whose update_draft was rejected as a whole
        (one op failed, so the plant was lost too; ``Draft.patch`` is atomic by design) or that never set a plant.

        Only in configuration mode, with no current proposal. The plant comes from the rejected patch, or else from this
        turn's ``recommend_plant`` when it returned exactly one plant. Then each op of the rejected patch is sent again ALONE
        through the same checked ``update_draft`` tool (an op refused for itself is not sent again; any op that fails its
        evidence check is still refused); only the ops that pass are kept. Nothing is proposed or launched here."""
        from driveflow.assistant.core.llm import ToolCall

        st = self.state
        if st.mode != "configuration" or (st.proposal is not None and st.proposal.draft_hash == st.draft.hash()):
            return []
        events = self.trace.events[getattr(self, "_turn_event_start", 0):]
        rejected = [e for e in events if e["kind"] == "tool_result" and e.get("name") == "update_draft"
                    and isinstance(e.get("result"), dict) and e["result"].get("ok") is False]
        ops = []
        if rejected:
            raw = (rejected[-1].get("arguments") or {}).get("ops")
            own = {e.get("op"): str(e.get("error")) for e in rejected[-1]["result"].get("errors") or [] if isinstance(e, dict)}
            # an op refused for itself (no evidence, wrong unit) is not sent again; one refused only because the plant was
            # missing, or not refused at all (the patch failed for another op), is
            ops = ([o for i, o in enumerate(raw) if isinstance(o, dict) and (i not in own or "set the plant first" in own[i])]
                   if isinstance(raw, list) else [])
            # a load torque computed from the user's "N % load" is sent again as that percentage (update_draft's own reading)
            for i, o in enumerate(raw if isinstance(raw, list) else []):
                if isinstance(o, dict) and "gave the load as a percentage" in own.get(i, ""):
                    from driveflow.assistant import numbers as nb

                    pct = next((q.value for q in nb.extract_quantities(st.ledger.load_percent() or "") if q.unit == "%"), None)
                    if pct is not None:
                        ops.append({"op": "set", "field": o.get("field"), "value": pct, "unit": "%", "origin": "user"})
        plant_ops = [o for o in ops if o.get("op") == "set_plant"]
        if st.draft.plant is None and not plant_ops:
            recs = [e["result"] for e in events if e["kind"] == "tool_result" and e.get("name") == "recommend_plant"
                    and isinstance(e.get("result"), dict)]
            matches = recs[-1].get("matches") if recs else None
            if isinstance(matches, list) and len(matches) == 1 and isinstance(matches[0], dict) and matches[0].get("plant"):
                plant_ops = [{"op": "set_plant", "plant": matches[0]["plant"]}]
        if not ops and not plant_ops:
            return []
        applied = []
        for op in ([plant_ops[-1]] if st.draft.plant is None and plant_ops else []) + [o for o in ops if o.get("op") != "set_plant"]:
            if st.draft.plant is None and op.get("op") != "set_plant":
                break
            args = {"ops": [op]}
            # the same op may have been refused earlier in this turn only because the plant was missing: not a repeat now
            getattr(self, "_turn_calls", {}).pop(("update_draft", json.dumps(args, sort_keys=True, default=str)), None)
            result, failed = self._execute(ToolCall(name="update_draft", arguments=args, id="spade-salvage"))
            if not failed and isinstance(result, dict) and result.get("ok"):
                applied.extend(result.get("applied") or [])
        if applied:
            self.trace.add("postprocess", what="salvage_rejected_patch", applied=applied)
        return applied

    _PROVENANCE = re.compile(r"^(\S+) = .*the user did not write this quantity")

    def _provenance_rejected(self) -> list:
        """Round 2026-12-22 (bank E F8): fields whose value the model computed from the user's words and SPADE rejected in this
        turn (the user did not write that number), still without a value from the user. Only when the user's words hold a
        relative expression (direct._RELATIVE: "half", "80 %", "1.2 times"); a number the model invented is refused as before."""
        from driveflow.assistant import direct as _direct

        if not _direct._RELATIVE.search(getattr(self, "_turn_user_text", "") or ""):
            return []
        events = self.trace.events[getattr(self, "_turn_event_start", 0):]
        out: list = []
        for e in events:
            if e["kind"] == "tool_result" and e.get("name") == "update_draft" and isinstance(e.get("result"), dict):
                for err in e["result"].get("errors") or []:
                    m = self._PROVENANCE.match(str((err or {}).get("error", "")))
                    if m and m.group(1) not in out:
                        out.append(m.group(1))
        d = self.state.draft
        return [f for f in out if not (f in d.vary or getattr(d.base.get(f) or d.preset.get(f), "origin", None) in ("user", "derived"))]

    def _drop_offtopic_doc_cards(self, res: TurnResult, user_text: str) -> bool:
        """Round 2026-12-22 (bank E e42): search_docs cards that share no content word with the question are not shown
        (cards.relevant_doc_card). True when cards were shown and none is left."""
        from driveflow.assistant import cards as _cards

        docs = [c for c in res.cards if c.get("tool") == "search_docs" and c.get("lines")]
        off = [c for c in docs if not _cards.relevant_doc_card(c, user_text)]
        if not off:
            return False
        res.cards[:] = [c for c in res.cards if not any(c is o for o in off)]
        self.trace.add("postprocess", what="offtopic_doc_cards", removed=[c.get("title") for c in off])
        return len(off) == len(docs) and not any(c.get("tool") == "explain_spade" for c in res.cards)

    def _card_only_or(self, fallback: str, res: TurnResult, lang: str) -> str:
        """Round 2026-12-23 (bank G F8 pk08): a reply a filter emptied, with documentation cards shown, points to the cards in the
        user's language (as the empty final reply does), not the bilingual "could not produce an answer"."""
        from driveflow.assistant import answer

        if (self.guards.get("direct_proposal") and self.guards.get("spade_answer_cards")
                and any(c.get("tool") in ("search_docs", "explain_spade") and c.get("lines") for c in res.cards)):
            self.trace.add("postprocess", what="emptied_reply_cards")
            return answer.CARD_ONLY.get(lang, answer.CARD_ONLY["en"])
        return fallback

    def _invalid_user_values(self, text: str) -> list:
        """(field, "70 V") for each value the user gave that makes the draft invalid and that the reply does not name."""
        import re as _re

        try:
            invalid = self.state.draft.status().get("invalid") or []
        except Exception:  # noqa: BLE001 - the status is informative here; the turn's text stays as it is
            return []
        out = []
        for name, v in getattr(self.state.draft, "base", {}).items():
            if v.origin != "user" or not isinstance(v.value, (int, float)) or isinstance(v.value, bool):
                continue
            if not any(_re.search(rf"\b{_re.escape(name)}\b", str(e.get("error", ""))) for e in invalid):
                continue
            num = f"{v.value:g}"
            if _re.search(rf"(?<![\d.,]){_re.escape(num)}(?![\d])", text or ""):
                continue
            out.append((name, f"{num} {v.unit}".strip() if v.unit else num))
        return out

    def _proposed_this_turn(self) -> bool:
        events = self.trace.events[getattr(self, "_turn_event_start", 0):]
        return any(e["kind"] == "tool_result" and e.get("name") == "propose_experiments" and isinstance(e.get("result"), dict)
                   and "draft_hash" in e["result"] for e in events)

    @staticmethod
    def _unrecovered_code_error(events: list) -> bool:
        """AI-N74: a tool failed with a code error in this turn and the same tool did not succeed afterwards."""
        failed = set()
        for e in events:
            if e["kind"] == "tool_error" and e.get("code_error"):
                failed.add(e.get("name"))
            elif e["kind"] == "tool_result":
                failed.discard(e.get("name"))
        return bool(failed)

    def _harness_v2(self, res: TurnResult, user_text: str, lang: str) -> None:
        """AI-N30 item 3(b): guardrails.py, after the F1.9 post-processing."""
        from driveflow.assistant import guardrails as gr

        events = self.trace.events[getattr(self, "_turn_event_start", 0):]
        tool_events = [e for e in events if e["kind"] in ("tool_result", "tool_error", "tool_refused")]
        tool_events = [e if e["kind"] == "tool_result" else {"result": {"error": e.get("error") or e.get("reason")}} for e in tool_events]
        before = res.text
        res.text, n_code = gr.strip_code_errors(res.text, lang, self._unrecovered_code_error(events))
        if n_code or res.text != before:
            self.trace.add("postprocess", what="code_errors", raw=before, removed=n_code, shown=res.text)
        before = res.text
        res.text, n_reason = gr.strip_reasoning(res.text)
        if n_reason:
            self.trace.add("postprocess", what="strip_reasoning", raw=before, removed=n_reason, shown=res.text)
        if not any(e.get("what") in ("spade_answer", "offtopic_doc_cards_nodoc") for e in events if e["kind"] == "postprocess"):
            before = res.text
            res.text, new_cards, removed = gr.bound_capabilities(res.text, tool_events, lang)
            if removed:
                res.cards.extend(new_cards)
                self.trace.add("postprocess", what="bound_capabilities", raw=before, removed=removed, shown=res.text)
        if self.state.mode in ("configuration", "objective"):
            before = res.text
            res.text, n_cost = gr.strip_cost(res.text)
            if n_cost:
                self.trace.add("postprocess", what="strip_cost", raw=before, removed=n_cost, shown=res.text)
        if self.state.jobs:
            before = res.text
            res.text, n_job = gr.strip_job_state(res.text)
            if n_job:
                res.text = (res.text + " " if res.text else "") + gr.JOB_STATE_LEAD[lang]
                self.trace.add("postprocess", what="strip_job_state", raw=before, removed=n_job, shown=res.text)
        ns = gr.not_simulable(tool_events) if self.guards.get("not_simulable_text") else None
        block = getattr(self, "_turn_block", None)
        from_words = bool(block and block["kind"] == "not_simulable" and self.guards.get("not_simulable_text"))
        if from_words and not ns:
            ns = {k: block[k] for k in ("reason", "closest_substitutes")}
            tool_events = tool_events + [{"name": "recommend_plant", "result": {"not_simulable": ns}}]  # the card shows the reason
        if block and block["kind"] == "own_plant" and self.state.proposal is None and "?" not in res.text:
            before = res.text
            res.text = (res.text.rstrip() + "\n\n" if res.text.strip() else "") + gr.OWN_PLANT_TEXT[lang].format(x=block["plant_word"])
            self.trace.add("postprocess", what="own_plant", raw=before, shown=res.text)
        missing = getattr(self, "_unaccounted", [])
        if (not missing and self.guards.get("unused_values_end") and self.state.mode in ("configuration", "objective")
                and getattr(self, "_turn_user_text", "") and not self._proposed_this_turn() and not (block and block["kind"] == "not_simulable")):
            # AI-N55 v6 (Luciano 2026-12-08, F1.14 v5 u01): at the end of any configuration turn without a proposal, the user's
            # values that are not in the draft are named, not only after a refused proposal
            missing = gr.unaccounted_values(self._turn_user_text, self.state.draft)
            self._unaccounted = missing
        uv_tail = ""
        if missing and not self._proposed_this_turn() and not any(q.split()[0] in res.text for q in missing):
            before = res.text
            uv_tail = gr.USER_VALUES_TEXT[lang].format(vals=", ".join(missing), pl="n" if len(missing) > 1 else "")
            res.text = (res.text.rstrip() + "\n\n" if res.text.strip() else "") + uv_tail
            self.trace.add("postprocess", what="user_values", raw=before, missing=missing, shown=res.text)
        rejected = (self._provenance_rejected() if self.guards.get("user_values") and self.guards.get("direct_proposal")
                    and self.state.mode in ("configuration", "objective") and not self._proposed_this_turn() else [])
        if rejected:
            from driveflow.assistant import field_names as _fn

            phrase = gr.relative_phrase(getattr(self, "_turn_user_text", "") or user_text or "")
            if phrase and "?" not in res.text and "¿" not in res.text:  # the model's own question is kept
                before = res.text
                fields = ", ".join(_fn.label(f, lang, unit=True) for f in rejected)
                res.text = (res.text.rstrip() + "\n\n" if res.text.strip() else "") + gr.RELATIVE_ASK_TEXT[lang].format(phrase=phrase, fields=fields)
                self.trace.add("postprocess", what="relative_ask", raw=before, fields=rejected, shown=res.text)
        invalid = (self._invalid_user_values(res.text) if self.guards.get("user_values") and self.guards.get("direct_proposal")
                   and self.state.mode in ("configuration", "objective") and not self._proposed_this_turn() else [])
        if invalid:  # round 2026-12-23 (bank F u03/u08): the user's own value is named, not only SPADE's limit
            from driveflow.assistant import field_names as _fn

            before = res.text
            lead = " ".join(gr.INVALID_VALUE_TEXT[lang].format(val=v, field=_fn.label(f, lang, unit=False)) for f, v in invalid)
            res.text = lead + ("\n\n" + res.text.strip() if res.text.strip() else "")
            if "?" not in res.text:
                res.text += "\n\n" + gr.INVALID_VALUE_ASK[lang]
            self.trace.add("postprocess", what="invalid_user_value", raw=before, fields=[f for f, _ in invalid], shown=res.text)
        if block and block["kind"] == "ambiguous" and self.state.proposal is None:
            before = res.text
            res.text = gr.AMBIGUOUS_TEXT[lang].format(q=block["quantity"])
            self.trace.add("postprocess", what="ambiguous_basis", raw=before, shown=res.text)
        elif ns and self.guards.get("not_simulable_theory") and is_theory_question(user_text or "", bool(self.guards.get("theory_classification_v7"))):
            # AI-N55 v6 (Luciano 2026-12-08, F1.14 v5 t30): a theory turn is answered; one short line says what SPADE does not
            # simulate. The turn's kind comes from the user's text alone (is_theory_question: deterministic); a turn that asks to
            # simulate keeps the replacement below.
            from driveflow.assistant import tools as _tools

            name = _tools.not_simulable_name(user_text) or _tools.not_simulable_name(" ".join(
                str((e.get("arguments") or {}).get("description", "")) for e in events if e.get("name") == "recommend_plant"))
            if name:
                line = gr.NOT_SIMULABLE_LINE[lang].format(x=name[lang])
                if line not in res.text:
                    before = res.text
                    res.text = (res.text.rstrip() + "\n\n" if res.text.strip() else "") + line
                    self.trace.add("postprocess", what="not_simulable_theory_line", raw=before, shown=res.text)
        elif ns and (self.state.draft.plant is None or from_words) and self.state.proposal is None:
            before = res.text
            subs = "; ".join(f"{x['plant']} ({x['title']})" for x in ns.get("closest_substitutes", [])) or "-"
            res.text = gr.NOT_SIMULABLE_TEXT[lang].format(subs=subs)
            if not any(c.get("tool") == "limits" for c in res.cards):
                res.cards.append({"tool": "limits", "title": "What SPADE says about this request", "source": "tool results of this turn",
                                  "lines": gr._evidence_limits(tool_events)})
            self.trace.add("postprocess", what="not_simulable_text", raw=before, shown=res.text)
        res.cards[:] = gr.drop_search_cards_on_nodoc(res.cards)
        launched = any(e["kind"] == "tool_result" and e["name"] in ("run_experiments", "run_tuning") and isinstance(e.get("result"), dict) and "job_id" in e["result"]
                       for e in events)
        before = res.text
        res.text, removed = gr.bound_launch_claims(res.text, launched, bool(self.state.jobs), lang, self._proposal_pending())
        if removed:
            self.trace.add("postprocess", what="bound_launch_claims", raw=before, removed=removed, shown=res.text)
        filled = gr.fill_single_choice(self.state)
        if filled:
            res.cards.append({"tool": "filled", "title": "SPADE filled these values", "source": "configs/plant_catalog.yaml (single allowed value)", "lines": filled})
            self.trace.add("postprocess", what="fill_single_choice", lines=filled)
        card = gr.missing_card(self.state)
        if card:
            res.cards.append(card)
            tail = uv_tail if uv_tail and res.text.endswith(uv_tail) else ""  # AI-N55 v6: the values question does not hide this one
            head = res.text[:len(res.text) - len(tail)].rstrip() if tail else res.text
            if "?" not in head:
                head = (head + " " if head else "") + gr.ASK[lang]
                res.text = head + ("\n\n" + tail if tail else "")
            self.trace.add("postprocess", what="missing_card", fields=card["lines"])
        if not res.text.strip():
            res.text = gr.FALLBACK[lang]
        if self.state.mode == "question":
            have = {c["title"] for c in res.cards}
            for c in gr.plant_cards_for_question(user_text):
                if c["title"] not in have:
                    res.cards.append(c)
                    have.add(c["title"])
