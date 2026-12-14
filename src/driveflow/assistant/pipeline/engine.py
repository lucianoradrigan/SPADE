"""The pipeline engine: ``PipelineAgent`` (PLAN_V040 block B; ``docs/assistant/DESIGN_pipeline.md``).

``PipelineAgent`` is an ``Agent``:
- the same ``user_turn``: language, request limits, confirmation from the interface only, events;
- the same tools, policy, ledger, cards and safety texts.

Only ``_run`` changes: route → extract → execute (Python) → write. The model never chooses a tool. A tuning request
keeps the agent's tool loop in this version (declared in the design).
"""

from __future__ import annotations

from driveflow.assistant.core.loop import Agent, TurnResult


class PipelineAgent(Agent):
    engine = "pipeline"

    def user_turn(self, text: str, *, confirmed_how: str | None = None) -> TurnResult:
        self._confirmed_how = confirmed_how
        try:
            return super().user_turn(text, confirmed_how=confirmed_how)
        finally:
            self._confirmed_how = None

    def _run(self) -> TurnResult:
        from driveflow.assistant import events as ev
        from driveflow.assistant.pipeline import executor, router, writer
        from driveflow.assistant.core.loop import NOTE_PREFIX

        res = TurnResult(text="")
        self._turn_event_start = len(self.trace.events)
        self._turn_calls, self._turn_counts, self._turn_searches = {}, {}, []
        self._draft_failures = 0
        self._res = res
        users = [m["content"] for m in self.messages if m["role"] == "user" and not m["content"].startswith(NOTE_PREFIX)]
        text, earlier = (users[-1] if users else ""), users[:-1]
        lang = getattr(self, "lang", None) or "en"
        st = self.state
        ctx = router.Context(earlier=earlier, has_draft=bool(st.draft.plant), has_proposal=st.proposal is not None,
                             confirmed_how=getattr(self, "_confirmed_how", None))
        self._pipeline_client = self.client
        self._emit(ev.LlmCall(phase="start"))
        route = router.route(text, ctx, self.client, self.seed)
        self.trace.add("pipeline_route", intent=route.intent, confidence=route.confidence, by=route.by, llm_calls=route.llm_calls,
                       latency_s=round(route.latency_s, 4))
        facts = executor.Executor(self).run(route, text, lang, earlier)
        if facts.kind == "tuning":
            self.trace.add("pipeline_handoff", to="agent", why="tuning keeps the agent's loop")
            return super()._run()
        written = writer.write(self, facts, text, res.cards)
        self._emit(ev.LlmCall(phase="end", tokens=0))
        res.model_calls = route.llm_calls + facts.extraction_llm_calls + written.calls
        res.tool_calls = facts.tool_calls
        res.text = written.text
        if facts.kind == "proposal" and self.guards.get("defining_values_text"):
            from driveflow.assistant import defining

            got = defining.sentence_and_card(st.draft, lang)
            if got:
                res.text = res.text.rstrip() + "\n\n" + got[0]
                res.cards.append(got[1])
        self.trace.add("pipeline_facts", facts_kind=facts.kind, facts=facts.as_prompt())
        self.trace.add("pipeline_write", by=written.by, failed_guards=written.failed_guards, text=res.text)
        self.messages.append({"role": "assistant", "content": res.text})
        self._plant_cards(res)
        return res


def build(client, tools: list, **kwargs) -> PipelineAgent:
    return PipelineAgent(client, tools, **kwargs)
