"""Assistant page (tasks F1.10 + FE-4): chat with SPADE's local assistant.

Layout (ESPEC_FRONTEND, ADENDA FE-4): the avatar column, the chat column and the draft panel with
**Run**. On narrow screens the columns stack and a compact avatar shows in the header (CSS).

- The loop is called with ``on_event``; every event repaints the avatar in an ``st.empty()``:
  ``thinking`` is painted before the model call.
- The answer is shown word by word and the avatar's ``beat`` advances every few words (the model's
  reply arrives whole from Ollama; the streaming is visual only).
- Job progress refreshes in an ``st.fragment(run_every="2s")``. When a job changes state (the
  worker button, or a worker elsewhere), ``Agent.job_updates`` updates the avatar and, for a job that
  ended, adds the assistant's fixed message with the results card to the chat (demo fixes, 2026-11-08).
- What the user reads: the assistant's sentence, the CARDS (SPADE data verbatim with its source) and
  the draft panel (each value with its origin chip).
- The confirmation is set by THIS layer only: the Run button, or a yes typed right after a proposal.
- Ollama down or no model: state ``unavailable`` with how to start it; the page keeps working.

Fixed texts: the first message, and "All results are SIMULATED." in the footer.
"""

from __future__ import annotations

import time

import streamlit as st

from driveflow.assistant import answer, gui_confirm, hardware
from driveflow.assistant.cli import FIRST_MESSAGE, build_agent, unavailable_message
from driveflow.assistant.core import llm
from driveflow.assistant.core.policy import is_affirmative
from driveflow.viz.adapters.assistant_adapter import avatar_state
from driveflow.viz.components.radrigan_avatar import chat_head_image, radrigan_avatar

FOOTER = "All results are SIMULATED."
#: AI-N38 (2026-11-15): a fixed card when the draft tool refused a frozen v1 DC plant in this turn. The model's reply did
#: not always say why the plant changed; this card always does. Text written here, not by the model.
V1_REFUSED_MARK = "frozen GEM-faithful plant"
V1_REFUSED_CARD = {
    "title": "Plant v1 not used: the v2 plant is simulated instead",
    "source": "decision E3 (2026-11-08); finding S-21 (docs/SIMULATION_STABILITY_REPORT.md)",
    "lines": ["dc_perm_ex_v1 and dc_pmg132_v1 are the frozen GEM-faithful plants. Their one-quadrant converter has the S-21 artifact:",
              "when braking with a light load it applies the full supply and the speed rises instead of coasting.",
              "They are kept only to reproduce earlier results, so the assistant does not simulate them.",
              "It uses the v2 plant of the same motor (dc_perm_ex_v2 / dc_pmg132_v2), whose converter models discontinuous conduction.",
              "To run a v1 plant, use the DC Motor page: Parameters → Advanced: plant, load, supply, limits → Plant mode."],
}
WORDS_PER_BEAT = 4
STREAM_DELAY_S = 0.02
#: FE polish (2026-11-12, ESPEC §1.3): "thinking" stays on screen at least this long, so a fast reply does not flicker.
MIN_THINKING_S = 0.4
#: FE polish (2026-11-12): the draft panel's origin chips get a colour; the text stays, so colour is never the only signal.
#: Light background + dark text (contrast > 7:1 in both themes, the chip carries its own background).
ORIGIN_STYLE = {"USER": ("#dbeafe", "#1e3a8a"), "DERIVED": ("#ede9fe", "#4c1d95"), "SUGGESTED": ("#fef3c7", "#78350f"),
                "DEFAULT": ("#e5e7eb", "#111827"), "ASSUMED": ("#fee2e2", "#7f1d1d"), "DATASHEET": ("#dcfce7", "#14532d")}
ORIGIN_LEGEND = ("Origin: USER = you gave it · DERIVED = computed from your values · SUGGESTED = proposed by the assistant · "
                 "DEFAULT = SPADE's default · ASSUMED = an assumption to verify · DATASHEET = read from a document")
#: Tests replace this with a factory returning a ReplayClient; None = the configured OllamaClient.
CLIENT_FACTORY = None
NARROW_CSS = """
<style>
.st-key-assistant_header_avatar {display: none;}
@media (max-width: 900px) {
  .st-key-assistant_header_avatar {display: block;}
  .st-key-assistant_side_avatar {display: none;}
}
</style>
"""


def _config() -> dict:
    from driveflow.assistant.config import load_config

    return load_config()


def _session():
    ss = st.session_state
    if "assistant_agent" not in ss:
        ss.assistant_events = []
        ss.assistant_history = []  # [{"role", "text", "cards"}]
        ss.assistant_unavailable = None
        client = CLIENT_FACTORY() if CLIENT_FACTORY else None
        ss.assistant_agent = build_agent(client=client, config=_config(), on_event=ss.assistant_events.append)
        if isinstance(ss.assistant_agent.client, llm.OllamaClient):
            try:
                ss.assistant_agent.client.check()
                ss.assistant_agent.client.refresh_placement()  # A1: GPU / CPU as Ollama reports it (unknown until loaded)
            except (llm.RuntimeUnavailable, llm.ModelNotAvailable) as exc:
                ss.assistant_unavailable = unavailable_message(exc, _config())
    return ss.assistant_agent


def placement_notice(client) -> tuple[str | None, str | None]:
    """Round 2026-12-02, A1 (D1, D2): (warning, caption) about where the model runs, from what the client last read
    in Ollama's GET /api/ps. The warning is shown for CPU (D2's text, with the measured time) and partial placement."""
    info = getattr(client, "placement", None)
    if not isinstance(info, dict) or not isinstance(client, llm.OllamaClient):
        return None, None
    caption = f"Model on: {hardware.placement_label(info)} · timeout per model call {client.call_timeout():.0f} s"
    if info.get("placement") == "unknown":
        caption += " (known after the first question)" if "not loaded" in str(info.get("reason")) else f" ({info.get('reason')})"
    return hardware.warning_for(info), caption


def _avatar(placeholder, compact=False, beat=0, speaking=False, key="assistant_avatar"):
    ss = st.session_state
    if ss.get("assistant_unavailable"):
        state, label, progress = "unavailable", "Assistant unavailable", None
    else:
        state, label, progress = avatar_state(ss.get("assistant_events", []))
    # A placeholder repainted during one run needs a new element key each time.
    n = ss.get("_assistant_avatar_paints", 0) + 1
    ss["_assistant_avatar_paints"] = n
    with placeholder.container():
        radrigan_avatar(state, label=label, progress=progress, compact=compact, beat=beat, speaking=speaking, key=f"{key}_{n}")


def _render_cards(cards: list) -> None:
    for c in cards:
        with st.container(border=True):
            st.markdown(f"**{c['title']}**")
            st.caption(f"Source: {c['source']}")
            for ln in c.get("lines", []):
                if ln:
                    st.text(ln)  # verbatim: never interpreted as markdown


def _answered_in(wall_s: float) -> str:
    """FE polish (2026-11-12): the visible response time of a turn (model and tools, not the visual streaming)."""
    return f"Answered in {wall_s:.1f} s · local model"


def _head():
    """R3 (A3): the avatar's head for the assistant's chat bubbles, computed once per session (None: default icon)."""
    if "_assistant_head" not in st.session_state:
        try:
            st.session_state["_assistant_head"] = chat_head_image()
        except Exception:  # noqa: BLE001 -- a missing or unreadable layer must never break the page
            st.session_state["_assistant_head"] = None
    return st.session_state["_assistant_head"]


def _render_message(m: dict) -> None:
    with st.chat_message(m["role"], avatar=_head() if m["role"] == "assistant" else None):
        if m["text"]:
            st.markdown(m["text"])
        if m.get("cards"):
            _render_cards(m["cards"])
        if m.get("wall_s") is not None:
            st.caption(_answered_in(m["wall_s"]))


def v1_refused_in(events: list) -> bool:
    """AI-N38: True if a tool refused a frozen v1 plant among these trace events: a failed tool call (tool_error), or
    update_draft reporting the op as an error in its result (tool_result, result.errors)."""
    for e in events:
        if e.get("kind") == "tool_error" and V1_REFUSED_MARK in str(e.get("error", "")):
            return True
        result = e.get("result") if e.get("kind") == "tool_result" else None
        if isinstance(result, dict) and any(V1_REFUSED_MARK in str(x.get("error", "")) for x in result.get("errors") or [] if isinstance(x, dict)):
            return True
    return False


def _paint_all(slots, **kw) -> None:
    """R3 (2026-11-15): repaint every avatar of the page (the side one and the compact header one used on narrow
    screens). Before, only the side avatar followed a turn; on a phone the visible header avatar stayed 'idle'."""
    for slot, base in slots:
        _avatar(slot, **{**base, **kw})


def _turn(agent, text: str, how: str | None, avatar_slot) -> None:
    ss = st.session_state
    n_trace = len(agent.trace.events)
    ss.assistant_history.append({"role": "user", "text": text, "cards": []})
    _render_message(ss.assistant_history[-1])
    agent.on_event = lambda e: (ss.assistant_events.append(e), _paint_all(avatar_slot))
    t0 = time.monotonic()
    try:
        res = agent.user_turn(text, confirmed_how=how)
        wall_s = time.monotonic() - t0
        if wall_s < MIN_THINKING_S:  # keep "thinking" visible at least MIN_THINKING_S (no flicker on fast replies)
            time.sleep(MIN_THINKING_S - wall_s)
    except (llm.RuntimeUnavailable, llm.ModelNotAvailable) as exc:
        ss.assistant_unavailable = unavailable_message(exc, _config())
        ss.assistant_history.append({"role": "assistant", "text": ss.assistant_unavailable, "cards": []})
        _paint_all(avatar_slot)
        return
    finally:
        agent.on_event = ss.assistant_events.append
    ss.assistant_unavailable = None
    cards = list(res.cards) + ([V1_REFUSED_CARD] if v1_refused_in(agent.trace.events[n_trace:]) else [])
    with st.chat_message("assistant", avatar=_head()):
        box = st.empty()
        words, shown = res.text.split(), []
        for i, w in enumerate(words):
            shown.append(w)
            box.markdown(" ".join(shown))
            if i % WORDS_PER_BEAT == 0:
                _paint_all(avatar_slot, beat=i // WORDS_PER_BEAT + 1, speaking=True)
            time.sleep(STREAM_DELAY_S)
        if cards:
            _render_cards(cards)
        st.caption(_answered_in(wall_s))
    ss.assistant_history.append({"role": "assistant", "text": res.text, "cards": cards, "wall_s": wall_s})
    _paint_all(avatar_slot)


def _apply_job_updates(agent) -> bool:
    """Read the jobs; add the assistant's message for every job that ended. True if anything changed
    (the avatar or the chat must be repainted)."""
    ss = st.session_state
    before = len(ss.get("assistant_events", []))
    for u in agent.job_updates():
        ss.assistant_history.append({"role": "assistant", "text": u["text"], "cards": u["cards"]})
    return len(ss.get("assistant_events", [])) != before


@st.fragment(run_every="2s")
def _jobs_panel() -> None:
    agent = st.session_state.get("assistant_agent")
    if agent is None or not agent.state.jobs:
        return
    if _apply_job_updates(agent):
        st.rerun()
    from driveflow.jobs.service import JobService

    svc = JobService()
    for j in agent.state.jobs:
        try:
            job = svc.get(j["job_id"])
        except Exception as exc:  # noqa: BLE001 -- the panel must not break the page
            st.caption(f"{j['job_id']}: {exc}")
            continue
        total = job.progress_total or 1
        st.progress(min(1.0, (job.progress_done or 0) / total), text=f"{j['job_id']} · {job.state.value} · {job.progress_done or 0}/{job.progress_total or '?'}")
    try:  # a link only exists inside the app's navigation; the view rendered alone (tests, demo) gets a caption
        st.page_link("pages/experiment_runs.py", label="Open Experiment Runs", icon=":material/open_in_new:")
    except Exception:  # noqa: BLE001 -- StreamlitAPIException / KeyError when the page is not registered
        st.caption("The runs are listed on the Experiment Runs page.")


def _origin_css(origin: str) -> str:
    """CSS for one origin cell; several origins ("DEFAULT/USER") take the first one's colour."""
    bg, fg = ORIGIN_STYLE.get(str(origin).split("/")[0], ("", ""))
    return f"background-color: {bg}; color: {fg}; font-weight: 600" if bg else ""


def _draft_panel(agent) -> None:
    st.markdown("**Draft**")
    rows = answer.draft_panel(agent.state.draft)
    if rows:
        import pandas as pd

        df = pd.DataFrame([{"Field": r["field"], "Value": str(r["value"]) + (f" {r['unit']}" if r.get("unit") else ""), "Origin": r["origin"]} for r in rows])
        st.dataframe(df.style.map(_origin_css, subset=["Origin"]), hide_index=True, use_container_width=True)
        st.caption(ORIGIN_LEGEND)
    else:
        st.caption("Empty: describe what you want to simulate.")
    p = agent.state.proposal
    pending = p is not None and p.draft_hash == agent.state.draft.hash() and agent.state.confirmation is None
    if st.button("Run", type="primary", disabled=not pending, use_container_width=True, help="Confirm the last proposal (the assistant never runs anything without it)"):
        st.session_state.assistant_pending = ("/run", "button")
        st.rerun()
    _jobs_panel()
    if agent.state.jobs and st.button("Process queued jobs here (once)", use_container_width=True,
                                      help="Runs the queued jobs in this process; otherwise start a worker: python -m driveflow.jobs.worker"):
        from driveflow.jobs.worker import Worker
        from driveflow.runs.store import workspace_root

        Worker(workspace_root()).serve(once=True, poll_s=0.05)
        _apply_job_updates(agent)
        st.rerun()


def mcp_ticket_panel(ticket_id: str) -> None:
    """C2 (round 2026-12-02): the confirmation, in this interface, of a launch asked by an MCP client without elicitation.
    The user sees exactly what the ticket was made for; only these buttons confirm (driveflow.assistant.gui_confirm)."""
    t = gui_confirm.load(ticket_id)
    state = gui_confirm.state_of(t)
    with st.container(border=True, key="mcp_ticket_panel"):
        st.subheader("Launch requested by an MCP client")
        if t is None:
            st.error("This confirmation link is not valid on this computer (unknown or malformed). Nothing will be launched.")
            return
        s = t.get("summary") or {}
        st.markdown(f"**{len(s.get('experiments') or [])} SIMULATED experiment(s)** of plant `{s.get('plant')}` "
                    f"(controller {s.get('controller_type')}). Draft hash `{t['draft_hash']}`.")
        for i, c in enumerate(s.get("experiments") or [], 1):
            st.text(f"{i}. " + ", ".join(f"{k} = {v}" for k, v in c.items()))  # verbatim, never markdown
        st.caption("Your MCP client asked SPADE to run these simulations. Nothing runs unless you confirm here; the client then "
                   "launches them as one job. All results are SIMULATED.")
        if state == "pending":
            left = max(0, round(float(t["expires"]) - time.time()))
            st.caption(f"This link expires in {left // 60} min {left % 60} s.")
            c1, c2 = st.columns(2)
            if c1.button("Confirm launch", type="primary", key="mcp_ticket_confirm"):
                ok, msg = gui_confirm.decide(ticket_id, t["draft_hash"], accept=True)
                st.session_state["mcp_ticket_msg"] = ("Confirmed. Go back to your MCP client and ask it to run the experiments "
                                                      "(it calls run_experiments again).") if ok else msg
                st.rerun()
            if c2.button("Reject", key="mcp_ticket_reject"):
                ok, msg = gui_confirm.decide(ticket_id, t["draft_hash"], accept=False)
                st.session_state["mcp_ticket_msg"] = "Rejected: nothing will be launched." if ok else msg
                st.rerun()
        else:
            st.info({"confirmed": "Confirmed. Go back to your MCP client and ask it to run the experiments.",
                     "rejected": "Rejected: nothing will be launched.", "used": "Launched (this link has been used).",
                     "expired": "This link expired: nothing will be launched. Ask your MCP client to propose again."}.get(state, state))
        if st.session_state.get("mcp_ticket_msg"):
            st.success(st.session_state.pop("mcp_ticket_msg"))


def render() -> None:
    st.markdown(NARROW_CSS, unsafe_allow_html=True)
    ticket = st.query_params.get("mcp_ticket")
    if ticket:
        mcp_ticket_panel(str(ticket))
    agent = _session()
    ss = st.session_state
    cfg = _config()
    status = (cfg.get("model") or {}).get("status")
    st.title("Assistant")
    model = cfg.get("model") or {}
    st.caption(f"Local model `{model.get('tag')}` via Ollama" + (f" · status: {status}" if status else ""),
               help=f"Model {model.get('tag')} · digest {model.get('digest') or 'not pinned'} · runs on this machine; no data leave it.")
    with st.container(key="assistant_header_avatar"):
        header_slot = st.empty()
        _avatar(header_slot, compact=True, key="assistant_avatar_compact")
    col_avatar, col_chat, col_draft = st.columns([1.1, 2.6, 1.5])
    with col_avatar:
        with st.container(key="assistant_side_avatar"):
            avatar_slot = st.empty()
            _avatar(avatar_slot)
    slots = [(avatar_slot, {}), (header_slot, {"compact": True, "key": "assistant_avatar_compact"})]
    with col_chat:
        _render_message({"role": "assistant", "text": FIRST_MESSAGE, "cards": []})
        if ss.get("assistant_unavailable"):
            st.warning(ss.assistant_unavailable)
        else:
            warn, placement_caption = placement_notice(agent.client)
            if warn:
                st.warning(warn)
            if placement_caption:
                st.caption(placement_caption)
        for m in ss.assistant_history:
            _render_message(m)
        # R3 (2026-11-15): the turn is drawn in a container placed BEFORE the input, so the new messages appear above
        # the input box in the same run (before, they appeared below it until the next run).
        turn_slot = st.container()
        prompt = st.chat_input("Describe what you want to simulate, tune or know about SPADE")
        pending = ss.pop("assistant_pending", None)
        if pending:
            with turn_slot:
                _turn(agent, pending[0], pending[1], slots)
        elif prompt:
            how = f"typed: {prompt}" if agent.state.proposal is not None and is_affirmative(prompt) else None
            with turn_slot:
                _turn(agent, prompt, how, slots)
    with col_draft:  # filled after the turn so it shows the draft as the turn left it
        _draft_panel(agent)
    st.divider()
    st.caption(FOOTER)
