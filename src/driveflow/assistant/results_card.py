"""Plan 2026-12-19, F3: the result of a finished job, in the chat. Deterministic, no LLM.

The card carries 1-2 SIMULATED plots (series from the run's own records, downsampled), the metrics computed in Python
with SPADE's definitions (validation.step_metrics: rise 10-90 %, settling in a declared 2 % band, overshoot in % of the
step, steady-state error over the last 10 % of the record), the peak current, the limits the run touched, and a 2-4
sentence summary written from the card's own numbers (so no number reaches the user without coming from the run)."""

from __future__ import annotations

import math
import re

import numpy as np

SOURCE = "the run's records + validation.step_metrics (SPADE's definitions; settling in a 2 % band)"
MAX_POINTS = 400
RPM_TO_RAD_S = 2 * math.pi / 60
BAND_PCT = 2  # validation.step_metrics default band (0.02), stated in the card
LABELS = {"runs": {"es": "Ver en Experiment Runs", "en": "See in Experiment Runs"},
          "open_page": {"es": "Abrir en la página", "en": "Open in the page"},
          "repeat": {"es": "Cambiar algo y repetir", "en": "Change something and repeat"}}
PAGE_OF = {"dc_perm_ex_v2": "dc_motor", "dc_pmg132_v2": "dc_motor", "dc_perm_ex_v1": "dc_motor", "dc_pmg132_v1": "dc_motor",
           "pmsm_v1": "pmsm", "buck_v1": "dcdc_converters", "vsc_dpc_v1": "vsc_dpc"}
METRIC_NAMES = {"rise_time": ("tiempo de subida (10–90 %)", "rise time (10–90 %)"),
                "settling_time": ("tiempo de establecimiento (banda de 2 %)", "settling time (2 % band)"),
                "overshoot": ("sobrepaso", "overshoot"), "steady_state_error": ("error en régimen", "steady-state error"),
                "final_value": ("valor final", "final value"), "reference": ("referencia", "reference"),
                "max_current": ("corriente máxima", "peak current"), "steady_current": ("corriente en régimen", "steady-state current"), "rms_error": ("error RMS (segunda mitad)", "RMS error (second half)")}
SUMMARY = {
    "es": {"lead": "Terminó la simulación {job} (resultados SIMULADOS).",
           "step": "{what} llegó a {final} con referencia de {ref}: subida en {rise}, establecimiento en {settle} (banda de 2 %) y sobrepaso de {os}.",
           "no_settle": "{what} llegó a {final} con referencia de {ref}; no se estableció dentro de la banda de 2 % antes del final.",
           "track": "El error RMS de seguimiento en la segunda mitad fue {rms}.",
           "current": "La corriente máxima fue {imax}{lim}.", "limits": "; tocó el límite de {lims}", "no_limits": ", sin tocar los límites de corriente ni de tensión",
           "more": "Hay {n} condiciones; la tarjeta muestra la primera y las métricas de cada una."},
    "en": {"lead": "Simulation {job} finished (SIMULATED results).",
           "step": "{what} reached {final} for a reference of {ref}: rise in {rise}, settling in {settle} (2 % band) and {os} overshoot.",
           "no_settle": "{what} reached {final} for a reference of {ref}; it did not settle within the 2 % band before the end.",
           "track": "The RMS tracking error over the second half was {rms}.",
           "current": "The peak current was {imax}{lim}.", "limits": "; it touched the {lims} limit", "no_limits": ", without touching the current or voltage limits",
           "more": "There are {n} conditions; the card shows the first one and the metrics of each."},
}
WHAT = {"speed": ("La velocidad", "The speed"), "i_q": ("La corriente i_q", "The current i_q"), "voltage": ("La tensión de salida", "The output voltage")}
FAILED = {"es": "La simulación {job} falló y no hay resultados; el detalle quedó registrado. Puedes cambiar algo y repetir.",
          "en": "Simulation {job} failed and there are no results; the detail was logged. You can change something and repeat."}


def fmt(v: float) -> str:
    """Three significant digits; the summary and the card lines use this same text, so they hold the same numbers."""
    if v is None:
        return "—"
    if v == 0:
        return "0"
    return f"{v:.3g}" if abs(v) < 1e4 else f"{v:.0f}"


def _down(t, *ys) -> tuple:
    n = len(t)
    idx = np.linspace(0, n - 1, min(n, MAX_POINTS)).astype(int) if n else np.array([], dtype=int)
    return [float(t[i]) for i in idx], [[float(y[i]) for i in idx] for y in ys]


def _dc_limits(condition: dict) -> dict:
    from driveflow.datagen import runner
    from driveflow.sim.motors.dc_permanently_excited_motor import DcPermanentlyExcitedMotor

    base = runner.PMG132_LIMITS if "pmg132" in condition.get("plant_config_id", "") else DcPermanentlyExcitedMotor._default_limits
    return {**base, **(condition.get("dc_limit_overrides") or {})}


def _step(t, y, ref, y0) -> dict | None:
    from driveflow.validation.step_metrics import step_response_metrics

    if ref == y0:
        return None
    return step_response_metrics(t, y, ref=ref, y0=y0, band=BAND_PCT / 100).as_dict()


def metrics_of(df, condition: dict) -> dict:
    """{metric: {"value", "unit"}} plus "limits_touched" and the plot series, for one condition's records."""
    plant = condition.get("plant_config_id", "dc_perm_ex_v1")
    t = df["timestamp_s"].to_numpy()
    out: dict = {"metrics": {}, "limits_touched": [], "plots": [], "what": None}
    m = out["metrics"]

    def put_step(kind, y, ref, unit):
        s = _step(t, y, ref, float(y[0]))
        m["final_value"] = {"value": float(np.mean(y[int(len(y) * 0.9):])), "unit": unit}
        m["reference"] = {"value": float(ref), "unit": unit}
        out["what"] = kind
        if s:
            m["rise_time"] = {"value": s["rise_time_s"], "unit": "s"}
            m["settling_time"] = {"value": s["settling_time_s"], "unit": "s", "criterion": f"{BAND_PCT} % band"}
            m["overshoot"] = {"value": s["overshoot_pct"], "unit": "%"}
            m["steady_state_error"] = {"value": s["steady_state_error"], "unit": unit}

    if plant.startswith("dc_"):
        w, i = df["rpm"].to_numpy() * RPM_TO_RAD_S, df["current_r"].to_numpy()
        ref = float(condition.get("omega_ref_rad_s", 150.0))
        put_step("speed", w, ref, "rad/s")
        m["max_current"] = {"value": float(np.max(np.abs(i))), "unit": "A"}
        m["steady_current"] = {"value": float(np.mean(i[int(len(i) * 0.9):])), "unit": "A"}
        lim = _dc_limits(condition)
        if np.max(np.abs(i)) >= 0.99 * lim["i"]:
            out["limits_touched"].append(f"current {fmt(lim['i'])} A")
        if "voltage_v" in df and np.max(np.abs(df["voltage_v"].to_numpy())) >= 0.99 * lim["u"]:
            out["limits_touched"].append(f"voltage {fmt(lim['u'])} V")
        tt, (ws, refs, cur) = _down(t, w, np.full_like(w, ref), i)
        out["plots"] = [{"title": "Speed (SIMULATED)", "x": tt, "x_label": "time (s)", "y_label": "speed (rad/s)", "series": {"speed": ws, "reference": refs}},
                        {"title": "Armature current (SIMULATED)", "x": tt, "x_label": "time (s)", "y_label": "current (A)", "series": {"current": cur}}]
    elif plant == "pmsm_v1":
        iq, iqr, idd = df["i_q"].to_numpy(), df["i_q_ref"].to_numpy(), df["i_d"].to_numpy()
        put_step("i_q", iq, float(iqr[-1]), "A")
        m["max_current"] = {"value": float(np.max(np.hypot(iq, idd))), "unit": "A"}
        tt, (a, b, c) = _down(t, iq, iqr, idd)
        out["plots"] = [{"title": "dq currents (SIMULATED)", "x": tt, "x_label": "time (s)", "y_label": "current (A)", "series": {"i_q": a, "i_q reference": b, "i_d": c}}]
    elif plant == "buck_v1":
        v, ref, il = df["buck_v_out"].to_numpy(), df["buck_v_ref"].to_numpy(), df["buck_i_l"].to_numpy()
        put_step("voltage", v, float(ref[0]), "V")
        m["max_current"] = {"value": float(np.max(np.abs(il))), "unit": "A"}
        tt, (a, b, c) = _down(t, v, ref, il)
        out["plots"] = [{"title": "Output voltage (SIMULATED)", "x": tt, "x_label": "time (s)", "y_label": "voltage (V)", "series": {"v_out": a, "reference": b}},
                        {"title": "Inductor current (SIMULATED)", "x": tt, "x_label": "time (s)", "y_label": "current (A)", "series": {"i_L": c}}]
    elif plant == "vsc_dpc_v1":
        h = len(df) // 2
        vr, vi, rr, ri = (df[c].to_numpy() for c in ("vc_real", "vc_imag", "v_ref_real", "v_ref_imag"))
        err = np.hypot(vr[h:] - rr[h:], vi[h:] - ri[h:])
        m["rms_error"] = {"value": float(np.sqrt(np.mean(err ** 2))), "unit": "V"}
        m["reference"] = {"value": float(np.hypot(rr[-1], ri[-1])), "unit": "V"}
        tt, (a, b) = _down(t, vr, rr)
        out["plots"] = [{"title": "Capacitor voltage, real part (SIMULATED)", "x": tt, "x_label": "time (s)", "y_label": "voltage (V)", "series": {"v_c": a, "reference": b}}]
    return out


def _q(x: dict | None) -> str:
    if not x or x.get("value") is None:
        return "—"
    return f"{fmt(x['value'])} {x['unit']}".replace(" %", " %")


def lines_of(r: dict, lang: str) -> list:
    i = 0 if lang == "es" else 1
    return [f"{METRIC_NAMES[k][i]}: {_q(v)}" for k, v in r["metrics"].items()] + \
           ([f"{'límites tocados' if lang == 'es' else 'limits touched'}: {', '.join(r['limits_touched'])}"] if r["limits_touched"] else [])


def summary(r: dict, lang: str, n_conditions: int = 1, job: str = "") -> str:
    T, m, i = SUMMARY[lang], r["metrics"], (0 if lang == "es" else 1)
    out = [T["lead"].format(job=job).replace("  ", " ")]
    if r["what"]:
        what = WHAT[r["what"]][i]
        if m.get("settling_time", {}).get("value") is None and "rise_time" in m:
            out.append(T["no_settle"].format(what=what, final=_q(m["final_value"]), ref=_q(m["reference"])))
        elif "rise_time" in m:
            out.append(T["step"].format(what=what, final=_q(m["final_value"]), ref=_q(m["reference"]), rise=_q(m["rise_time"]),
                                        settle=_q(m["settling_time"]), os=_q(m["overshoot"])))
    if "rms_error" in m:
        out.append(T["track"].format(rms=_q(m["rms_error"])))
    if "max_current" in m:
        lim = T["limits"].format(lims=", ".join(r["limits_touched"])) if r["limits_touched"] else (T["no_limits"] if r["what"] == "speed" else "")
        out.append(T["current"].format(imax=_q(m["max_current"]), lim=lim))
    if n_conditions > 1 and len(out) < 4:
        out.append(T["more"].format(n=n_conditions))
    return " ".join(x.strip() for x in out if x.strip())


def card(job_id: str, run, conditions: list, lang: str) -> dict:
    """The result card of a finished run: conditions = [(condition, dataframe or None, error or None)]."""
    from driveflow.assistant import defining

    ok = [(c, df) for c, df, err in conditions if df is not None]
    if not ok:
        return {"tool": "result", "title": f"No results: job {job_id}", "source": SOURCE, "lines": [], "metrics": {}, "plots": [],
                "summary": FAILED[lang].format(job=job_id), "actions": actions(job_id, None, lang)}
    first_c, first_df = ok[0]
    r = metrics_of(first_df, first_c)
    lines = lines_of(r, lang)
    for k, (c, df) in enumerate(ok[1:], 2):
        lines.append(f"— {k}: " + "; ".join(lines_of(metrics_of(df, c), lang)))
    plant = first_c.get("plant_config_id", "")
    name = defining.PLANT_NAMES.get(plant, (plant, plant))[1].removeprefix("of the ").removeprefix("of ")
    origin = getattr(run, "origin", None) or "SIMULATED"  # the run's provenance label (SIMULATED · AI-PLANNED from the assistant)
    return {"tool": "result", "title": f"Result ({origin}): {name} ({first_c.get('controller_type', '')}), job {job_id}, run {getattr(run, 'run_id', '')}",
            "source": SOURCE, "lines": lines, "metrics": r["metrics"], "limits_touched": r["limits_touched"], "plots": r["plots"],
            "summary": summary(r, lang, len(ok), job_id), "page": PAGE_OF.get(plant), "condition": first_c, "actions": actions(job_id, first_c, lang)}


def actions(job_id: str, condition: dict | None, lang: str) -> list:
    out = [{"kind": "runs", "label": LABELS["runs"][lang]}]
    if condition and PAGE_OF.get(condition.get("plant_config_id", "")):
        out.append({"kind": "open_page", "page": PAGE_OF[condition["plant_config_id"]], "scenario": condition, "label": LABELS["open_page"][lang]})
    out.append({"kind": "repeat", "job": job_id, "label": LABELS["repeat"][lang]})
    return out


def numbers_outside(text: str, c: dict) -> list:
    """Numbers of a text that are not in the card's lines or title (the Ledger rule for the summary)."""
    shown = " ".join(c.get("lines", [])) + " " + c.get("title", "")
    have = set(re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", shown))
    return [n for n in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", text) if n not in have]


def from_job(job_id: str, lang: str) -> dict:
    """The result card of a finished job, read from the job service and the run's artifacts."""
    import pandas as pd

    from driveflow.jobs.service import JobService

    svc = JobService()
    job = svc.get(job_id)
    run = svc.run_for(job)
    conds = []
    for c in (run.conditions if run is not None else []):
        if c["status"] != "ok":
            conds.append((c.get("condition") or {}, None, c.get("error")))
            continue
        conds.append((c["condition"], pd.read_parquet(svc.store.artifact_path({"path": c["artifact"]})), None))
    return card(job_id, run, conds, lang)
