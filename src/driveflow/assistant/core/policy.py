"""Which tools the model sees, and what each tool needs before it runs (task F1.3).

Two rules live here, both in Python and neither decided by the model:

1. **Tools by state (C2).** The model only sees the tools that make sense now, by mode
   (``undetermined``, ``configuration``, ``objective``, ``question``) and by the state of the
   session: ``run_experiments`` is visible only when the draft is ready AND a launch was proposed;
   the objective-mode tools only in objective mode; ``explain_spade`` and ``search_docs`` always.
   Changing mode is a tool (``set_mode``), never an assumption of the model.
2. **Confirmation.** ``run_experiments`` / ``run_tuning`` need a confirmation mark whose
   ``message_seq`` is the LAST user message and whose draft hash equals both the proposal's and the
   current draft's. The mark is set only by the interface layer (CLI / page) through
   ``SessionState.confirm`` -- there is no tool for it.

Demo fixes (Luciano, 2026-11-08): ``summarize_results`` / ``check_requirements`` are visible only when
a job of their kind is in a TERMINAL state (``jobs.schemas.TERMINAL``), as last read from the job
service (``tools.refresh_jobs``, called by the loop before every model call). While a job runs the
model sees ``get_job_status`` only, so it cannot ask for results early.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from driveflow.assistant.draft import Draft, Ledger

MODES = ("undetermined", "configuration", "objective", "question")
ALWAYS = ("set_mode", "explain_spade", "search_docs")
#: mode -> tools visible in that mode regardless of the draft's state (besides ALWAYS).
BY_MODE = {
    # search_code (2026-12-07): questions on SPADE's implementation and code-change requests; not in the simulation modes
    "undetermined": ("recommend_plant", "describe_plant", "search_code"),
    "question": ("search_code",),
    "configuration": ("recommend_plant", "describe_plant", "suggest_value", "update_draft", "validate_draft", "estimate_cost"),
    "objective": ("recommend_plant", "describe_plant", "suggest_value", "update_draft", "describe_tunable", "update_objective", "validate_draft"),
}
#: objective-mode tools hidden until the draft has a plant when SessionState.objective_needs_plant (F1.1 round 2)
NEEDS_PLANT = ("update_objective",)
LAUNCH_TOOLS = {"configuration": "run_experiments", "objective": "run_tuning"}
PROPOSE_TOOLS = {"configuration": "propose_experiments", "objective": "propose_tuning"}
NEEDS_CONFIRMATION = ("run_experiments", "run_tuning")
#: jobs.schemas.TERMINAL as strings (kept here so the policy needs no job service)
TERMINAL_JOB_STATES = ("completed", "partially_completed", "failed", "cancelled")
#: result tool -> the job kind it reads
RESULT_TOOL_KIND = {"summarize_results": "scenario_sweep", "check_requirements": "controller_tuning"}


@dataclass
class Proposal:
    tool: str  # the launch tool this proposal is for
    draft_hash: str
    after_message_seq: int  # the user's answer must come after this message


@dataclass
class Confirmation:
    message_seq: int
    draft_hash: str
    how: str  # "button" or "typed: <text>"
    #: C2 (decision of 2026-12-03): what the launched run records about this confirmation, when it came from the GUI
    #: ticket of an MCP client without elicitation ({"via": "confirmed via GUI ticket", "confirmed_at_utc", "draft_hash"}).
    record: dict | None = None


@dataclass
class SessionState:
    draft: Draft = field(default_factory=Draft)
    ledger: Ledger = field(default_factory=Ledger)
    mode: str = "undetermined"
    proposal: Proposal | None = None
    confirmation: Confirmation | None = None
    jobs: list = field(default_factory=list)  # [{"job_id", "kind", "status", "run_id"?}]
    last_user_seq: int = 0
    seq: int = 0  # every message of the conversation gets the next number
    objective_needs_plant: bool = False  # set by the Agent from its guards (F1.1 round 2)
    #: C7 (2026-12-02): "cloud: <provider>/<model>" when a cloud model plans the session; None for the local model.
    planner: str | None = None

    def next_seq(self) -> int:
        self.seq += 1
        return self.seq

    # --- interface layer only ----------------------------------------------------------------
    def confirm(self, message_seq: int, how: str, record: dict | None = None) -> bool:
        """Set by the CLI / page when the user pressed Run or answered yes right after a proposal.
        Returns False (and sets nothing) when there is no proposal to confirm."""
        if self.proposal is None or message_seq <= self.proposal.after_message_seq or message_seq != self.last_user_seq:
            return False
        self.confirmation = Confirmation(message_seq=message_seq, draft_hash=self.proposal.draft_hash, how=how, record=record)
        return True

    def propose(self, mode: str) -> Proposal:
        """Called by the propose_* tools: freezes the draft hash the user will confirm."""
        self.proposal = Proposal(tool=LAUNCH_TOOLS[mode], draft_hash=self.draft.hash(), after_message_seq=self.seq)
        self.confirmation = None
        return self.proposal


def draft_ready(state: SessionState) -> bool:
    try:
        return bool(state.draft.status()["ready"])
    except Exception:  # noqa: BLE001 -- a broken draft is simply not ready
        return False


def visible_tools(state: SessionState) -> list[str]:
    """Names of the tools the model may see in this state (order: always, mode, state)."""
    names = list(ALWAYS) + list(BY_MODE[state.mode])
    if state.objective_needs_plant and not state.draft.plant:
        names = [n for n in names if n not in NEEDS_PLANT]
    if state.mode in LAUNCH_TOOLS:
        ready = draft_ready(state) if state.mode == "configuration" else (draft_ready(state) and bool((state.draft.objective or {}).get("complete")))
        if ready:
            names.append(PROPOSE_TOOLS[state.mode])
            p = state.proposal
            if p is not None and p.tool == LAUNCH_TOOLS[state.mode] and p.draft_hash == state.draft.hash():
                names.append(LAUNCH_TOOLS[state.mode])
    if state.jobs:
        names.append("get_job_status")
        for tool, kind in RESULT_TOOL_KIND.items():
            if any(j.get("kind") == kind and j.get("status") in TERMINAL_JOB_STATES for j in state.jobs):
                names.append(tool)
    return list(dict.fromkeys(names))


def jobs_running(state: SessionState) -> bool:
    return any(j.get("status") not in TERMINAL_JOB_STATES for j in state.jobs)


def check_call(state: SessionState, tool: str) -> str | None:
    """Why this tool may not run now (None = it may). Applies to every call the model makes."""
    if tool not in visible_tools(state):
        kind = RESULT_TOOL_KIND.get(tool)
        pending = [j for j in state.jobs if j.get("kind") == kind and j.get("status") not in TERMINAL_JOB_STATES] if kind else []
        if pending:
            return (f"the job {pending[-1]['job_id']} has not finished (state {pending[-1].get('status')}); its results are not available yet. "
                    "Tell the user it is running; check get_job_status later")
        return f"tool {tool!r} is not available now (mode {state.mode}); available: {visible_tools(state)}"
    if tool in NEEDS_CONFIRMATION:
        c, p = state.confirmation, state.proposal
        if p is None:
            return "nothing was proposed: call the propose tool, show the plan and wait for the user's yes"
        if c is None:
            return "the user has not confirmed this proposal; wait for their answer (the interface records it)"
        if c.message_seq != state.last_user_seq:
            return "the confirmation is not in the user's latest message; ask again"
        if not (c.draft_hash == p.draft_hash == state.draft.hash()):
            return "the draft changed after the user confirmed; propose again"
    return None


#: Short answers the interface reads as "yes" right after a proposal. Anything longer or different
#: is a normal message (the model then asks again); the Run button is the unambiguous path.
AFFIRMATIVE = ("si", "sí", "s", "yes", "y", "ok", "dale", "confirmo", "adelante", "go", "/run", "sí, lánzalo", "si, lanzalo", "yes, run it")


def is_affirmative(text: str) -> bool:
    """Interface helper (CLI / page), not a tool: is this message a bare yes?"""
    return text.strip().lower().rstrip(".!") in AFFIRMATIVE
