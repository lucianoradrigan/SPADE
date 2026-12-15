"""Stage 3 of the pipeline engine: the executor, Python only (PLAN_V040 B4; ``docs/assistant/DESIGN_pipeline.md`` §1.4).

Every tool runs through ``Agent._execute``:
- the same policy (``check_call``: nothing launches without the user's confirmation of the proposed draft hash);
- the same request limits, user-value check, evidence ledger and cards as the agent.

The model never chooses a tool here. The output is ``Facts``: the only thing the writer may talk about.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from driveflow.assistant import numbers as nb, relative
from driveflow.assistant.pipeline import glossary

#: second round (F1.13 o03, o04): a request to tune or find gains for a controller goes to the agent's tuning loop
_TUNING = re.compile(r"\b(tun(e|es|ing)|sintoniz\w*|optimi[sz]\w*|find\s+(the\s+)?(\w+\s+){0,2}gains|encuentr\w*\s+(las\s+)?ganancias|"
                     r"ajust\w*\s+(el|la|los|las)\s+(pi|mpc|controlador|ganancias|lazo)\b[^.]*\b(para|so|que)\b|"
                     r"(gains|ganancias)\s+(for|para|del?)\b|\b(pso|bayesian|bayesiana|grid\s+search)\b)", re.I)


def is_tuning(text: str) -> bool:
    return bool(_TUNING.search(text or ""))

KINDS = ("proposal", "ask_values", "ask_plant", "blocked", "usage", "overview", "theory", "not_documented", "launched",
         "nothing_to_confirm", "conversation", "clarify", "impossible", "tuning")


@dataclass
class Facts:
    kind: str
    lang: str = "en"
    plant: str | None = None
    controller: str | None = None
    recorded: list = field(default_factory=list)  # {field, value, unit, origin}
    missing: list = field(default_factory=list)  # {field, unit, why}
    left_values: list = field(default_factory=list)  # {text, why}
    refused: list = field(default_factory=list)  # ledger / range refusals: {text, error}
    alternatives: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    numbers: list = field(default_factory=list)  # every number the writer may say
    fixed_text: str | None = None
    theory: dict | None = None  # a theory entry (B6)
    tool_calls: int = 0
    tools_used: list = field(default_factory=list)  # AI-N66: the tools that succeeded this turn (what the text may claim)
    extraction_llm_calls: int = 0

    def as_prompt(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, [], "") and k not in ("tool_calls", "tools_used", "extraction_llm_calls", "lang")}


def _numbers_of(*objs) -> list:
    out = []
    for o in objs:
        for m in re.finditer(r"-?\d+(?:[.,]\d+)?", str(o)):
            try:
                out.append(float(m.group(0).replace(",", ".")))
            except ValueError:
                pass
    return out


class Executor:
    def __init__(self, agent):
        self.a = agent
        self.n = 0
        self.used: list = []

    def call(self, name: str, **arguments) -> tuple[dict, bool]:
        from driveflow.assistant.core.llm import ToolCall

        self.n += 1
        result, failed = self.a._execute(ToolCall(name=name, arguments=arguments, id=f"pipeline-{self.n}"))
        if not failed and not (isinstance(result, dict) and (result.get("error") or result.get("ok") is False and not result.get("applied"))):
            self.used.append(name)
        return result, failed

    # ------------------------------------------------------------------------------------------------------------
    def run(self, route, text: str, lang: str, earlier: list) -> Facts:
        intent = route.intent
        fn = getattr(self, f"_{intent}", None) or self._clarify
        facts = fn(text, lang, earlier)
        facts.tool_calls = self.n
        facts.tools_used = list(self.used)
        return facts

    def _mode(self, mode: str) -> None:
        if self.a.state.mode != mode:
            self.call("set_mode", mode=mode)

    # --- configuration ------------------------------------------------------------------------------------------
    def _configure(self, text: str, lang: str, earlier: list) -> Facts:
        from driveflow.assistant import tools
        from driveflow.assistant.core.policy import draft_ready
        from driveflow.assistant.pipeline import extractor, router

        st = self.a.state
        if is_tuning(text) or st.mode == "objective":
            return Facts("tuning", lang)  # tuning keeps the agent's loop in this version (DESIGN §1.4)
        block = getattr(self.a, "_turn_block", None)
        self._mode("configuration")
        plants = router._plant_matches(text)
        plant = plants[-1] if plants else st.draft.plant
        if block and block.get("kind") == "not_simulable":
            if tools.not_simulable_in(re.sub(r"\bdefaults?\b", "", text, flags=re.I)):
                return self._not_simulable(text, lang, earlier)
            # second round (pen016): the agent's turn block matched "fault" inside "defaults"; not a fault request
            self.a._turn_block = block = None
        if plant is None:
            rec, _ = self.call("recommend_plant", description=text)
            return Facts("ask_plant", lang, alternatives=[m.get("plant") for m in rec.get("matches", [])] or
                         [p.get("plant") for p in rec.get("plants", [])])
        described, failed = self.call("describe_plant", plant=plant)
        if failed:
            return Facts("clarify", lang)
        ratings = self._ratings(plant)
        ex = extractor.extract(text, plant, described, getattr(self.a, "_pipeline_client", None), self.a.seed, ratings=ratings)
        ops = []
        if st.draft.plant != plant:
            ops.append({"op": "set_plant", "plant": plant})
        ctrls = described.get("controllers") or []
        controller = ex.controller or (ctrls[0] if len(ctrls) == 1 else None)
        if controller and (st.draft.plant != plant or self._controller() != controller):
            ops.append({"op": "set_controller", "controller_type": controller})
        ops += [({"op": "vary", "field": v["field"], "values": v["values"], "unit": v["unit"], "origin": "user"} if "values" in v else
                 {"op": "set", "field": v["field"], "value": v["value"], "unit": v["unit"], "origin": "user"}) for v in ex.values]
        # second round (F1.13 m03): a relative phrase of an earlier turn left for want of a rating is resolved once the
        # user has given the rating (Ledger.relative_of_rated still checks it against the user's own words)
        if any(v["field"].startswith("dc_nominal_overrides.") for v in ex.values) and earlier:
            new_ratings = {**{k: v for k, v in ratings.items() if k in ("omega", "torque")},
                           **{v["field"].split(".")[1]: nb.to_si(v["value"], v["unit"], "rad/s" if v["field"].endswith("omega") else "N*m")
                              for v in ex.values if v["field"].startswith("dc_nominal_overrides.")}}
            taken = set(st.draft.base) | {v["field"] for v in ex.values}
            for old_text in earlier:
                done, _left = relative.resolve(old_text, {**described, "stock_motor": {"nominal_values": new_ratings, "limits": {}}}, taken=taken,
                                              load_percent=any(v["field"] == "dc_nominal_overrides.torque" for v in ex.values))
                for d in done:
                    taken.add(d.field)
                    ops.append({"op": "set", "field": d.field, "value": d.value, "unit": d.unit, "origin": "user"})
        refused = []
        if ops:
            result, _failed = self.call("update_draft", ops=ops)
            for e in (result.get("errors") or []) if isinstance(result, dict) else []:
                op = e.get("op")
                op = ops[op] if isinstance(op, int) and 0 <= op < len(ops) else (op if isinstance(op, dict) else {})
                refused.append({"text": str(op.get("field") or op.get("op")), "error": str(e.get("error"))[:240]})
            if isinstance(result, dict) and result.get("error"):
                refused.append({"text": "update_draft", "error": str(result["error"])[:240]})
        facts = self._draft_facts("ask_values", lang, plant)
        facts.left_values, facts.refused, facts.extraction_llm_calls = list(ex.left), refused, ex.llm_calls
        missing_ctrl = len(ctrls) > 1 and not ex.controller and not self._controller_given()
        if missing_ctrl:
            facts.missing.append({"field": "controller_type", "unit": None, "why": "choose one of " + ", ".join(ctrls)})
        if block and block.get("kind") in ("ambiguous", "own_plant"):
            facts.kind = "blocked"
            facts.fixed_text = self._block_text(block, lang)
            return facts
        if ex.ambiguities:
            facts.kind = "blocked"
            from driveflow.assistant import guardrails as gr

            facts.fixed_text = gr.AMBIGUOUS_TEXT[lang].format(q=ex.ambiguities[0]["quantity"])
            return facts
        if refused and any(_out_of_range(r["error"]) for r in refused):
            facts.kind = "impossible"
            return facts
        if ex.left or refused or missing_ctrl or not draft_ready(st):
            return facts
        return self._propose_now(lang, facts)

    def _ratings(self, plant: str) -> dict:
        """The motor's ratings for relative values: the draft's (the user's nominal overrides or the stock motor's), and
        whether the user's own motor is set (then the stock rating does not apply)."""
        d = self.a.state.draft
        if d.plant != plant:
            return {}
        own = any(p.startswith("motor_parameter_overrides.") for p in d.preset)
        out = {"own_motor": own, "user_torque_rating": "dc_nominal_overrides.torque" in d.preset}
        for key, fn in (("omega", d.rated_speed), ("torque", d.rated_torque)):
            try:
                r = fn()
            except Exception:  # noqa: BLE001
                r = None
            if r is not None:
                out[key] = r[0]
        return out

    _change_value = _configure

    def _impossible(self, text: str, lang: str, earlier: list) -> Facts:
        facts = self._configure(text, lang, earlier)
        if facts.kind in ("proposal",):
            return facts  # the plant took it after all: no reason to refuse
        if facts.kind not in ("blocked", "ask_plant", "tuning"):
            facts.kind = "impossible"
        return facts

    def _propose(self, text: str, lang: str, earlier: list) -> Facts:
        from driveflow.assistant.core.policy import draft_ready

        if not self.a.state.draft.plant:
            return self._configure(text, lang, earlier)
        facts = self._draft_facts("ask_values", lang, self.a.state.draft.plant)
        if not draft_ready(self.a.state):
            return facts
        return self._propose_now(lang, facts)

    def _propose_now(self, lang: str, facts: Facts) -> Facts:
        from driveflow.assistant.core.loop import FIXED_TEXT

        result, failed = self.call("propose_experiments")
        if failed or not (isinstance(result, dict) and "draft_hash" in result):
            facts.refused.append({"text": "propose_experiments", "error": str(result.get("error") if isinstance(result, dict) else result)[:300]})
            return facts
        facts.kind = "proposal"
        facts.fixed_text = FIXED_TEXT["proposal"][lang]
        facts.numbers += _numbers_of(result)
        return facts

    def _confirm(self, text: str, lang: str, earlier: list) -> Facts:
        from driveflow.assistant.core.loop import FIXED_TEXT
        from driveflow.assistant.core.policy import LAUNCH_TOOLS

        st = self.a.state
        tool = LAUNCH_TOOLS.get(st.mode)
        if st.proposal is None or st.confirmation is None or tool is None:
            return Facts("nothing_to_confirm", lang)
        result, failed = self.call(tool)  # check_call refuses unless the confirmation matches the proposed draft hash
        if failed:
            return Facts("nothing_to_confirm", lang, refused=[{"text": tool, "error": str(result.get("error"))[:300]}])
        return Facts("launched", lang, fixed_text=FIXED_TEXT["launch"][lang], numbers=_numbers_of(result))

    # --- questions ----------------------------------------------------------------------------------------------
    def _spade_usage(self, text: str, lang: str, earlier: list) -> Facts:
        return self._search(text, lang)

    def _not_documented(self, text: str, lang: str, earlier: list, first=None) -> Facts:
        return self._search(text, lang)

    def _search(self, text: str, lang: str) -> Facts:
        """search_docs with the user's text, then its content words, then the glossary's mapping (glossary.py); the first
        query with hits gives the sources. No hits for any query: not documented."""
        self._mode("question")
        for query in glossary.queries(text):
            result, _ = self.call("search_docs", query=query)
            hits = (result or {}).get("hits") or [] if isinstance(result, dict) else []
            if hits:
                return Facts("usage", lang, sources=[h.get("source") or h.get("path") for h in hits[:3]], numbers=_numbers_of(hits[:3]))
        return Facts("not_documented", lang)

    def _overview(self, text: str, lang: str, earlier: list) -> Facts:
        self._mode("question")
        result, _ = self.call("explain_spade", topic="SPADE")
        return Facts("overview", lang, sources=[str(result.get("source", "README.md"))] if isinstance(result, dict) else [],
                     numbers=_numbers_of(result))

    def _theory(self, text: str, lang: str, earlier: list) -> Facts:
        from driveflow.assistant.pipeline import glossary, theory

        self._mode("question")
        entry = theory.lookup(text)
        return Facts("theory", lang, theory=entry, sources=list(entry.get("sources", [])) if entry else [],
                     numbers=_numbers_of(entry.get(lang, "")) if entry else [])

    def _not_simulable(self, text: str, lang: str, earlier: list) -> Facts:
        from driveflow.assistant import guardrails as gr, tools

        rec, _ = self.call("recommend_plant", description=text)
        ns = (rec or {}).get("not_simulable") or tools.not_simulable_in(text) or {}
        subs = [s["plant"] for s in ns.get("closest_substitutes", [])]
        if not subs:  # outside SPADE's scope beyond the catalog's list (thermal, batteries...): name every plant
            subs = [p for p in tools.ASSISTANT_PLANTS]
        names = ", ".join(subs)
        return Facts("blocked", lang, alternatives=subs, fixed_text=gr.NOT_SIMULABLE_TEXT[lang].format(subs=names))

    def _conversation(self, text: str, lang: str, earlier: list) -> Facts:
        return Facts("conversation", lang)

    def _clarify(self, text: str, lang: str, earlier: list) -> Facts:
        return Facts("clarify", lang)

    # --- helpers ------------------------------------------------------------------------------------------------
    def _controller(self) -> str | None:
        return getattr(self.a.state.draft, "controller_type", None)

    def _controller_given(self) -> bool:
        """A controller set explicitly in this conversation (not the field's default)."""
        return self._controller() is not None

    def _draft_facts(self, kind: str, lang: str, plant: str | None) -> Facts:
        st = self.a.state
        recorded = [{"field": k, "value": v.value, "unit": v.unit, "origin": v.origin} for k, v in st.draft.base.items()]
        facts = Facts(kind, lang, plant=plant, controller=self._controller(), recorded=recorded)
        try:
            status = st.draft.status()
        except Exception:  # noqa: BLE001
            status = {}
        facts.missing = [{"field": m["field"], "unit": m.get("unit"), "why": "required"} for m in status.get("missing_required", [])]
        facts.numbers = _numbers_of([r["value"] for r in recorded])
        return facts

    @staticmethod
    def _block_text(block: dict, lang: str) -> str:
        from driveflow.assistant import guardrails as gr

        if block["kind"] == "ambiguous":
            return gr.AMBIGUOUS_TEXT[lang].format(q=block["quantity"])
        return gr.OWN_PLANT_TEXT[lang].format(x=block["plant_word"])


def _out_of_range(error: str) -> bool:
    return bool(re.search(r"out of range|outside|above the motor|beyond|must be (>|<|greater|less|positive)|not in \[|exceeds|limit", error, re.I))
