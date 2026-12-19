"""Plan 2026-12-19, F4: open a page configured by the assistant.

The assistant (an examples card, a guide or a result card) asks for a page with an example or with the condition of a
finished run; the page, at the top of its render, writes the matching widget values into st.session_state (the same
widgets and the same validation a user's own edit goes through), shows the notice "Configured by the assistant: <title>"
with "Back to my values", and runs nothing. A page opened normally is untouched: without a request nothing is written,
so its defaults are the same. The URL may carry only an example id (?example=<id>), never values."""

from __future__ import annotations

import streamlit as st

KEY = "assistant_handoff"
PREV = "assistant_handoff_prev"
PAGES = ("dc_motor", "pmsm", "dcdc_converters", "vsc_dpc", "tuning_studio", "ai_diagnostics")
NOTICE = "Configured by the assistant: {title}. Nothing has been run: check the values and press the page's own run button."
NOTES = {"pmsm": "This page sweeps the current magnitude and compares MTPA with i_d = 0 on the stock motor; the example's current is one point of that sweep.",
         "tuning_studio": "Requirements of the example (checked on the result, not set on this page): {reqs}.",
         "compare": "The example compares {n} runs; the page is set to the first one. Change {what} and run again for the next."}


def _slider(key: str, value: float, lo: float, hi: float) -> dict:
    """The values of a slider_with_custom (components/inputs.py): the slider inside its range, the custom box outside it."""
    if lo <= value <= hi:
        return {f"{key}_slider": float(value), f"{key}_custom": False}
    return {f"{key}_slider": float(min(max(value, lo), hi)), f"{key}_custom": True, f"{key}_custom_input": float(value)}


def widget_values(page: str, sc: dict) -> dict:
    """Widget key -> value for one Scenario (as dict) on a page; {} when the page has nothing to set."""
    out: dict = {}
    if page == "dc_motor":
        out.update({"app_mode": "Single simulation", "dc_controller": sc.get("controller_type", "PI"), "dc_control_mode": "Speed (ω_ref)",
                    "dc_plant_mode": sc.get("plant_config_id", "dc_perm_ex_v2"), "dc_load_torque_nm": float(sc.get("load_torque_nm") or 0.0)})
        out.update(_slider("dc_omega_ref", float(sc.get("omega_ref_rad_s", 150.0)), 10.0, 350.0))
        out.update(_slider("dc_duration", float(sc.get("duration_s", 1.0)), 0.05, 2.0))
    elif page == "dcdc_converters":
        if sc.get("buck_vout_ref_v") is not None:
            out.update(_slider("buck_vref", float(sc["buck_vout_ref_v"]), 1.0, 95.0))
        if sc.get("buck_vin_v") is not None:
            out.update(_slider("buck_vin", float(sc["buck_vin_v"]), 12.0, 100.0))
        if sc.get("load_resistance_ohm") is not None:
            out.update(_slider("buck_load", float(sc["load_resistance_ohm"]), 1.0, 50.0))
        out.update(_slider("buck_duration", float(sc.get("duration_s", 0.05)), 0.005, 0.1))
        out["buck_step_on"] = sc.get("buck_load_step_ohm") is not None
        if out["buck_step_on"]:
            out["buck_step_ohm"] = float(sc["buck_load_step_ohm"])
            out["buck_step_t"] = float(sc.get("buck_load_step_time_s") or sc.get("duration_s", 0.05) / 2)
    elif page == "vsc_dpc":
        if sc.get("reference_magnitude_v") is not None:
            out.update(_slider("dpc_magnitude", float(sc["reference_magnitude_v"]), 10.0, 150.0))
        if sc.get("load_resistance_ohm") is not None:
            from driveflow.sim.vsc_system import MIN_STABLE_LOAD_RESISTANCE_OHM

            out.update(_slider("dpc_r_ohm", float(sc["load_resistance_ohm"]), float(MIN_STABLE_LOAD_RESISTANCE_OHM), 20.0))
        out.update(_slider("dpc_duration", float(sc.get("duration_s", 0.1)), 0.02, 1.0))
    elif page == "ai_diagnostics":
        out.update({"ia_domain": "dc_motor", "ia_source": "Generate a sample run", "ia_controller": sc.get("controller_type", "PI"),
                    "ia_control_mode": "Speed (ω_ref)", "ia_fault_type": sc.get("fault_type") or "healthy"})
        out.update(_slider("ia_omega_ref", float(sc.get("omega_ref_rad_s", 150.0)), 10.0, 350.0))
        out.update(_slider("ia_duration", float(sc.get("duration_s", 0.82)), 0.05, 2.0))
    return out


def for_example(ex: dict) -> tuple[dict, str]:
    """(widget values, extra note) of an example on its page."""
    page = ex["page"]
    if ex["kind"] == "tuning":
        o = ex["objective"]
        reqs = ", ".join(f"{r['metric']} {r['op']} {r['value']} {r['unit']}" for r in o["requirements"])
        return {"tun_system": "dc_motor_pi", "tun_method": o["algorithm"], "tun_evals": int(o["evaluations"]), "tun_seed": 0}, NOTES["tuning_studio"].format(reqs=reqs)
    rows = ex.get("scenarios") or [ex["params"]]
    note = NOTES.get(page, "") if page == "pmsm" else ""
    if len(rows) > 1:
        diff = sorted(k for k in rows[1] if rows[1][k] != rows[0].get(k))
        note = (note + " " if note else "") + NOTES["compare"].format(n=len(rows), what=", ".join(diff))
    return widget_values(page, rows[0]), note


def request(page: str, *, example: str | None = None, scenario: dict | None = None, title: str = "") -> None:
    """Called by the assistant's button; the page applies it on its next render."""
    st.session_state[KEY] = {"page": page, "example": example, "scenario": scenario, "title": title, "applied": False}


def _resolve(h: dict) -> tuple[dict, str, str] | None:
    from driveflow.assistant import examples as X
    from driveflow.datagen.scenario import Scenario

    if h.get("example"):
        ex = X.get(h["example"])
        if ex is None or not X.openable(ex):
            return None
        if ex["kind"] in ("scenario", "diagnosis"):
            X.scenarios(ex)  # the same validation as any Scenario (raises on an invalid one)
        vals, note = for_example(ex)
        return vals, note, ex["title"]["en"]
    sc = dict(h.get("scenario") or {})
    Scenario(scenario_id="handoff", **{k: v for k, v in sc.items() if k in Scenario.__dataclass_fields__ and k != "scenario_id"})
    return widget_values(h["page"], sc), "", h.get("title") or "a simulation from the chat"


def apply(page: str) -> None:
    """Top of a page's render: apply a pending request for this page once, then show its notice. Never runs anything."""
    ss = st.session_state
    qp = st.query_params.get("example")
    if qp and not ss.get(KEY):
        from driveflow.assistant import examples as X

        ex = X.get(qp)
        if ex and ex.get("page") == page:
            request(page, example=qp)
        del st.query_params["example"]
    h = ss.get(KEY)
    if not h or h.get("page") != page:
        return
    if not h["applied"]:
        try:
            got = _resolve(h)
        except Exception:  # noqa: BLE001 -- an invalid request changes nothing and says so
            got = None
        if got is None:
            ss.pop(KEY, None)
            st.warning("The assistant's configuration could not be applied to this page; your values are unchanged.", icon=":material/info:")
            return
        vals, note, title = got
        ss[PREV] = {k: (k in ss, ss.get(k)) for k in vals}
        for k, v in vals.items():
            ss[k] = v
        h.update(applied=True, note=note, title=title)
    with st.container(border=True, key="assistant_handoff_notice"):
        st.info(NOTICE.format(title=h["title"]) + (f" {h['note']}" if h.get("note") else ""), icon=":material/assistant:")
        if st.button("Back to my values", key="assistant_handoff_back", icon=":material/undo:"):
            for k, (had, v) in (ss.get(PREV) or {}).items():
                if had:
                    ss[k] = v
                else:
                    ss.pop(k, None)
            ss.pop(KEY, None)
            ss.pop(PREV, None)
            st.rerun()


def open_page(page: str, **kw) -> None:
    """The assistant's "Open in the page" button. A page without settings to carry (a guide's page) is only opened."""
    if page in PAGES and (kw.get("example") or kw.get("scenario")):
        request(page, **kw)
    try:
        st.switch_page(f"app_pages/{page}.py")
    except Exception:  # noqa: BLE001 -- outside the app's navigation (a view rendered alone): the request waits for the page
        st.caption("Open the page from the menu: it is configured and waiting.")
