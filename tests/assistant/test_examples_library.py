"""Plan 2026-12-19, F1: the ready examples (configs/examples.yaml). Every simulated example builds a valid Scenario and
runs a short simulation; every SPADE fact in an explanation comes from the code or the catalogs; the guides name only
files and commands that exist. The explanations are reviewed: false (Luciano reviews them)."""

import dataclasses
import json
import re
from collections import Counter

import pytest

from driveflow.assistant import examples as X, feature_match as fm, objective
from driveflow.datagen.scenario import Scenario

EXS = X.library()
SIM = [e for e in EXS if e["kind"] in ("scenario", "diagnosis")]
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿])")


def test_ids_are_unique_and_every_example_is_unreviewed():
    ids = [e["id"] for e in EXS]
    assert len(ids) == len(set(ids))
    assert all(e["reviewed"] is False for e in EXS)


def test_two_to_four_examples_per_plant_and_tool():
    per = Counter()
    for e in EXS:
        if e["kind"] == "scenario":
            per[(e.get("scenarios") or [e["params"]])[0]["plant_config_id"]] += 1
        elif e["kind"] in ("tuning", "diagnosis"):
            per[e["page"]] += 1
    for k in ("dc_perm_ex_v2", "dc_pmg132_v2", "pmsm_v1", "buck_v1", "vsc_dpc_v1", "tuning_studio", "ai_diagnostics"):
        assert 2 <= per[k] <= 4, (k, per[k])


@pytest.mark.parametrize("e", [e for e in EXS if e["kind"] != "guide"], ids=lambda e: e["id"])
def test_titles_explanations_and_suggestions(e):
    for lang in ("en", "es"):
        assert e["title"][lang]
        n = len(SENTENCE.split(e["explain"][lang].strip()))
        assert 3 <= n <= 5, (lang, n)
        assert 1 <= len(e["explore"][lang]) <= 2


@pytest.mark.parametrize("e", SIM, ids=lambda e: e["id"])
def test_simulated_examples_build_valid_scenarios_and_run(e):
    from driveflow.datagen.runner import run_scenario

    for sc in X.scenarios(e):
        assert (sc.controller_type, sc.plant_config_id) in Scenario._VALID_PAIRS
        short = {"buck_v1": 0.004, "vsc_dpc_v1": 0.004, "pmsm_v1": 0.004}.get(sc.plant_config_id, 0.02)
        changes = {"duration_s": short}
        if sc.buck_load_step_time_s is not None:
            changes["buck_load_step_time_s"] = short / 2
        rows = run_scenario(dataclasses.replace(sc, **changes))
        assert rows, e["id"]


@pytest.mark.parametrize("e", [e for e in EXS if e["kind"] == "tuning"], ids=lambda e: e["id"])
def test_tuning_examples_are_valid_objectives(e):
    o = e["objective"]
    assert (e["controller"], e["plant"]) in Scenario._VALID_PAIRS
    assert o["objective"] in ("J", "J_effort") and o["algorithm"] in objective.METHODS
    assert objective.EVALUATIONS_RANGE[0] <= o["evaluations"] <= objective.EVALUATIONS_RANGE[1]
    for r in o["requirements"]:
        assert r["metric"] in objective.METRICS and r["op"] in objective.OPS
        assert r["unit"] == objective.METRICS[r["metric"]][2]


def _envelope():
    """The trained speed range of the classifier AI Diagnostics uses (PC tier, views/ai_diagnostics.py TIER)."""
    from driveflow.ai import registry

    rdir = registry.resolve("dc_motor", "pc", "classifier")
    return json.loads((rdir / "audit_findings.json").read_text(encoding="utf-8"))["trained_envelope"]["speed_rad_s"]


@pytest.mark.parametrize("e", [e for e in EXS if e["kind"] == "diagnosis"], ids=lambda e: e["id"])
def test_diagnosis_examples_are_inside_the_trained_envelope(e):
    from driveflow.viz.components.presets import BUILTIN_FAULT_TYPES

    lo, hi = _envelope()
    assert lo <= e["params"]["omega_ref_rad_s"] <= hi
    assert e["params"].get("fault_type") in (None, *BUILTIN_FAULT_TYPES)
    assert f"({lo:g} to {hi:g} rad/s)" in e["explain"]["en"] and f"({lo:g} a {hi:g} rad/s)" in e["explain"]["es"]
    assert all(f"{lo:g}–{hi:g} rad/s" in x for x in e["explore"]["en"] + e["explore"]["es"] if "rad/s" in x)


def _facts() -> set:
    """Numbers an explanation may state about SPADE, read from the code (not written by hand)."""
    from driveflow.control.dpc.reference import REFERENCE_MAGNITUDE_V
    from driveflow.datagen.runner import PMG132_NOMINAL_VALUES
    from driveflow.sim.motors.dc_permanently_excited_motor import DcPermanentlyExcitedMotor as M

    nom = M._default_nominal_values
    lo, hi = _envelope()
    rpm = round(PMG132_NOMINAL_VALUES["omega"] * 60 / (2 * 3.141592653589793))
    return {nom["torque"], nom["omega"], PMG132_NOMINAL_VALUES["torque"], rpm, REFERENCE_MAGNITUDE_V, lo, hi}


def _nums(text: str) -> list:
    return [float(x.replace(",", ".")) for x in re.findall(r"(?<![\w.])\d+(?:[.,]\d+)?(?=\s*(?:%|rad/s|N·m|V\b|A\b|Ω|s\b|rpm|evaluations|evaluaciones))", text)]


@pytest.mark.parametrize("e", [e for e in EXS if e["kind"] != "guide"], ids=lambda e: e["id"])
def test_every_number_in_an_explanation_is_a_parameter_or_a_fact_from_the_code(e):
    rows = e.get("scenarios") or [e.get("params") or {}]
    allowed = set(_facts()) | {20.0}  # "20 %" of rated torque: checked below against the load
    for row in rows:
        allowed |= {float(v) for v in row.values() if isinstance(v, (int, float))}
    for other in X.for_page(e["page"]):  # "compare with the 150 rad/s start": a sibling example's own parameter
        for row in other.get("scenarios") or [other.get("params") or {}]:
            allowed |= {float(v) for v in row.values() if isinstance(v, (int, float))}
    if e["kind"] == "tuning":
        allowed |= {float(r["value"]) for r in e["objective"]["requirements"]} | {float(e["objective"]["evaluations"])}
    for lang in ("en", "es"):
        bad = [n for n in _nums(e["explain"][lang]) if n not in allowed]
        assert not bad, (e["id"], lang, bad)
    load = rows[0].get("load_torque_nm")
    if load and "20 %" in e["explain"]["en"]:
        from driveflow.datagen.runner import PMG132_NOMINAL_VALUES
        from driveflow.sim.motors.dc_permanently_excited_motor import DcPermanentlyExcitedMotor as M

        rated = PMG132_NOMINAL_VALUES["torque"] if "pmg132" in rows[0]["plant_config_id"] else M._default_nominal_values["torque"]
        assert load == pytest.approx(0.2 * rated)


def test_pages_and_controllers_named_in_explanations_exist():
    names = {f["name"] for f in fm.features().values()}
    for page in ("Experiment Runs", "Tuning Studio", "PLECS Plant Studio", "Edge Deployment"):
        assert page in names, page
    ctrls = {c for c, _p in Scenario._VALID_PAIRS}
    for e in EXS:
        for c in re.findall(r"\b(PI|MPC|DPC)\b", e.get("explain", {}).get("en", "")):
            assert c in ctrls


def test_guides_name_only_files_and_commands_that_exist():
    for path in ("scripts/fmu/build_fmus.sh", "experiments/export_c2000.py", "docs/assistant/MCP.md", "src/driveflow/fmu/__main__.py"):
        assert (X.REPO / path).is_file(), path
    for g in (e for e in EXS if e["kind"] == "guide"):
        assert g["feature"] in fm.features(), g["feature"]
        assert len(g["steps"]["en"]) == len(g["steps"]["es"]) >= 3
        if "plecs" in g["id"]:
            assert any("never been run" in s for s in g["steps"]["en"])


def test_cards_carry_both_actions_for_every_example():
    for page in X.pages():
        c = X.card(page, "es")
        assert c["tool"] == "examples" and c["page"] == page
        for ex in c["examples"]:
            kinds = {a["kind"] for a in c["actions"] if a["example"] == ex}
            e = X.get(ex)
            assert kinds == {k for k, ok in (("prepare", X.preparable(e)), ("open_page", X.openable(e))) if ok} and kinds, ex
        assert any(a["kind"] == "prepare" for a in c["actions"]), page  # every page has at least one example to prepare
    g = X.guide_card("feature:plecs", "en")
    assert g["tool"] == "guide" and g["lines"][0].startswith("1. ")
