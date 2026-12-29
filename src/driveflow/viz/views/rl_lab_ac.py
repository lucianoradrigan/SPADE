"""RL Lab with the AC motor: MPC, FOC, DQN and PPO under one cost function (request of 2026-12-29).

Tabs Environment → Cost and MPC → Policy → Training → Benchmark. The formulas on the page carry the numbers that will be
used, every curve comes from an executed episode, and no table is ordered by result.
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from driveflow.viz import unusual_values
from driveflow.viz.adapters import ac_drive_adapter as aa
from driveflow.viz.adapters import jobs_adapter as ja
from driveflow.viz.adapters import rl_adapter as ra
from driveflow.viz.adapters.session import record_run
from driveflow.viz.components.page_header import provenance_table
from driveflow.viz.theme.plotly import PLOTLY_CONFIG, series_color, style_figure

COLORS = {"DQN": "candidate", "PPO": "candidate", "FCS-MPC": "vibration", "CCS-MPC": "vibration", "FOC": "base"}
WEIGHTS = (("current", "Current tracking", "w_i"), ("torque", "Torque tracking", "w_T"), ("copper", "Copper loss", "w_Cu"), ("effort", "Control effort", "w_u"), ("field", "Positive i_d", "w_d"))


def environment() -> None:
    st.markdown(f"##### {aa.drive_name()}")
    c1, c2 = st.columns(2)
    c1.markdown("**Motor**")
    c1.dataframe(aa.parameters("motor"), hide_index=True, width="stretch")
    c2.markdown("**Inverter and study**")
    c2.dataframe(aa.parameters("inverter"), hide_index=True, width="stretch")
    c2.dataframe(aa.parameters("operation"), hide_index=True, width="stretch")
    st.caption("Commercial parts with published values. [H20]: Hanke, Wallscheid and Böcker, [arXiv:2003.06268](https://arxiv.org/abs/2003.06268), tables III and IV. "
               "[B20]: Brosch, Hanke, Wallscheid and Böcker, [arXiv:1911.12065](https://arxiv.org/abs/1911.12065), table I. [S17]: Siemens, SINAMICS G120 PM240-2, Hardware Installation Manual, 08/2017: its 400 V units below 75 kW leave the factory at 4 kHz, and the 55 kW one gives less current above it. The motor here is a simulation with those values.")
    with st.expander("What the simulation leaves out", icon=":material/info:"):
        st.markdown("\n".join(f"- {n}" for n in aa.notes()))


def cost_and_mpc() -> tuple[dict | None, int, int]:
    st.markdown("##### 1 · Cost function, the same for the MPC and the agent")
    c1, c2 = st.columns([1, 2])
    options = [*aa.PRESETS, "custom"]
    choice = c1.selectbox("Cost function", options, format_func=lambda k: "Custom weights" if k == "custom" else aa.PRESETS[k][0], key="ac_cost")
    if choice == "custom":
        cols = c2.columns(len(WEIGHTS))
        start = aa.PRESETS["current"][1]
        weights = {k: float(col.number_input(f"{label} ({w})", 0.0, 1000.0, float(start[k]), 0.01, format="%.3f", key=f"ac_w_{k}")) for col, (k, label, w) in zip(cols, WEIGHTS)}
    else:
        weights = {k: float(v) for k, v in aa.PRESETS[choice][1].items()}
    try:
        cost = aa.StageCost(**weights)
    except ValueError as exc:
        st.error(f"This cost cannot be used: {exc}.", icon=":material/error:")
        return None, 1, 5
    n1, n2, _ = st.columns([1, 1, 1])
    fcs = int(n1.slider("Horizon of the FCS-MPC, N (periods)", 1, 3, 1, key="ac_n_fcs", help="It evaluates the 8^N sequences of switching states."))
    ccs = int(n2.slider("Horizon of the CCS-MPC, N (periods)", 1, 10, 5, key="ac_n_ccs"))
    finite, continuous = cost.latex("finite"), cost.latex("continuous")
    f1, f2 = st.columns(2)
    with f1.container(border=True):
        st.markdown("**FCS-MPC** · chooses one of the 8 switching states")
        st.latex(rf"\min_{{s_k,\dots}} \sum_{{j=1}}^{{{fcs}}} \ell(k+j) \quad \text{{s.t.}}\; s \in \{{0,1\}}^3")
        st.latex(finite)
    with f2.container(border=True):
        st.markdown("**CCS-MPC** · chooses a voltage vector")
        st.latex(rf"\min_{{u_k,\dots}} \sum_{{j=1}}^{{{ccs}}} \ell(k+j) \quad \text{{s.t.}}\; \lVert u_{{dq}} \rVert \le \tfrac{{V_{{dc}}}}{{\sqrt{{3}}}}")
        st.latex(continuous)
    st.caption("Both predict with the motor's equations: i[k+1] = Φ·i[k] + G·u[k] + e. DQN is trained with r = −ℓ of the left box and PPO with r = −ℓ of the right one."
               + (" This cost has no current reference: the split between i_d and i_q is a result." if not cost.current else ""))
    st.markdown("##### 2 · Run a controller that needs no training")
    r1, r2, r3 = st.columns([1.2, 1, 1], vertical_alignment="bottom")
    name = r1.segmented_control("Controller", ["FCS-MPC", "CCS-MPC", "FOC"], default="FCS-MPC", key="ac_model") or "FCS-MPC"
    speed = r2.selectbox("Speed (rpm)", list(aa.SPEEDS), index=1, format_func=lambda x: f"{x:g}", key="ac_model_speed")
    if r3.button("Run without training", type="primary", key="ac_model_run", icon=":material/play_arrow:", width="stretch"):
        with st.spinner("Running the torque steps…"):
            res = aa.run_without_training(name, cost.to_dict(), speed, fcs, ccs)
        setup = {"controller": name, "speed_rpm": speed, "cost": cost.to_dict(), "fcs_horizon": fcs, "ccs_horizon": ccs}
        st.session_state["ac_model_result"] = {"setup": setup, "result": res, "run": record_run("ac_drive_controller", setup, {"mean_cost": res["mean_cost"]})}
    kept = st.session_state.get("ac_model_result")
    if kept is None:
        st.info("No simulation has been executed for this configuration.", icon=":material/info:")
    else:
        s, res = kept["setup"], kept["result"]
        if s != {"controller": name, "speed_rpm": speed, "cost": cost.to_dict(), "fcs_horizon": fcs, "ccs_horizon": ccs}:
            st.caption(f"The settings changed since the last run: the curves are those of {s['controller']} at {s['speed_rpm']:g} rpm. Run it again to update them.")
        signals_chart({s["controller"]: res}, key="ac_model_chart")
        offset = f"{res['torque_error_steady_nm']:.2f} N·m of steady torque error (rms)" if res["torque_error_steady_nm"] is not None else "no steady state"
        st.caption(f"{s['controller']} at {s['speed_rpm']:g} rpm: {res['outcome']}, mean cost {res['mean_cost']:.4f}, {offset}, {res['switching_khz']:.1f} kHz of switching (mean), "
                   f"{res['copper_loss_w']:.0f} W of copper loss. Evaluation run {kept['run']['run_id']}.")
        unusual_values.watch("rl_lab", "ac_drive", {"switching_khz": res["switching_khz"]})
    st.markdown("##### 3 · What the FCS-MPC compares in one period")
    v = aa.vector_costs(cost.to_dict(), 0.0, 80.0, speed)
    fig = _bars(v["cost"], v["chosen"], "vibration")
    style_figure(fig, height=230, x_title="Switching state (s_a s_b s_c)", y_title="Cost one period ahead", legend=False)
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key="ac_vector_costs")
    st.caption(f"The torque reference jumps from 0 to 80 N·m at {speed:g} rpm. The state with the least cost, {aa.STATE_LABELS[v['chosen']]}, is applied; one period later it chooses again.")
    return cost.to_dict(), fcs, ccs


def _bars(values, chosen: int, role: str) -> go.Figure:
    color = series_color(role)
    return go.Figure(go.Bar(x=aa.STATE_LABELS, y=values, width=0.55, marker=dict(color=[color if k == chosen else "rgba(140,155,175,0.45)" for k in range(8)]),
                            text=["applied" if k == chosen else "" for k in range(8)], textposition="outside", cliponaxis=False, hovertemplate="%{x}: %{y:.4g}<extra></extra>"))


def policy_definition(cost: dict | None):
    st.markdown("##### The policy of the agent")
    c1, c2, c3 = st.columns(3)
    algo = c1.radio("Algorithm", list(aa.ALGORITHMS), format_func={"dqn": "DQN (one of 8 switching states)", "ppo": "PPO (voltage vector)"}.get, key="ac_algo")
    default = {"dqn": "large", "ppo": "medium"}[algo]
    options = [*aa.NETWORKS, "custom"]
    net = c2.selectbox("Policy network", options, index=options.index(default), format_func=lambda k: "Custom layers" if k == "custom" else aa.NETWORKS[k][0], key=f"ac_net_{algo}")
    if net == "custom":
        text = c2.text_input("Hidden layers", "64, 32", key=f"ac_layers_{algo}", help="Units of each layer, separated by commas: at most 3 layers of 1 to 256 units.")
        try:
            hidden = tuple(int(x) for x in text.replace(" ", "").split(",") if x)
        except ValueError:
            st.error("Write the hidden layers as integers separated by commas, for example 64, 32.", icon=":material/error:")
            return None
    else:
        hidden = aa.NETWORKS[net][1]
    activation = c2.radio("Activation", ["tanh", "relu"], index={"ppo": 0, "dqn": 1}[algo], horizontal=True, key=f"ac_act_{algo}", disabled=not hidden)
    gamma = c3.slider("Discount factor γ", 0.0, 0.99, 0.9, 0.01, key=f"ac_gamma_{algo}", help="How much the agent values the reward of later periods: 1/(1 − γ) periods, more or less. It is to the agent what the horizon is to the MPC.")
    try:
        if algo == "dqn":
            low, high = c3.slider("Exploration ε: from the high value to the low one", 0.0, 1.0, (0.05, 1.0), 0.01, key="ac_eps")
            p = aa.PolicyDefinition("dqn", hidden, activation, gamma, eps_start=high, eps_end=low)
        else:
            sigma = c3.slider("Exploration σ at the start (share of V_max)", 0.05, 1.0, 0.3, 0.05, key="ac_sigma")
            p = aa.PolicyDefinition("ppo", hidden, activation, gamma, sigma_start=sigma)
    except ValueError as exc:
        st.error(f"This policy cannot be used: {exc}.", icon=":material/error:")
        return None
    with st.container(border=True):
        st.markdown(f"**The policy that will be trained** · {p.parameters:,} parameters")
        rule, net_text = p.latex().split(r",\qquad ") if algo == "dqn" else (p.latex().rsplit(r",\qquad ", 1))
        st.latex(rule)
        st.latex(net_text)
        if cost is not None:
            st.latex(rf"\max_\theta\; \mathbb{{E}}\left[\sum_{{k}} {gamma:g}^{{\,k}}\, r_k\right],\qquad r = -\ell,\qquad " + aa.StageCost(**cost).latex(p.kind))
    explore = (f"While it learns, it takes a random state with probability ε, which falls from {p.eps_start:g} to {p.eps_end:g} in the first half of the training." if algo == "dqn"
               else f"While it learns, it tries voltages around μ(s) with a deviation σ that starts at {p.sigma_start:g} and that it also learns.")
    st.caption(explore + " Afterwards it does not explore. The state s has the currents, their errors, the torque reference, the speed, speed × current and the pending command"
               + (", the rotor angle and the switching state." if algo == "dqn" else ".") + " No motor parameter is in it."
               + ("" if hidden else " Without hidden layers the policy is a matrix of gains, and the Training tab shows it."))
    return p


def training(p, cost: dict | None, fcs: int, ccs: int) -> None:
    c1, c2, c3 = st.columns([1.2, 1, 1], vertical_alignment="bottom")
    algo = p.algorithm if p else "dqn"
    thousands = c1.number_input("Training length (thousands of control periods)", 20, 10_000, {"dqn": 1000, "ppo": 2000}[algo], 100, key=f"ac_steps_{algo}",
                                help="Over all the drives simulated together. A million periods are 50 s of drive time for DQN (50 µs each) and 125 s for PPO (125 µs each).")
    seed = c2.number_input("Seed", 0, 2**31 - 1, 0, key="ac_seed")
    if not ja.live_workers():
        st.caption(":material/warning: No worker is running: the job will wait in the queue (Experiment Runs → Start local worker).")
    if c3.button("Start training", type="primary", key="ac_start", icon=":material/play_arrow:", disabled=p is None or cost is None, width="stretch"):
        job = aa.submit(p, cost, int(thousands) * 1000, int(seed), fcs, ccs)
        st.success(f"Queued as job `{job.job_id}`.", icon=":material/schedule:")
    for j in ra.active_jobs():
        st.caption(f":material/schedule: Job `{j['job_id']}`: {j['state']}" + (f" ({j['done']}/{j['total']} evaluations)" if j["total"] else ""))
    st.button("Refresh", key="ac_refresh", icon=":material/refresh:")
    rs = aa.runs()
    if not rs:
        st.info("No simulation has been executed for this configuration.", icon=":material/info:")
        return
    if st.session_state.get("ac_newest") != rs[0].run_id:        # a training that has just finished is the one shown
        st.session_state["ac_newest"] = st.session_state["ac_run"] = rs[0].run_id
    chosen = st.selectbox("Training run", [r.run_id for r in rs], key="ac_run", format_func=lambda i: next(f"{i} · {_run_label(r)}" for r in rs if r.run_id == i))
    run = next(r for r in rs if r.run_id == chosen)
    h = aa.history(run)
    if h is None:
        st.warning(f"Run {run.run_id} ended as {run.status} without a training history. {run.failure_reason or ''}", icon=":material/error:")
        return
    cols = st.columns(3)
    x = h["steps"] / 1e6
    for col, key, title, role in ((cols[0], "eval_reward", "Mean reward (no exploration)", "candidate"), (cols[1], "eval_torque_error_nm", "Mean torque error (N·m)", "mechanical"),
                                  (cols[2], "exploration", "ε" if run.metrics.get("algorithm") == "dqn" else "σ", "secondary")):
        fig = go.Figure(go.Scatter(x=x, y=h[key], mode="lines+markers", line=dict(width=2, color=series_color(role)), marker=dict(size=6)))
        style_figure(fig, height=250, x_title="Control periods (millions)", y_title=title, legend=False)
        col.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"ac_{key}_{run.run_id}")
    st.caption("Each point: 32 simulated drives that are always the same, with speeds and torque references that change; the error includes the transients. "
               f"Overcurrent trips in the last evaluation: {int(h['eval_trips'].iloc[-1])}.")
    _learned(run)


def _run_label(r) -> str:
    n = r.params.get("steps") or r.metrics.get("steps")
    return f"{str(r.metrics.get('algorithm') or '').upper()}{f', {n / 1e6:g} M periods' if n else ''}, seed {r.seed}, {r.status}"


def _learned(run) -> None:
    pol = aa.policy(run)
    if pol is None:
        return
    st.markdown("##### What the policy answers")
    v = aa.policy_view(pol, 0.0, 80.0, 1000.0)
    if pol.kind == "finite":
        color = series_color("candidate")                       # points, not bars: Q has no natural zero
        fig = go.Figure(go.Scatter(x=aa.STATE_LABELS, y=v["q"], mode="markers+text", cliponaxis=False, hovertemplate="%{x}: %{y:.4g}<extra></extra>",
                                   marker=dict(size=[16 if k == v["chosen"] else 11 for k in range(8)], color=[color if k == v["chosen"] else "rgba(140,155,175,0.7)" for k in range(8)]),
                                   text=["applied" if k == v["chosen"] else "" for k in range(8)], textposition="top center"))
        style_figure(fig, height=250, x_title="Switching state (s_a s_b s_c)", y_title="Q(s, a)", legend=False)
        low, high = min(v["q"]), max(v["q"])
        fig.update_yaxes(range=[low - 0.15 * (high - low), high + 0.35 * (high - low)])
        note = f"The torque reference jumps from 0 to 80 N·m at 1000 rpm. The agent applies the state with the largest Q, {aa.STATE_LABELS[v['chosen']]}. Compare with the costs of the FCS-MPC in the tab Cost and MPC."
    else:
        fig = go.Figure()
        for key, role in (("u_d", "electrical"), ("u_q", "mechanical")):
            fig.add_trace(go.Scatter(x=v["torque_ref"], y=v[key], mode="lines", name=key, line=dict(width=2, color=series_color(role))))
        style_figure(fig, height=270, x_title="Torque reference (N·m)", y_title="Voltage (V)")
        note = "The voltage that the policy asks for when the reference jumps from 0 N·m to the value of the axis, at 1000 rpm."
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"ac_policy_{run.run_id}")
    st.caption(note)
    gains = aa.linear_gains(pol)
    if gains is not None:
        st.markdown("**The gains of the linear policy** (inputs scaled to about ±1)")
        st.dataframe(gains, hide_index=True, width="stretch", height=35 * (len(gains) + 1) + 3, column_config={c: st.column_config.NumberColumn(format="%.3g") for c in gains.columns if c != "Input"})


def signals_chart(shown: dict, key: str) -> None:
    """One column per controller, the same scales in each row."""
    rows = (("Torque (N·m)", (("torque", "torque"),), "torque_ref"), ("i_d (A)", (("i_d", "i_d"),), "i_d_ref"), ("i_q (A)", (("i_q", "i_q"),), "i_q_ref"), ("Voltage (V)", (("u_d", "u_d"), ("u_q", "u_q")), None))
    fig = make_subplots(rows=len(rows), cols=len(shown), shared_xaxes=True, vertical_spacing=0.045, horizontal_spacing=0.035, subplot_titles=list(shown))
    named = set()
    for col, (name, res) in enumerate(shown.items(), 1):
        s = res["signals"]
        t = [(k + 1) * res.get("t_s", 5e-5) * 1e3 for k in range(len(s["torque"]))]
        for row, (title, curves, ref) in enumerate(rows, 1):
            for n, (k, label) in enumerate(curves):
                volt = row == len(rows)
                color = series_color(("electrical", "mechanical")[n]) if volt else series_color(COLORS.get(name, "electrical"))
                fig.add_trace(go.Scatter(x=t, y=s[k], mode="lines", name=label if volt else f"{name}: {label}", showlegend=volt and label not in named, legendgroup=label, line=dict(width=1.3 if volt else 1.8, color=color)), row=row, col=col)
                named |= {label} if volt else set()
            if ref:
                fig.add_trace(go.Scatter(x=t, y=s[ref], mode="lines", name="reference", showlegend="reference" not in named, legendgroup="reference", line=dict(width=1.4, dash="dash", color=series_color("reference"))), row=row, col=col)
                named.add("reference")
            if col == 1:
                fig.update_yaxes(title_text=title, row=row, col=1)
        fig.update_xaxes(title_text="Time (ms)", row=len(rows), col=col)
    style_figure(fig, height=720)
    fig.update_layout(margin=dict(t=58), legend=dict(y=1.045))
    for row, (_, curves, ref) in enumerate(rows, 1):
        v = [x for r in shown.values() for k in [c[0] for c in curves] + ([ref] if ref else []) for x in r["signals"][k] if x is not None]
        pad = 0.06 * ((max(v) - min(v)) or 1.0)
        fig.update_yaxes(range=[min(v) - pad, max(v) + pad], row=row)
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=key)


def benchmark() -> None:
    rs = aa.runs()
    run = next((r for r in rs if r.run_id == st.session_state.get("ac_run")), rs[0] if rs else None)
    if run is None:
        st.info("No simulation has been executed for this configuration.", icon=":material/info:")
        return
    b = aa.benchmark(run)
    if b is None:
        st.info(f"Run {run.run_id} has no benchmark (it did not finish training).", icon=":material/info:")
        return
    st.markdown(f"##### {run.run_id} — the same motor, inverter, torque steps and cost for every controller")
    st.latex(aa.StageCost(**b["cost"]).latex("finite" if run.metrics.get("algorithm") == "dqn" else "continuous"))
    c1, c2, c3 = st.columns([1.3, 0.7, 2])
    motor = c1.selectbox("Motor", aa.MOTORS, format_func=lambda m: m[0].upper() + m[1:], key="ac_motor", help="The controllers do not know that the motor changed: nobody is retrained or retuned.")
    speed = c2.selectbox("Speed (rpm)", list(aa.SPEEDS), index=1, format_func=lambda x: f"{x:g}", key="ac_speed")
    every = aa.signals(b, motor, speed)
    agent = next(iter(every))
    names = c3.multiselect("Signals of", list(every), default=[aa.PAIR[agent], agent], key=f"ac_signals_{run.run_id}")
    if names:
        signals_chart({n: every[n] for n in names}, key=f"ac_chart_{run.run_id}")
        trips = [n for n in names if every[n]["outcome"] != "completed"]
        st.caption("Dashed: the reference. One column per controller, the same scales."
                   + (f" Stopped by an overcurrent trip: {', '.join(trips)}." if trips else "")
                   + (" The current reference is not in this cost: a difference with it is not an error." if not b["cost"]["current"] else "")
                   + (" The reference is turned into currents with the nominal motor: with a saturated axis the torque misses it also when the currents are right." if "saturated" in motor else ""))
    else:
        st.info("Choose at least one controller to see its signals.", icon=":material/info:")
    st.dataframe(aa.summary_table(b, motor), hide_index=True, width="stretch",
                 column_config={"Mean cost": st.column_config.NumberColumn(format="%.4f"), "Steady torque error (N·m)": st.column_config.NumberColumn(format="%.2f"), "Settling (ms)": st.column_config.NumberColumn(format="%.2f"),
                                "Switching (kHz)": st.column_config.NumberColumn(format="%.1f"), "Copper loss (W)": st.column_config.NumberColumn(format="%.0f"), "Time per decision (µs)": st.column_config.NumberColumn(format="%.0f")})
    st.caption(f"Median of {len(aa.SPEEDS)} speeds, not ordered by result. Steady: second half of each {aa.SEGMENT_MS:g} ms step. Settling: until the torque stays within ±10 % of the rated torque. "
               "The MPCs predict with the nominal motor, which is their best case when the simulated motor is that one. Time per decision: Python on this PC, not an estimate for a board.")
    if st.button("Save policy candidate", key=f"ac_save_{run.run_id}", icon=":material/bookmark:"):
        art = ra.save_candidate(run)
        st.success(f"Saved next to the run ({art['path']}). Nothing was deployed.", icon=":material/check:")
    st.caption(ra.NOT_AUTHORIZED)
    provenance_table({"Run ID": run.run_id, "Algorithm": run.metrics.get("algorithm"), "Environment": run.metrics.get("env_id"), "Seed": run.seed,
                      "Configuration hash": run.config_hash, "Reproduce": run.command, "Status": b["status"]})
