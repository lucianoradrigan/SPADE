"""The assistant says when the values of a page are not like those of a real machine (request of Luciano, 2026-12-29).

A page calls ``apply_pending(page)`` before its widgets and ``watch(...)`` once it has their values. The floating panel
(components/assistant_dock.py) shows the findings of driveflow.realism with two answers: use the suggested values, or keep
one's own. Nothing here disables a button or changes a run: the values only change when the user accepts the suggestion."""

from __future__ import annotations

import hashlib
import json

import streamlit as st

from driveflow import realism

REPORT, KEPT, PENDING = "unusual_values", "unusual_values_kept", "unusual_values_pending"

#: page -> field -> (widget key, factor from SI to the widget, smallest and largest value the widget takes); a fifth item
#: gives the range of a slider_with_custom
WIDGETS = {
    "dc_motor": {
        "r_a": ("dc_r_a", 1, 0.001, None), "l_a": ("dc_l_a", 1, 1e-6, None), "psi_e": ("dc_psi_e", 1, 0.01, None), "j_rotor": ("dc_j_rotor", 1, 1e-5, None),
        "supply": ("dc_supply_v", 1, 1.0, None), "load_torque": ("dc_load_torque_nm", 1, 0.0, None),
        "u_n": ("dc_dc_nominal_overrides_u", 1, 0.0, None), "i_n": ("dc_dc_nominal_overrides_i", 1, 0.0, None), "omega_n": ("dc_dc_nominal_overrides_omega", 1, 0.0, None),
        "torque_n": ("dc_dc_nominal_overrides_torque", 1, 0.0, None),
        "omega_ref": ("dc_omega_ref", 1, None, None, (10.0, 350.0)), "torque_ref": ("dc_torque_ref", 1, None, None, (0.0, 38.0)),
    },
    "dc_flow": {
        "r_a": ("flow_r_a", 1, 0.001, None), "l_a": ("flow_l_a", 1, 1e-6, None), "psi_e": ("flow_psi_e", 1, 0.01, None),
        "omega_ref": ("flow_add_speed", 1, None, None, (10.0, 350.0)), "torque_ref": ("flow_add_torque", 1, None, None, (0.0, 38.0)),
    },
    "pmsm": {
        "p": ("pmsm_p", 1, 1, None), "l_d": ("pmsm_l_d", 1, 1e-6, None), "l_q": ("pmsm_l_q", 1, 1e-6, None), "r_s": ("pmsm_r_s", 1, 0.001, None),
        "psi_p": ("pmsm_psi_p", 1, 0.001, None), "supply": ("pmsm_u_supply", 1, 1.0, None), "j_rotor": ("pmsm_j_rotor", 1, 1e-5, None),
    },
    "dcdc_converters": {
        "vin": ("buck_vin", 1, None, None, (12.0, 100.0)), "vout": ("buck_vref", 1, None, None, (1.0, 95.0)), "r": ("buck_load", 1, None, None, (1.0, 50.0)),
        "r_step": ("buck_step_ohm", 1, 1.0, 50.0), "l": ("buck_l_uh", 1e6, 1.0, 10_000.0), "c": ("buck_c_uf", 1e6, 1.0, 10_000.0), "r_l": ("buck_rl", 1, 0.0, 5.0),
    },
    "vsc_dpc": {"omega": ("dpc_omega", 1, None, None, (50.0, 700.0)), "v_ref": ("dpc_magnitude", 1, None, None, (10.0, 150.0))},
}

WORDS = {
    "en": {"title": "These values are not very realistic", "one": "This value is not very realistic", "intro": "You can run it anyway: nothing is blocked.",
           "usual": "usual", "suggest": "Suggested values, that fit together", "apply": "Use suggested values", "keep": "Keep my values", "sources": "Sources"},
    "es": {"title": "Estos valores son poco realistas", "one": "Este valor es poco realista", "intro": "Puedes simular igual: nada se bloquea.",
           "usual": "habitual", "suggest": "Valores sugeridos, coherentes entre sí", "apply": "Usar los valores sugeridos", "keep": "Seguir con los míos", "sources": "Fuentes"},
}


def widget_values(form: str, suggested: dict) -> dict:
    """Session-state entries that put the suggested values (SI) in the widgets of a form."""
    from driveflow.viz.handoff import _slider

    out = {}
    for field, x in suggested.items():
        key, k, lo, hi, *span = WIDGETS[form][field]
        v = float(x) * k
        v = v if lo is None else max(v, lo)
        v = v if hi is None else min(v, hi)
        if span:
            out.update(_slider(key, v, *span[0]))
        else:
            out[key] = int(round(v)) if key == "pmsm_p" else round(v, 12)
    return out


def apply_pending(page: str) -> None:
    """Top of a page's render, before its widgets: the suggestion that the user accepted in the panel."""
    p = st.session_state.get(PENDING)
    if p and p["page"] == page:
        st.session_state.pop(PENDING)
        for k, v in p["values"].items():
            st.session_state[k] = v


def watch(page: str, plant: str, params: dict, form: str | None = None) -> realism.Report:
    """Check the values that the page holds now; the panel shows what is found. The values are in SI units."""
    ss = st.session_state
    report = realism.check(plant, params)
    if not report:
        ss.pop(REPORT, None)
        return report
    used = sorted({f for x in report.findings for f in x.fields})
    key = hashlib.sha256(json.dumps([page, plant, [x.rule for x in report.findings], [params.get(f) for f in used]]).encode()).hexdigest()[:12]
    ss[REPORT] = {"page": page, "plant": plant, "form": form or page, "report": report, "params": dict(params), "key": key}
    st.caption(f":material/info: {'Unusual value' if len(report.findings) == 1 else 'Unusual values'}: "
               + "; ".join(d["what"] for d in realism.describe(plant, report, params)["items"]) + ". The run is not blocked.")
    return report


def current(ss, page: str) -> dict | None:
    """The report of this page, unless the user already chose to keep these values."""
    r = ss.get(REPORT)
    return r if r and r["page"] == page and r["key"] not in (ss.get(KEPT) or []) else None


def content(r: dict, lang: str) -> dict:
    """What the panel shows: every number comes from the report, every word from the configuration or from WORDS."""
    w = WORDS.get(lang, WORDS["en"])
    d = realism.describe(r["plant"], r["report"], r["params"], lang)
    return {"kind": "unusual", "title": w["one"] if len(d["items"]) == 1 else w["title"], "text": w["intro"], "steps": [], "explore": [], "summary": "",
            "findings": [{"what": i["what"], "usual": f"{w['usual']}: {i['usual']}", "why": i["why"], "level": i["level"]} for i in d["items"]],
            "suggested": [{"label": s["label"], "current": s["current"], "value": s["suggested"]} for s in d["suggested"]], "suggest_title": w["suggest"],
            "sources_title": w["sources"], "sources": d["sources"], "labels": {"apply": w["apply"], "keep": w["keep"]}, "report_key": r["key"]}


def keep(ss, key: str) -> None:
    ss[KEPT] = [*(ss.get(KEPT) or []), key][-50:]


def accept(ss, r: dict) -> None:
    ss[PENDING] = {"page": r["page"], "values": widget_values(r["form"], r["report"].suggested)}
