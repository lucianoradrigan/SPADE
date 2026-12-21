"""The values that define an experiment (Luciano, 2026-12-07, decision 4 of AI-N55 v2).

When a request gives no values and the plant has coherent defaults, the assistant proposes with them, marked, and in
the same message names the 2-3 values that define the experiment and asks whether to change them. The sentence and its
card are written here, by SPADE, from the draft and from the code's own defaults (never from the model's text).
PMSM's current reference has no default: that request is asked, not proposed (no entry is needed for it)."""

from __future__ import annotations

import re

import dataclasses

#: per plant, the fields that define an experiment, in the order they are named
DEFINING = {
    "dc_perm_ex_v2": ("omega_ref_rad_s", "duration_s", "load_torque_nm"),
    "dc_pmg132_v2": ("omega_ref_rad_s", "duration_s", "load_torque_nm"),
    "buck_v1": ("buck_vout_ref_v", "load_resistance_ohm", "duration_s"),
    "vsc_dpc_v1": ("reference_magnitude_v", "load_resistance_ohm", "duration_s"),
    "pmsm_v1": ("pmsm_current_ref_a", "duration_s"),
}
LABELS = {
    "omega_ref_rad_s": ("velocidad de referencia", "speed reference"),
    "duration_s": ("duración", "duration"),
    "load_torque_nm": ("par de carga adicional", "added load torque"),
    "buck_vout_ref_v": ("tensión de salida de referencia", "output voltage reference"),
    "load_resistance_ohm": ("resistencia de carga", "load resistance"),
    "reference_magnitude_v": ("amplitud de la tensión de referencia", "reference voltage magnitude"),
    "pmsm_current_ref_a": ("corriente de referencia", "current reference"),
}
UNITS = {"N*m": "N·m", "ohm": "Ω"}
LEAD = {"es": "Valores que definen el experimento: {items}. ¿Quieres cambiar alguno?",
        "en": "Values that define the experiment: {items}. Do you want to change any of them?"}
DEFAULT_MARK = {"es": "por defecto", "en": "default"}


def code_default(plant: str, name: str) -> tuple | None:
    """(value, unit, source) of a field the user did not give, read from the code that applies it."""
    from driveflow.datagen.scenario import Scenario

    fields = {f.name: f.default for f in dataclasses.fields(Scenario)}
    if name in ("omega_ref_rad_s", "duration_s"):
        return fields[name], {"omega_ref_rad_s": "rad/s", "duration_s": "s"}[name], "Scenario field default"
    if name == "load_torque_nm":
        return 0.0, "N*m", "runner: no added load torque (the stock load model only)"
    if name == "buck_vout_ref_v":
        from driveflow.datagen import runner

        return runner.BUCK_DEFAULT_VOUT_REF_V, "V", "runner.BUCK_DEFAULT_VOUT_REF_V"
    if name == "load_resistance_ohm" and plant == "buck_v1":
        from driveflow.sim.buck_system import BuckParams

        return BuckParams().load_resistance_ohm, "ohm", "sim/buck_system.BuckParams"
    if name == "load_resistance_ohm" and plant == "vsc_dpc_v1":
        from driveflow.datagen import runner

        return runner._VSC_R_OHM, "ohm", "runner._VSC_R_OHM (the DPC training load)"
    if name in ("reference_magnitude_v", "reference_omega_rad_s") and plant == "vsc_dpc_v1":
        from driveflow.control.dpc.reference import RotatingReference

        attr, unit = {"reference_magnitude_v": ("magnitude_v", "V"), "reference_omega_rad_s": ("omega_rad_s", "rad/s")}[name]
        return getattr(RotatingReference(), attr), unit, "control/dpc/reference.RotatingReference"
    if name == "buck_vin_v" and plant == "buck_v1":
        from driveflow.sim.buck_system import BuckParams

        return BuckParams().v_in_v, "V", "sim/buck_system.BuckParams"
    return None


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def values(draft) -> list:
    """[(field, shown value, unit, is_default, source)] for the plant of the draft; [] if a defining value is unknown."""
    out = []
    for name in DEFINING.get(draft.plant or "", ()):
        vs = draft.vary.get(name)
        v = draft.base.get(name) or draft.preset.get(name)
        if vs:
            out.append((name, ", ".join(_fmt(x.value) for x in vs), vs[0].unit, False, "user (sweep)"))
        elif v is not None and v.value is not None and v.origin != "default":
            out.append((name, _fmt(v.value), v.unit, False, v.source))
        else:
            d = code_default(draft.plant, name)
            if d is None:
                return []
            out.append((name, _fmt(d[0]), d[1], True, d[2]))
    return out


def sentence_and_card(draft, lang: str) -> tuple[str, dict] | None:
    """The sentence and the card, or None when every defining value came from the user (nothing to ask)."""
    vals = values(draft)
    if not vals or not any(x[3] for x in vals):
        return None
    i = 0 if lang == "es" else 1
    items = ", ".join(f"{LABELS[n][i]} {v} {UNITS.get(u, u)}".rstrip() + (f" ({DEFAULT_MARK[lang]})" if d else "") for n, v, u, d, _s in vals)
    card = {"tool": "defining", "title": "Values that define this experiment", "source": "the draft and SPADE's defaults (code)",
            "lines": [f"{n} = {v} {u or ''}".rstrip() + (f" (SPADE default: {s})" if d else f" ({s})") for n, v, u, d, s in vals]}
    return LEAD[lang].format(items=items), card


# ------------------------------------------------------------------------- plan 2026-12-19 (F2): the proposal template
#: what the user reads as the origin of each value (D3 of 2026-12-19: "tú" / "nominal" / "por defecto")
MARK = {"user": {"es": "tú", "en": "you"}, "example": {"es": "del ejemplo", "en": "from the example"},
        "suggested": {"es": "sugerido por SPADE", "en": "suggested by SPADE"}, "nominal": {"es": "nominal", "en": "nominal"},
        "default": {"es": "por defecto", "en": "default"}, "assumed": {"es": "supuesto", "en": "assumed"}}
PLANT_NAMES = {"dc_perm_ex_v2": ("del motor DC (v2)", "of the DC motor (v2)"), "dc_pmg132_v2": ("del motor DC PMG 132 (v2)", "of the PMG 132 DC motor (v2)"),
               "pmsm_v1": ("del PMSM", "of the PMSM"), "buck_v1": ("del convertidor buck", "of the buck converter"),
               "vsc_dpc_v1": ("del convertidor VSC", "of the VSC converter")}
#: round 2026-12-21: a request that names no plant is answered with SPADE's options of the kind it names (no model call)
SHORT_NAMES = {"dc_perm_ex_v2": ("el motor DC", "the DC motor"), "dc_pmg132_v2": ("el motor DC PMG 132", "the PMG 132 DC motor"),
               "pmsm_v1": ("el PMSM", "the PMSM"), "buck_v1": ("el convertidor buck", "the buck converter"),
               "vsc_dpc_v1": ("el convertidor VSC con DPC", "the VSC converter with DPC")}
_CONVERTER_WORD = re.compile(r"\b(convertidor\w*|converter\w*|inversor\w*|inverter\w*|electr[oó]nica\s+de\s+potencia|power\s+electronics)\b", re.I)
_MOTOR_WORD = re.compile(r"\b(motor\w*|drive\w*|accionamiento\w*|m[aá]quina\w*|machine\w*)\b", re.I)
WHICH_PLANT = {"es": "Te propongo los valores cuando me digas cuál; los que no me des van por defecto y marcados. ¿Cuál quieres simular: {opts}?",
               "en": "I will propose the values once you say which one; the ones you don't give are default and marked. Which one do you want to simulate: {opts}?"}


def which_plant_ids(text: str) -> list:
    """SPADE's plants of the kind the text names (all of them when it names none)."""
    if _CONVERTER_WORD.search(text or "") and not _MOTOR_WORD.search(text or ""):
        ids = ["buck_v1", "vsc_dpc_v1"]
    elif _MOTOR_WORD.search(text or "") and not _CONVERTER_WORD.search(text or ""):
        ids = ["dc_perm_ex_v2", "dc_pmg132_v2", "pmsm_v1"]
    else:
        ids = list(SHORT_NAMES)
    return ids


def which_plant_text(text: str, lang: str) -> str:
    """The question that lists SPADE's plants of the kind the text names (all of them when it names none)."""
    i = 0 if lang == "es" else 1
    ids = which_plant_ids(text)
    names = [SHORT_NAMES[p][i] for p in ids]
    opts = ", ".join(names[:-1]) + (" o " if lang == "es" else " or ") + names[-1]
    return WHICH_PLANT[lang].format(opts=opts)


CONTROLLER_NAMES = {"FOC_MTPA": ("FOC con MTPA", "FOC with MTPA"), "FOC_naive": ("FOC con i_d = 0", "FOC with i_d = 0")}
NOMINAL_SOURCE = ("nominal", "rated", "datasheet")
TEMPLATE = {
    "es": {"lead": "Te propongo esta simulación {plant} con {ctrl} (resultados SIMULADOS):", "how": "Para lanzarla, pulsa Run o responde «sí».",
           "ask": "¿La dejo así o cambias algún valor?", "ask_all_user": "¿La lanzo así?", "pct": "{v} % del par nominal"},
    "en": {"lead": "I propose this simulation {plant} with {ctrl} (SIMULATED results):", "how": "To launch it, press Run or answer yes.",
           "ask": "Keep it like this, or change any value?", "ask_all_user": "Shall I launch it like this?", "pct": "{v} % of the rated torque"},
}


def _kind(v, is_default: bool, source: str) -> str:
    if is_default:
        return "nominal" if any(w in (source or "").lower() for w in NOMINAL_SOURCE) else "default"
    origin = getattr(v, "origin", "user")
    if origin == "suggested":
        return "example" if "configs/examples.yaml" in (getattr(v, "source", "") or "") else "suggested"
    return origin if origin in MARK else "user"


def marked_values(draft) -> list:
    """[(field, shown value, unit, kind)] of the values that define the experiment; [] when one has no value at all."""
    out = []
    for name in DEFINING.get(draft.plant or "", ()):
        vs = draft.vary.get(name)
        v = draft.base.get(name) or draft.preset.get(name)
        if vs:
            out.append((name, ", ".join(_fmt(x.value) for x in vs), vs[0].unit, _kind(vs[0], False, "")))
        elif v is not None and v.value is not None and v.origin != "default":
            out.append((name, _fmt(v.value), v.unit, _kind(v, False, v.source)))
        else:
            d = code_default(draft.plant, name)
            if d is None:
                return []
            out.append((name, _fmt(d[0]), d[1], _kind(None, True, d[2])))
    return out


#: Luciano 2026-12-21 (D3): the basis SPADE read a VSC voltage on, when the user did not give it
BASIS_MARK = {"es": "leída como amplitud del vector de referencia |v_ref|, la base que usa SPADE; dime si era eficaz (RMS) o de línea",
              "en": "read as the magnitude of the reference vector |v_ref|, the basis SPADE uses; tell me if it was RMS or line"}


def proposal_text(draft, lang: str, context: str = "", basis_assumed: bool = False) -> str | None:
    """The deterministic text of a proposal: an optional context sentence (the model's), the values with their human name,
    unit and origin mark, how to confirm, and one short question. None when the plant has no template."""
    vals = marked_values(draft)
    if not vals:
        return None
    from driveflow.assistant import field_names

    i, t = (0 if lang == "es" else 1), TEMPLATE[lang]
    plant = PLANT_NAMES.get(draft.plant, (f"de {draft.plant}", f"of {draft.plant}"))[i]
    ctrl = draft.controller_type or ""
    ctrl = CONTROLLER_NAMES.get(ctrl, (ctrl, ctrl))[i]
    if not ctrl:
        # round 2026-12-20: no controller chosen, the plant's default one is simulated; it is named and marked (D3), never left
        # blank ("with  (SIMULATED results)")
        used = next((d for d in draft.status().get("defaults_used", []) if d.get("field") == "controller_type"), None)
        name = str(used["value"]) if used and used.get("value") else ""
        shown = CONTROLLER_NAMES.get(name, (name, name))[i]
        ctrl = (f"el controlador por defecto, {shown}" if lang == "es" else f"the default controller, {shown}") if name else ""
    rows = []
    for n, v, u, k in vals:
        if u == "%" and n == "load_torque_nm":
            shown = t["pct"].format(v=v)
        else:
            shown = f"{v} {UNITS.get(u, u) or ''}".rstrip()
        mark = MARK[k][lang]
        if basis_assumed and n == "reference_magnitude_v" and draft.plant == "vsc_dpc_v1":
            mark += "; " + BASIS_MARK[lang]
        rows.append(f"- {field_names.label(n, lang, unit=False)}: {shown} ({mark})")
    ask = t["ask_all_user"] if all(k == "user" for *_x, k in vals) and not basis_assumed else t["ask"]
    head = (context.strip() + "\n\n") if context.strip() else ""
    lead = t["lead"].format(plant=plant, ctrl=ctrl) if ctrl else t["lead"].replace(" con {ctrl}", "").replace(" with {ctrl}", "").format(plant=plant)
    return head + lead + "\n" + "\n".join(rows) + "\n\n" + t["how"] + " " + ask


def proposal_card(draft, lang: str) -> dict | None:
    vals = marked_values(draft)
    if not vals:
        return None
    from driveflow.assistant import field_names

    return {"tool": "defining", "title": "Values that define this experiment", "source": "the draft and SPADE's defaults (code)",
            "lines": [f"{field_names.label(n, 'en')}: {v} {UNITS.get(u, u) or ''}".rstrip() + f" ({MARK[k]['en']})" for n, v, u, k in vals]}
