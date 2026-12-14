"""B3 (PLAN_V040): the extractor's guarantees. Texts written for these tests (not from the labeled set)."""

import json

from driveflow.assistant import tools
from driveflow.assistant.core import llm
from driveflow.assistant.core.policy import SessionState
from driveflow.assistant.pipeline import extractor


def described(plant):
    return tools.describe_plant(SessionState(), plant)


def cassette(*contents):
    return llm.ReplayClient({"format": 1, "exchanges": [
        {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": {"role": "assistant", "content": c}}} for c in contents]},
        strict=False)


def test_units_relative_values_and_limits():
    ex = extractor.extract("Stock DC motor, PI, two thirds of the rated speed and 3 N·m of load for 400 ms.", "dc_perm_ex_v2", described("dc_perm_ex_v2"))
    got = {v["field"]: v["value"] for v in ex.values}
    assert got == {"omega_ref_rad_s": 200.0, "load_torque_nm": 3.0, "duration_s": 0.4} and ex.controller == "PI"
    ex = extractor.extract("Stock DC motor at triple its nominal speed.", "dc_perm_ex_v2", described("dc_perm_ex_v2"))
    assert not ex.values and "limit" in ex.left[0]["why"]


def test_a_relative_value_without_a_rating_is_asked():
    ex = extractor.extract("PMSM with naive FOC at a quarter of its rated current.", "pmsm_v1", described("pmsm_v1"))
    assert not ex.values and ex.left


def test_the_llm_places_only_spans_of_the_users_text_and_never_its_numbers():
    text = "Buck with PI, 6 V and 18 V."
    ex0 = extractor.extract(text, "buck_v1", described("buck_v1"))
    assert any(x["why"].startswith("fits several") for x in ex0.left)
    reply = json.dumps({"values": [{"text": "6 V", "field": "buck_vout_ref_v"}, {"text": "7 V", "field": "buck_vin_v"}]})
    ex = extractor.extract(text, "buck_v1", described("buck_v1"), cassette(reply))
    vals = {v["field"]: (v["value"], v["source"]) for v in ex.values}
    assert vals.get("buck_vout_ref_v") == (6.0, "llm") and "buck_vin_v" not in vals  # "7 V" is not in the text


def test_an_ac_voltage_without_basis_is_an_ambiguity():
    ex = extractor.extract("Grid converter with DPC and 230 V reference.", "vsc_dpc_v1", described("vsc_dpc_v1"))
    assert ex.ambiguities and "reference_magnitude_v" not in {v["field"] for v in ex.values}
