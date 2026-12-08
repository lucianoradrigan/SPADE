"""The values that define an experiment (Luciano, 2026-12-07, decision 4 of AI-N55 v2).

When a request gives no values and the plant has coherent defaults, the assistant proposes with them, marked, and in
the same message names the 2-3 values that define the experiment and asks whether to change them. The sentence and its
card are written here, by SPADE, from the draft and from the code's own defaults (never from the model's text).
PMSM's current reference has no default: that request is asked, not proposed (no entry is needed for it)."""

from __future__ import annotations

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
