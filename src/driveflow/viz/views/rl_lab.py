"""Design & Control / RL Lab (spec Sec. 5; expansion task E8).

Tabs Environment → Reward → Training → Benchmark:
- training runs as a job in the worker (``rl_training``);
- every chart comes from an executed run: the reward preview from a real baseline episode, the
  playback from the evaluation episodes the job recorded;
- the benchmark compares the policy with the plant's classical controllers on the same grid, and
  is shown even when RL loses;
- "Save policy candidate" deploys nothing, and "Use as default" is blocked (decision D4).
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from driveflow.viz.adapters import environments_adapter as ea
from driveflow.viz.adapters import jobs_adapter as ja
from driveflow.viz.adapters import rl_adapter as ra
from driveflow.viz.adapters.session import record_run
from driveflow.viz.components.approval_gate import approval_gate
from driveflow.viz.components.page_header import badge_html, page_header, provenance_table, source_badge_html
from driveflow.viz.components.reward_editor import reward_editor, reward_preview
from driveflow.viz.theme.plotly import PLOTLY_CONFIG, series_color, style_figure


def _environment() -> tuple[str, str, int | None, dict]:
    envs = ra.env_ids()
    env_id = st.selectbox("Environment (registered Gymnasium ID)", envs, key="rl_env")
    c = ea.contract(env_id)
    st.html('<div class="spade-root spade-badges">' + source_badge_html(c["source"]) + "</div>")
    facts = st.empty()                                          # written after the options: they can lower the bounds of the action
    env_kwargs = _converter_options(c) if ra.is_converter(env_id) else {}
    bound = env_kwargs.get("voltage_limit_v")
    low, high = ([-bound] * len(c["action"]["low"]), [bound] * len(c["action"]["high"])) if bound else (c["action"]["low"], c["action"]["high"])
    facts.caption(f"Observation {c['observation']['shape']} ({', '.join(c['observation']['names'])}); action {c['action']['type']}{c['action']['shape']} "
               f"{', '.join(c['action']['names'])} in [{', '.join(f'{x:g}' for x in low)}] … [{', '.join(f'{x:g}' for x in high)}]; "
               f"step {c['tau_s'] * 1e6:g} µs × {c['horizon_steps']}.")
    with st.expander("Preview environment contract / Copy Python snippet", icon=":material/code:"):
        st.code(ea.snippet(env_id), language="python")
    c1, c2 = st.columns(2)
    algo = c1.radio("Algorithm", ["ddpg", "dqn"], format_func={"ddpg": "DDPG (continuous actions)", "dqn": "DQN (discrete actions)"}.get, key="rl_algo", horizontal=True)
    levels = None
    if algo == "dqn":
        levels = c2.slider("Discretize the action: levels per dimension", 3, 41 if len(c["action"]["low"]) == 1 else 11, 11 if len(c["action"]["low"]) == 1 else 5, key="rl_levels",
                           help="DQN needs discrete actions: the continuous action is replaced by a grid of levels, saved with the policy.")
        c2.caption(f"{levels ** len(c['action']['low'])} discrete actions, evenly spaced over the action bounds.")
    return env_id, algo, levels, env_kwargs


def _converter_options(c: dict) -> dict:
    """What the agent trains on, for the converter. The defaults send nothing, so a run stays as before."""
    c1, c2 = st.columns(2)
    stock = float(c["action"]["high"][0])
    limit = c1.number_input("Converter voltage limit (V)", 50.0, stock, stock, 1.0, key="rl_vsc_limit",
                            help="Bound of the action, the same for every controller of the benchmark. 134 V is the limit of the converter the model comes from (S-09); "
                                 "the default is wide enough for the start-up of the DPC network.")
    loads = c2.radio("Load while training", ["Fixed, 8.0064 Ω", "Random, 4 to 20 Ω"], key="rl_vsc_load", horizontal=True,
                     help="The benchmark uses six loads between 4 and 20 Ω. An agent trained on one load has not seen the others.")
    out = {}
    if limit != stock:
        out["voltage_limit_v"] = float(limit)
    if loads.startswith("Random"):
        out.update(load_resistance_ohm=None, load_range_ohm=[4.0, 20.0])
    return out


def _reward(env_id: str, env_kwargs: dict):
    terms, err = reward_editor(key=f"rl_reward_{env_id}")
    if err:
        st.error(err, icon=":material/error:")
        return None
    if st.button("Preview on baseline episode", key="rl_preview", icon=":material/play_circle:", help=f"Runs one episode of {ra.baseline_name(env_id)} with these terms."):
        with st.spinner("Running one baseline episode…"):
            pv = ra.preview_baseline(env_id, terms, env_kwargs)
        st.session_state["rl_preview_result"] = {"env": env_id, "env_kwargs": env_kwargs, "terms": terms, **pv, "run": record_run("rl_reward_preview", {"env_id": env_id, "terms": terms, "env_kwargs": env_kwargs}, {"reward": pv["total"]})}
    pv = st.session_state.get("rl_preview_result")
    fresh = pv is not None and pv["env"] == env_id and pv["env_kwargs"] == env_kwargs and pv["terms"] == terms
    if pv is not None and not fresh:
        st.caption("The terms or the environment changed since the last preview: run it again.")
    reward_preview(pv["breakdown"] if fresh else None, pv["total"] if fresh else None)
    if fresh:
        st.caption(f"Baseline: {pv['controller']}, {pv['steps']} steps{', terminated: ' + pv['termination'] if pv['termination'] else ''}. Evaluation run {pv['run']['run_id']}.")
    return terms


def _training(env_id: str, algo: str, levels, terms, env_kwargs: dict) -> None:
    c1, c2, c3 = st.columns(3)
    episodes = c1.number_input("Episodes", 1, 2000, 100, 10, key="rl_episodes")
    seed = c2.number_input("Seed", 0, 2**31 - 1, 0, key="rl_seed")
    eval_every = c3.number_input("Evaluate and checkpoint every N episodes", 1, 500, 10, key="rl_eval_every")
    if not ja.live_workers():
        st.caption(":material/warning: No worker is running: the job will wait in the queue (Experiment Runs → Start local worker).")
    if st.button("Start training", type="primary", key="rl_start", icon=":material/play_arrow:", disabled=terms is None):
        job = ra.submit(env_id, algo, int(episodes), int(seed), terms, levels, int(eval_every), env_kwargs)
        st.success(f"Queued as job `{job.job_id}`.", icon=":material/schedule:")
    for j in ra.active_jobs():
        st.caption(f":material/schedule: Job `{j['job_id']}`: {j['state']}" + (f" ({j['done']}/{j['total']} episodes)" if j["total"] else ""))
    st.button("Refresh", key="rl_refresh", icon=":material/refresh:")
    rs = ra.runs()
    if not rs:
        st.info("No simulation has been executed for this configuration.", icon=":material/info:")
        return
    chosen = st.selectbox("Training run", [r.run_id for r in rs], key="rl_run",             # once, outside the search (AI-N94)
                          format_func=lambda i: f"{i} · {next(str(r.metrics.get('algorithm')) + ' on ' + str(r.metrics.get('env_id')) for r in rs if r.run_id == i)}")
    run = next(r for r in rs if r.run_id == chosen)
    st.session_state["rl_selected_run"] = run.run_id
    h = ra.history(run)
    if h is None:
        st.warning(f"Run {run.run_id} ended as {run.status} without a training history. {run.failure_reason or ''}", icon=":material/error:")
        return
    g1, g2, g3 = st.columns(3)
    fig = go.Figure(go.Scatter(x=h["episode"], y=h["reward"], mode="lines", name="training episode", line=dict(width=1.2, color=series_color("base"))))
    ev = h.dropna(subset=["eval_reward"])
    fig.add_trace(go.Scatter(x=ev["episode"], y=ev["eval_reward"], mode="lines+markers", name="evaluation (greedy)", line=dict(width=2, color=series_color("candidate"))))
    style_figure(fig, height=260, x_title="Episode", y_title="Episode reward")
    g1.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"rl_reward_{run.run_id}")
    fig = go.Figure(go.Scatter(x=h["episode"], y=h["loss"], mode="lines", name="critic / Q loss", line=dict(width=1.6, color=series_color("electrical"))))
    if "actor_loss" in h:
        fig.add_trace(go.Scatter(x=h["episode"], y=h["actor_loss"], mode="lines", name="actor loss", line=dict(width=1.6, color=series_color("mechanical"))))
    style_figure(fig, height=260, x_title="Episode", y_title="Loss")
    g2.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"rl_loss_{run.run_id}")
    fig = go.Figure(go.Scatter(x=h["episode"], y=h["violation_rate_10"], mode="lines", name="terminated episodes (10-episode mean)", line=dict(width=1.6, color=series_color("secondary"))))
    style_figure(fig, height=260, x_title="Episode", y_title="Constraint-violation rate")
    fig.update_yaxes(range=[0, 1])
    g3.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"rl_viol_{run.run_id}")
    eps = ra.playback_episodes(run)
    if eps:
        ep = st.select_slider("Playback actual evaluation episode (recorded by the job)", eps, value=eps[-1], key=f"rl_pb_{run.run_id}")
        pb = ra.playback(run, ep)
        tr = pb["trace"]
        t = [x["t_s"] * 1e3 for x in tr]
        out_key = "v_out_v" if "v_out_v" in tr[0] else "vc_real"
        ref_key = "v_ref_v" if "v_ref_v" in tr[0] else "v_ref_real"
        fig = go.Figure(go.Scatter(x=t, y=[x[out_key] for x in tr], mode="lines", name=out_key, line=dict(width=2, color=series_color("candidate"))))
        fig.add_trace(go.Scatter(x=t, y=[x[ref_key] for x in tr], mode="lines", name=ref_key, line=dict(width=1.4, dash="dash", color=series_color("reference"))))
        style_figure(fig, height=280, x_title="Time (ms)", y_title="Volts")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"rl_pb_fig_{run.run_id}")
        st.caption(f"Evaluation episode after {ep} training episodes (seed {pb['seed']}): reward {pb['reward']:.3f}"
                   f"{', terminated: ' + pb['termination'] if pb['termination'] else ''}; every {pb['stride']}th step shown.")


CONTROLLER_COLORS = {"RL": "candidate", "MPC": "vibration", "DPC v3": "mechanical", "DPC v4": "secondary", "PI": "base"}


def _role(name: str) -> str:
    return next((r for prefix, r in CONTROLLER_COLORS.items() if name.startswith(prefix)), "electrical")


def _signals_chart(run, b: dict, index: int) -> None:
    traces = ra.signal_traces(b, index)
    if not traces:
        return
    first = [k for k in traces if k.startswith(("RL", "MPC", "PI"))]
    shown = st.multiselect("Signals of", list(traces), default=first, key=f"rl_sig_{run.run_id}")
    if not shown:
        st.info("Choose at least one controller to see its signals.", icon=":material/info:")
        return
    vsc = ra.is_converter(b["env_id"])
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06)
    for name in shown:
        s = traces[name]
        for row, key in enumerate(("output_v", "action", "current_a"), 1):
            fig.add_trace(go.Scatter(x=s["t_ms"], y=s[key], mode="lines", name=name, legendgroup=name, showlegend=row == 1, line=dict(width=2, color=series_color(_role(name)))), row=row, col=1)
    ref = traces[shown[0]]
    fig.add_trace(go.Scatter(x=ref["t_ms"], y=ref["reference_v"], mode="lines", name="reference", line=dict(width=1.6, dash="dash", color=series_color("reference"))), row=1, col=1)
    style_figure(fig, height=560)
    for row, title in enumerate(("Output voltage (V)", "Applied voltage (V)" if vsc else "Duty cycle", "Filter current (A)" if vsc else "Inductor current (A)"), 1):
        fig.update_yaxes(title_text=title, row=row, col=1)
    fig.update_xaxes(title_text="Time (ms)", row=3, col=1)
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"rl_signals_{run.run_id}")
    st.caption("The same condition, plant, limits and timestep for every controller." + (" Real component of the rotating signals." if vsc else ""))


def _error_chart(run, b: dict) -> None:
    if not ra.error_traces(b, 0):
        return
    i = st.selectbox("Condition", range(len(b["grid"])), format_func=lambda k: ra.condition_label(b["grid"][k]), key=f"rl_err_cond_{run.run_id}")
    _signals_chart(run, b, i)
    fig = go.Figure()
    for name, err in ra.error_traces(b, i).items():
        fig.add_trace(go.Scatter(x=[(k + 1) * b["tau_s"] * 1e3 for k in range(len(err))], y=[None if e is None else max(e, 1e-3) for e in err], mode="lines", name=name,
                                 line=dict(width=2, color=series_color(_role(name)))))
    style_figure(fig, height=340, x_title="Time (ms)", y_title="Tracking error (V, logarithmic)")
    fig.update_yaxes(type="log")
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"rl_err_{run.run_id}")
    st.caption("The same condition, plant, limits and timestep for every controller. Lower is better.")


def _benchmark() -> None:
    rs = ra.runs()
    run_id = st.session_state.get("rl_selected_run")
    run = next((r for r in rs if r.run_id == run_id), rs[0] if rs else None)
    if run is None:
        st.info("No simulation has been executed for this configuration.", icon=":material/info:")
        return
    b = ra.benchmark(run)
    if b is None:
        st.info(f"Run {run.run_id} has no benchmark (it did not finish training).", icon=":material/info:")
        return
    st.markdown(f"##### {run.run_id} — same environment, same grid ({len(b['grid'])} conditions) for every controller")
    summary = b["summary"]
    rl = next(k for k in summary if k.startswith("RL"))
    rows = [{"Controller": k, "Mean episode reward": v["mean_reward"], "Median tracking RMSE (V)": v["median_tracking_rmse"],
             "Terminated / diverged": f"{v['n_terminated']}/{v['n_conditions']}"} for k, v in summary.items()]
    st.dataframe(rows, hide_index=True, width="stretch")
    loses = [k for k, v in summary.items() if k != rl and v["mean_reward"] > summary[rl]["mean_reward"]]
    if loses:
        st.warning(f"The RL policy performs worse than {', '.join(loses)} on this grid. Shown as measured.", icon=":material/trending_down:")
    if b.get("env_kwargs"):
        st.caption("Training and benchmark settings: " + ", ".join(f"{k} = {v}" for k, v in b["env_kwargs"].items()) + ".")
    _error_chart(run, b)
    with st.expander("Per condition (failed and divergent conditions included)", icon=":material/table:"):
        st.dataframe(ra.benchmark_table(b), hide_index=True, width="stretch")
    c1, c2 = st.columns(2)
    if c1.button("Save policy candidate", key=f"rl_save_{run.run_id}", icon=":material/bookmark:"):
        art = ra.save_candidate(run)
        st.success(f"Saved next to the run ({art['path']}). Nothing was deployed.", icon=":material/check:")
    with c2:
        st.markdown("**Use as default**")
        gate = ra.gate_report(run)
        approval_gate(f"RL policy for {run.metrics.get('env_id')}", run.run_id, gate, lambda who, d: ra.record_decision(run, gate, who, d), key=f"rl_gate_{run.run_id}")
    provenance_table({"Run ID": run.run_id, "Algorithm": run.metrics.get("algorithm"), "Environment": run.metrics.get("env_id"), "Seed": run.seed,
                      "Configuration hash": run.config_hash, "Reproduce": run.command, "Status": b["status"]})


def render() -> None:
    page_header("Design & Control / RL Lab", "RL Lab",
                "Train DQN or DDPG agents on SPADE's Gymnasium environments and compare them with the classical controllers on the same condition grid. "
                "Policies are candidates: nothing is deployed or used as a default.",
                [source_badge_html("simulated"), badge_html("CANDIDATES ONLY", "warning", "▲", ra.NOT_AUTHORIZED)])
    t_env, t_rew, t_train, t_bench = st.tabs(["Environment", "Reward", "Training", "Benchmark"])
    with t_env:
        env_id, algo, levels, env_kwargs = _environment()
    with t_rew:
        terms = _reward(env_id, env_kwargs)
    with t_train:
        _training(env_id, algo, levels, terms, env_kwargs)
    with t_bench:
        _benchmark()
