"""Round 2026-12-15, T5.2: B1's labeled development requests as unit tests of the agent's deterministic pieces.

No model and no GPU; the file runs in a few seconds in the CI.

**What is tested:**
- **The turn classifier** of `Agent.user_turn`, in its own order:
  - "not simulable" (`tools.not_simulable_in`);
  - "usage of SPADE" (`usage.is_usage_question`);
  - "general theory" (`is_theory_question` with v7, and not `_names_spade_concept`);
  - anything else goes to the model.
- **The value resolver:** the user's quantities (`numbers.extract_quantities`), converted to the field's unit (`numbers.to_si`).

**The data.** `data/b1_labeled_dev.yaml` holds B1 dev plus B1's first test part. Both are development since 2026-12-15. It does not hold the new test part (`labeled_test2.yaml`) or any other reserved bank.

**The thresholds.**
- They are the counts of `dev` at 4733ddb with AI-N67 corrected. They are a floor: a change may raise them, never lower them.
- A configuration request is never sent to theory, usage or "not simulable". That is strict: it costs the user their request.
"""

import math
from pathlib import Path

import pytest
import yaml

from driveflow.assistant import numbers as nb
from driveflow.assistant import tools, usage
from driveflow.assistant.core.loop import _names_spade_concept, is_theory_question
from driveflow.assistant.core.policy import SessionState

ROWS = yaml.safe_load((Path(__file__).parent / "data" / "b1_labeled_dev.yaml").read_text(encoding="utf-8"))["items"]
PLANTS = ("dc_perm_ex_v2", "dc_pmg132_v2", "pmsm_v1", "vsc_dpc_v1", "buck_v1")


def classify(text: str) -> str | None:
    if tools.not_simulable_in(text):
        return "not_simulable"
    if usage.is_usage_question(text):
        return "usage"
    if is_theory_question(text, True) and not _names_spade_concept(text):
        return "theory"
    return None


def _of(*intents):
    return [r for r in ROWS if r["intent"] in intents]


def test_the_data_is_development_only():
    assert len(ROWS) == 302 and {r["part"] for r in ROWS} == {"dev", "test"}  # "test" = B1's first test part, development now
    assert not any(r["id"].startswith("t2") for r in ROWS)  # the new test part (t2en…, t2es…) is not here


@pytest.mark.parametrize("row", _of("configure", "change_value", "propose", "impossible", "overview", "conversation"), ids=lambda r: r["id"])
def test_a_configuration_or_conversation_request_is_left_to_the_model(row):
    assert classify(row["text"]) is None, row["text"]


@pytest.mark.parametrize("intent,cls,floor", [
    ("theory", "theory", 54),          # of 60
    ("spade_usage", "usage", 35),      # of 40
    ("not_simulable", "not_simulable", 11),  # of 20
])
def test_recall_does_not_drop(intent, cls, floor):
    got = sum(classify(r["text"]) == cls for r in _of(intent))
    assert got >= floor, f"{intent}: {got} < {floor}"


def test_ai_n67_default_is_not_a_fault():
    for t in ("Use the stock DC machine with the PI loop and keep the defaults.", "Put it back to the default duration."):
        assert tools.not_simulable_in(t) is None, t
    assert tools.not_simulable_in("Simulate an open-circuit fault in the DC motor.") is not None


def _units() -> dict:
    out = {}
    for p in PLANTS:
        for f in tools.describe_plant(SessionState(), p).get("fields", []):
            out[f["name"]] = f.get("unit")
    return out


def _found(text: str, field_unit, value: float) -> bool:
    for q in nb.extract_quantities(text):
        try:
            if math.isclose(nb.to_si(q.value, q.unit if q.unit is not None else field_unit, field_unit), value, rel_tol=0.01):
                return True
        except nb.UnitError:
            continue
    return False


def test_absolute_values_are_extracted_in_the_fields_unit():
    units = _units()
    vals = [(r["id"], v, r["text"]) for r in _of("configure", "change_value") for v in r.get("values", [])
            if v.get("form") == "absolute" and v.get("value") is not None]
    missed = sorted(i for i, v, t in vals if not _found(t, units.get(v["field"].split(".")[0]), float(v["value"])))
    # known (documented): a frequency given in Hz for an angular-speed field, and "no load" / "sin carga" (a value in words)
    assert len(vals) == 100 and set(missed) <= {"pen010", "pes010", "pen018", "pes018"}, missed
