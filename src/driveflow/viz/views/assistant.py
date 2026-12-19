"""Assistant page (tasks F1.10 + FE-4): chat with SPADE's local assistant.

Layout (ESPEC_FRONTEND, ADENDA FE-4): the avatar column, the chat column and the draft panel with
**Run**. On narrow screens the columns stack and a compact avatar shows in the header (CSS).

- The loop is called with ``on_event``; every event repaints the avatar in an ``st.empty()``:
  ``thinking`` is painted before the model call.
- The answer is shown whole as soon as the turn ends, with its cards (2026-12-06, request of Luciano: the
  word-by-word animation added 2-5 s after the model had finished, docs/audit/assistant/latency_2026-12-06.md §5);
  the avatar gets one "speaking" beat.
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

import re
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
WORDS_PER_BEAT = 4  # no longer used since 2026-12-06 (one speaking beat per answer)
STREAM_DELAY_S = 0.02  # no longer used since 2026-12-06 (the answer is shown whole); kept because test harnesses set it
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
#: C7 (2026-12-02): tests replace this with ``(provider, model, session_key, base_url) -> LLMProvider`` (a scripted cloud
#: provider); None = driveflow.assistant.providers.cloud.make (the real SDKs, with the user's key).
CLOUD_FACTORY = None
#: D10 / C7: the notice the user confirms once per session before any message goes to a cloud provider (exact text).
CLOUD_NOTICE = ("CLOUD MODE — your chat messages, SPADE configurations and simulated results are sent to {provider} ({model}). "
                "No files from your computer are sent. Usage is billed to your API key.")
LOCAL_LABEL = "Local model (Ollama) — default, nothing leaves this computer"


def cloud_active() -> dict | None:
    """The confirmed cloud choice of this session ({provider, label, model, base_url}), or None (the local model)."""
    return st.session_state.get("assistant_cloud")


def user_files_allowed() -> bool:
    """D10 / C7: features that read the user's files (datasheets, photos, attachments; phase 2) are disabled in cloud
    mode. No such feature exists in the page yet; any that is added must check this first."""
    return cloud_active() is None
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
        cloud = ss.get("assistant_cloud")
        if cloud and client is None:  # C7: confirmed cloud mode of this session
            make = CLOUD_FACTORY or __import__("driveflow.assistant.providers.cloud", fromlist=["make"]).make
            client = make(cloud["provider"], cloud["model"], session_key=ss.get("assistant_cloud_key"), base_url=cloud.get("base_url"))
        ss.assistant_agent = build_agent(client=client, config=_config(), on_event=ss.assistant_events.append)
        if cloud:
            ss.assistant_agent.state.planner = f"cloud: {cloud['provider']}/{cloud['model']}"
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


def _avatar(placeholder, compact=False, beat=0, speaking=False, key="assistant_avatar", talk=0):
    ss = st.session_state
    if ss.get("assistant_unavailable"):
        state, label, progress = "unavailable", "Assistant unavailable", None
    else:
        state, label, progress = avatar_state(ss.get("assistant_events", []))
    # A placeholder repainted during one run needs a new element key each time.
    n = ss.get("_assistant_avatar_paints", 0) + 1
    ss["_assistant_avatar_paints"] = n
    # 2026-12-07: the SVG figure's text goes with the first paint of each run; later paints send its digest only
    send_svg = ss.get("_assistant_svg_run") != ss.get("_assistant_run")
    ss["_assistant_svg_run"] = ss.get("_assistant_run")
    # the greeting: asked while the chat is empty; the browser waves once per page load (avatar.js), and a repaint during
    # the wave continues it instead of restarting it
    wave = 0 if ss.get("assistant_history") else 1
    with placeholder.container():
        cloud = ss.get("assistant_cloud")  # C7: the avatar must not say "local model" in cloud mode
        radrigan_avatar(state, label=label, progress=progress, compact=compact, beat=beat, speaking=speaking, key=f"{key}_{n}",
                        tagline=f"AI assistant · cloud: {cloud['provider']}/{cloud['model']}" if cloud else None,
                        since=ss.get("_assistant_turn_since"), send_svg=send_svg, wave=wave, talk=talk)


#: plan 2026-12-19 (F0.3): documentation sources below this relevance (against the best hit) are not shown
SOURCE_RELEVANCE = 0.5
#: AI-N38's card is shown only when the user asked about a v1 plant (otherwise it is off topic: Luciano's test)
V1_ASKED = re.compile(r"\bv1\b|_v1\b|frozen|congelad|\bGEM\b", re.I)


def _is_source(c: dict) -> bool:
    return c.get("tool") == "search_docs" and bool(c.get("lines"))


def _render_sources(sources: list) -> None:
    from driveflow.assistant.catalog import doc_title

    shown = [c for c in sources if c.get("relevance", 1.0) >= SOURCE_RELEVANCE]
    if not shown:
        return
    with st.expander(f"Sources ({len(shown)})", expanded=False):
        for c in shown:
            title = doc_title(c["source"])
            st.markdown(f"**{title}**" + (f" — {c['title']}" if c.get("title") and c["title"] not in (c["source"], title) else ""))
            for ln in c.get("lines", []):
                if ln:
                    st.text(ln)


def _render_actions(c: dict, key: str) -> None:
    """Plan 2026-12-19 (F2): the buttons of an examples card. "Prepare in the draft" sends "/example <id>" as the user's
    message (the assistant fills the draft through its checked tools and shows the proposal; nothing is launched)."""
    for j, a in enumerate(c.get("actions") or []):
        k = f"assistant_action_{key}_{j}"
        if a.get("kind") == "prepare" and st.button(a["label"], key=k, icon=":material/edit_note:"):
            st.session_state.assistant_pending = (f"/example {a['example']}", None)
            st.rerun()
        elif a.get("kind") == "repeat" and st.button(a["label"], key=k, icon=":material/replay:"):
            # plan 2026-12-19 (F3): the launched draft back as a proposal (nothing is launched)
            st.session_state.assistant_pending = (f"/repeat {a['job']}", None)
            st.rerun()
        elif a.get("kind") == "open_page" and st.button(a["label"], key=k, icon=":material/open_in_new:"):
            # plan 2026-12-19 (F4): the page opens configured (viz/handoff.py) and runs nothing
            from driveflow.assistant import examples as X
            from driveflow.viz import handoff

            ex = X.get(a["example"]) if a.get("example") else None
            handoff.open_page(a["page"], example=a.get("example") if ex and ex["kind"] != "guide" else None, scenario=a.get("scenario"),
                              title=ex["title"]["en"] if ex else "the simulation from the chat")
        elif a.get("kind") == "runs":
            try:  # a link only exists inside the app's navigation
                st.page_link("app_pages/experiment_runs.py", label=a["label"], icon=":material/open_in_new:")
            except Exception:  # noqa: BLE001 -- StreamlitAPIException / KeyError when the page is not registered (tests)
                st.caption(a["label"] + ": Experiment Runs page.")


def _render_plots(c: dict) -> None:
    """F3: the SIMULATED plots of a result card (series from the run's own records)."""
    import pandas as pd

    for p in c.get("plots") or []:
        st.caption(p["title"])
        df = pd.DataFrame({p["x_label"]: p["x"], **p["series"]}).set_index(p["x_label"])
        st.line_chart(df, x_label=p["x_label"], y_label=p["y_label"], height=220)


def _render_cards(cards: list, key: str = "") -> None:
    sources = [c for c in cards if _is_source(c)]
    if sources:
        _render_sources(sources)
    for i, c in enumerate(cards):
        if _is_source(c):
            continue
        with st.container(border=True):
            st.markdown(f"**{c['title']}**")
            st.caption(f"Source: {c['source']}")
            if c.get("tool") == "result":
                _render_plots(c)
            for ln in c.get("lines", []):
                if ln:
                    st.text(ln)  # verbatim: never interpreted as markdown
            for sec in c.get("sections", []):  # AI-N52 (D1 of 2026-12-05): e.g. "Defaults used (N)", collapsed
                with st.expander(sec["title"], expanded=False):
                    for ln in sec.get("lines", []):
                        if ln:
                            st.text(ln)
            if c.get("actions"):
                _render_actions(c, f"{key}_{i}")


def _answered_in(wall_s: float, usage: dict | None = None) -> str:
    """FE polish (2026-11-12): the visible response time of a turn (model and tools, not the visual streaming).
    C7 (2026-12-02): in cloud mode also the provider/model, the tokens of the turn and an ESTIMATED cost from
    configs/assistant_providers.yaml, with the date of the price."""
    cloud = st.session_state.get("assistant_cloud") if usage is not None else None
    if not cloud:
        return f"Answered in {wall_s:.1f} s · local model"
    from driveflow.assistant.providers import cloud as C, keys as K

    tok = (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0)
    pcfg = K.load_providers()["providers"][cloud["provider"]]
    cost = C.estimate_cost(pcfg, cloud["model"], usage.get("prompt_tokens"), usage.get("completion_tokens"))
    money = (f"≈ ${cost['usd']:.4f} (estimate, prices of {cost['price_checked']})" if cost else "cost unknown (no price for this model)")
    return (f"Answered in {wall_s:.1f} s · cloud: {cloud['provider']}/{cloud['model']} · {tok:,} tokens "
            f"({usage.get('prompt_tokens') or 0:,} in, {usage.get('completion_tokens') or 0:,} out) · {money}")


def _head():
    """R3 (A3): the avatar's head for the assistant's chat bubbles, computed once per session (None: default icon)."""
    if "_assistant_head" not in st.session_state:
        try:
            st.session_state["_assistant_head"] = chat_head_image()
        except Exception:  # noqa: BLE001 -- a missing or unreadable layer must never break the page
            st.session_state["_assistant_head"] = None
    return st.session_state["_assistant_head"]


def _render_message(m: dict, key: str = "") -> None:
    with st.chat_message(m["role"], avatar=_head() if m["role"] == "assistant" else None):
        if m["text"]:
            st.markdown(m["text"])
        if m.get("cards"):
            _render_cards(m["cards"], key)
        if m.get("wall_s") is not None:
            st.caption(_answered_in(m["wall_s"], m.get("usage")))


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
    shown = text
    if text.startswith("/example "):  # F2: the button's message is shown by the example's title, not the command
        from driveflow.assistant import examples as X

        ex = X.get(text.split(maxsplit=1)[1].strip())
        lang = getattr(agent, "lang", None) or "en"
        shown = f"{X.LABELS['prepare'][lang]}: {ex['title'][lang]}" if ex else text
    ss.assistant_history.append({"role": "user", "text": shown, "cards": []})
    _render_message(ss.assistant_history[-1])
    agent.on_event = lambda e: (ss.assistant_events.append(e), _paint_all(avatar_slot))
    u0 = dict(getattr(agent.client, "usage_total", {}) or {})
    t0 = time.monotonic()
    ss["_assistant_turn_since"] = time.time() * 1000  # the avatar counts the seconds of this turn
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
        ss.pop("_assistant_turn_since", None)
    ss.assistant_unavailable = None
    u1 = getattr(agent.client, "usage_total", None)
    usage = {k: (u1.get(k) or 0) - (u0.get(k) or 0) for k in ("prompt_tokens", "completion_tokens")} if u1 is not None else None
    v1 = v1_refused_in(agent.trace.events[n_trace:]) and bool(V1_ASKED.search(text))
    cards = list(res.cards) + ([V1_REFUSED_CARD] if v1 else [])
    with st.chat_message("assistant", avatar=_head()):
        st.markdown(res.text)
        _paint_all(avatar_slot, beat=1, speaking=True)
        if cards:
            _render_cards(cards, f"h{len(ss.assistant_history)}")
        st.caption(_answered_in(wall_s, usage))
    ss.assistant_history.append({"role": "assistant", "text": res.text, "cards": cards, "wall_s": wall_s, "usage": usage})
    _paint_all(avatar_slot, talk=len(ss.assistant_history))  # the answer is on screen: the avatar talks once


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
        st.page_link("app_pages/experiment_runs.py", label="Open Experiment Runs", icon=":material/open_in_new:")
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


def model_chooser() -> None:
    """C7 (2026-12-02, D7, D10, D11): choose the language model. The local model is the default; a cloud provider needs
    the user's own key and an explicit confirmation of CLOUD_NOTICE once per session. Changing the model starts a new
    conversation (the draft and history of the old one are not sent to the new provider)."""
    from driveflow.assistant.providers import cloud as C, keys as K

    ss = st.session_state
    cloud = cloud_active()
    pcfg = K.load_providers()["providers"]
    names = ["ollama"] + list(pcfg)
    labels = {"ollama": LOCAL_LABEL, **{n: f"{p['label']} — your own API key ({p.get('benchmark', 'not benchmarked')})" for n, p in pcfg.items()}}
    with st.expander(f"Language model: {'cloud · ' + cloud['label'] + ' · ' + cloud['model'] if cloud else 'local (Ollama)'}", expanded=False):
        choice = st.selectbox("Provider", names, index=names.index(cloud["provider"]) if cloud else 0, format_func=lambda n: labels[n],
                              key="assistant_provider_choice")
        if choice == "ollama":
            if cloud and st.button("Back to the local model (starts a new conversation)", key="assistant_back_local"):
                _reset_session(cloud=None)
            st.caption("The default. Everything stays on this computer.")
            return
        p = pcfg[choice]
        if p.get("models"):
            model = st.selectbox("Model", list(p["models"]), index=list(p["models"]).index(p["default_model"]) if p.get("default_model") in p["models"] else 0,
                                 format_func=lambda m: f"{m} — ${p['models'][m]['input_per_mtok']:g} / ${p['models'][m]['output_per_mtok']:g} per 1M tokens in / out "
                                                       f"(prices of {p['price_checked']})", key=f"assistant_model_{choice}")
        else:
            model = st.text_input("Model name (as the endpoint names it)", key=f"assistant_model_{choice}").strip()
        base_url = st.text_input("Base URL of the endpoint", placeholder="https://openrouter.ai/api/v1 or http://127.0.0.1:1234/v1",
                                 key="assistant_base_url").strip() if choice == "openai_compatible" else None
        env_key, var = K.env_key(p)
        if env_key:
            st.caption(f"API key: from the environment ({var}): {K.mask(env_key)}")
        else:
            typed = st.text_input("API key (kept in memory for this session only; never written anywhere)", type="password", key=f"assistant_key_{choice}")
            if typed:
                st.caption(f"API key: typed, {K.mask(typed)}")
        if p.get("warning"):
            st.warning(p["warning"])
        st.caption(f"Quality with SPADE: {p.get('benchmark', 'not benchmarked')} (D11). Cloud answers are not reproducible (no fixed seed). "
                   "Sources and data policies: docs/assistant/PROVIDERS.md")
        notice = CLOUD_NOTICE.format(provider=p["label"], model=model or "?")
        st.info(notice)
        ok = bool(model) and (choice != "openai_compatible" or bool(base_url))
        if st.button("I understand: use cloud mode for this session", type="primary", disabled=not ok, key="assistant_cloud_confirm"):
            ss["assistant_cloud_key"] = None if env_key else (ss.get(f"assistant_key_{choice}") or None)
            _reset_session(cloud={"provider": choice, "label": p["label"], "model": model, "base_url": base_url, "notice": notice})


def _reset_session(cloud: dict | None) -> None:
    ss = st.session_state
    for k in ("assistant_agent", "assistant_events", "assistant_history", "assistant_unavailable"):
        ss.pop(k, None)
    if cloud is None:
        ss.pop("assistant_cloud", None)
        ss.pop("assistant_cloud_key", None)
    else:
        ss["assistant_cloud"] = cloud
    st.rerun()


def render() -> None:
    st.session_state["_assistant_run"] = st.session_state.get("_assistant_run", 0) + 1  # the avatar's SVG: once per run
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
    cloud = cloud_active()
    if cloud:  # C7: never "runs on this machine" in cloud mode
        st.caption(f"Cloud model `{cloud['model']}` from {cloud['label']}, with your API key · not benchmarked with SPADE",
                   help="Your chat messages, SPADE configurations and simulated results are sent to the provider; no files from your computer.")
    else:
        # usability 2026-12 (U2): the user reads "experimental"; the internal benchmark status stays in the help text
        st.caption(f"Local model `{model.get('tag')}` via Ollama · experimental: it does not meet its own benchmarks yet",
                   help=f"Model {model.get('tag')} · digest {model.get('digest') or 'not pinned'} · runs on this machine; no data leave it."
                        + (f" Benchmark status: {status}." if status else ""))
    model_chooser()
    cloud = cloud_active()
    if cloud:  # C7: a permanent badge while cloud mode lasts
        st.markdown(f'<div class="st-key-cloud-badge" style="border:2px solid #b45309;background:#fef3c7;color:#78350f;padding:6px 10px;'
                    f'border-radius:6px;font-weight:600">☁ CLOUD MODE · {cloud["label"]} · {cloud["model"]} — messages leave this computer; '
                    f'no files are sent; billed to your API key</div>', unsafe_allow_html=True)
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
            if warn and (getattr(agent.client, "placement", None) or {}).get("placement") == "partial":
                st.error(warn)  # AI-N48 (2026-12-03): the answers change, not only the speed
            elif warn:
                st.warning(warn)
            if placement_caption:
                st.caption(placement_caption)
        for i, m in enumerate(ss.assistant_history):
            _render_message(m, f"h{i}")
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
