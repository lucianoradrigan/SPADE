"""Hotfix v0.4.1, H6: the coverage matrix (matrix.json, criteria in README.md) as unit tests of routing and tolerant
matching. Runs in seconds, with no model. Needs H1 (feature_match) and H2 (capability): skipped where they are absent.

The criterion (README.md, fixed before measuring): per feature, correct routing or clarification >= 0.90, and 0 silent
substitutions. After H6 the features and questions below the criterion are known issues of v0.4.1 (AI-N73, and the
rest of AI-N71 for fault diagnosis); these tests stop any regression and fail when the list grows."""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("driveflow.assistant.feature_match")
pytest.importorskip("driveflow.assistant.capability")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from router import judge, route  # noqa: E402

M = json.loads((HERE / "matrix.json").read_text(encoding="utf-8"))
#: AI-N73: a misspelled name that contains a short exact alias of another feature goes to that feature
KNOWN_SILENT = {"cm-0087", "cm-0375", "cm-0447", "cm-0789", "cm-0843"}
#: below 0.90 after H6: fault diagnosis (AI-N71, the not-simulable keyword "falla" / "fault"), pmsm, vsc_dpc and the
#: Raspberry Pi 5 export (AI-N73)
KNOWN_BELOW = {"feature:fault_diagnosis", "pmsm", "vsc_dpc", "feature:export_rpi5"}
#: correct routings measured after H6 (2026-12-18): 881 of 914
MIN_OK = 881


@pytest.fixture(scope="module")
def results():
    return [(q, judge(q, route(q["text"]))) for q in M["questions"]]


def test_no_new_silent_substitution(results):
    silent = {q["id"] for q, j in results if j["silent"]}
    assert silent <= KNOWN_SILENT, sorted(silent - KNOWN_SILENT)


def test_no_new_feature_below_the_criterion(results):
    rows = {}
    for q, j in results:
        n, ok = rows.get(q["feature"], (0, 0))
        rows[q["feature"]] = (n + 1, ok + j["ok"])
    below = {f for f, (n, ok) in rows.items() if ok / n < 0.90}
    assert below <= KNOWN_BELOW, sorted(below - KNOWN_BELOW)


def test_total_does_not_drop(results):
    assert sum(j["ok"] for _q, j in results) >= MIN_OK
