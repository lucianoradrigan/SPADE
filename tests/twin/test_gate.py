"""MT10: the gate cannot say more than its evidence. The evidence of these tests is synthetic."""

import json
import re
import shutil

import pytest

from driveflow.twin.export import artifact
from driveflow.twin.gate import approval, checks, evidence, report
from driveflow.twin.gate.injections import INJECTIONS, false_trips, inject
from driveflow.twin.profile import REPO_ROOT
from driveflow.twin.targets import levels

pytestmark = pytest.mark.control
GOOD = {"gate1": {"partition": "test", "evaluation": {"conditions": 2000, "E1": {"value": 0}, "E2": {"value": 250.0}, "E3": {"value": 1.0}, "E4": {"value": 0.995}, "E5": {"value": 80.0}}},
        "parity": {"partition": "parity_b", "conditions": 1000, "C1": {"value": 5e-6, "per_condition": [5e-6] * 1000}, "C2": {"encoder": evidence.C2_ENCODER, "per_condition": {"i_q": [0.03] * 1000, "omega": [0.01] * 1000}},
                   "C2_quantized": {"i_q_rmse_pct_of_i_max": 0.9, "omega_rmse_pct_of_nominal": 0.2}, "static": {"forbidden": [], "recursion": []}},
        "trips": {"injections": [{"name": k, "n": 20, "all_disabled": True, "latched": True, "worst_periods": 1, "worst_electrical_periods": 0.5, "limit_periods": v.limit_periods} for k, v in INJECTIONS.items()]},
        "false_trips": {"conditions": 1000, "false_trips": 0},
        "braking": {"B1": {"worst_s": 0.7, "runs": 4000, "late": 0}, "B2": {"5 mF": {"runs": 2000, "overvoltage_trips": 3}, "20 mF": {"runs": 2000, "overvoltage_trips": 0}}},
        "sil": {"topologies": {t: {"conditions": 10, "worst_ratio": 0.2, "trips": 0} for t in ("T1", "T2", "T3")}}}


def few(usual, bad, n):
    """1,000 conditions, ``n`` of them with another value."""
    return [bad] * n + [usual] * (1000 - n)


@pytest.fixture
def art(foc_artifact, tmp_path):
    folder = tmp_path / "a"
    shutil.copytree(foc_artifact, folder)
    return folder


def fill(folder, **change):
    a = artifact.load(folder)
    for name, data in GOOD.items():
        if change.get(name, data) is not None:
            evidence.write(a, name, change.get(name, data), "synthetic, test only")


def run(folder, tmp_path, topology="T1", **kw):
    return checks.run(folder, topology, evidence=tmp_path / "boards", **kw)


def status(r, cid):
    return next(c["status"] for c in r["checks"] if c["id"] == cid)


def test_complete_evidence_is_go_for_simulation_only(art, tmp_path):
    fill(art)
    r = run(art, tmp_path)
    assert r["verdicts"] == {"simulation": "GO — SIMULATION ONLY", "bring_up": "INCOMPLETE"}
    assert status(r, "M3") == status(r, "G4-motor") == status(r, "G4-approval") == status(r, "G4-hardware") == "not_executed" and status(r, "M3e") == "estimated"


@pytest.mark.parametrize("name, cid", [("gate1", "E1"), ("parity", "C1"), ("trips", "S1"), ("false_trips", "S1")])
def test_a_missing_evidence_file_is_incomplete(art, tmp_path, name, cid):
    fill(art, **{name: None})
    r = run(art, tmp_path)
    assert r["verdicts"]["simulation"] == "INCOMPLETE" and status(r, cid) == "not_executed"


@pytest.mark.parametrize("name, path, value, cid", [
    ("gate1", ("evaluation", "E1", "value"), 1, "E1"), ("gate1", ("evaluation", "E2", "value"), 1e4, "E2"), ("gate1", ("evaluation", "E3", "value"), 0.98, "E3"), ("gate1", ("evaluation", "E3", "value"), float("nan"), "E3"),
    ("parity", ("C1", "per_condition"), few(5e-6, 2e-5, 21), "C1"), ("parity", ("C1", "per_condition"), few(5e-6, 2.4e-4, 1), "C1"), ("parity", ("C1", "per_condition"), few(5e-6, float("nan"), 1), "C1"),
    ("parity", ("C2", "per_condition", "i_q"), few(0.03, 0.11, 21), "C2"), ("parity", ("C2", "per_condition", "i_q"), few(0.03, 0.51, 1), "C2"), ("parity", ("C2", "per_condition", "omega"), few(0.01, 0.11, 1), "C2"),
    ("parity", ("static", "forbidden"), ["malloc"], "M1"), ("false_trips", ("false_trips",), 1, "S1")])
def test_a_metric_out_of_range_is_no_go_even_if_the_file_says_pass(art, tmp_path, name, path, value, cid):
    data = json.loads(json.dumps(GOOD[name])) | {"pass": True}
    d = data
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = value
    fill(art, **{name: data})
    r = run(art, tmp_path)
    assert status(r, cid) == "fail" and r["verdicts"] == {"simulation": "NO-GO", "bring_up": "NO-GO"}


def test_c1_and_c2_accept_two_percent_inside_the_second_limit_and_report_the_quantized_value(art, tmp_path):
    parity = json.loads(json.dumps(GOOD["parity"]))
    parity["C1"]["per_condition"], parity["C2"]["per_condition"]["i_q"] = few(5e-6, 2.3e-4, 20), few(0.03, 0.5, 20)
    fill(art, parity=parity)
    c = {x["id"]: x for x in run(art, tmp_path)["checks"]}
    assert c["C1"]["status"] == c["C2"]["status"] == "pass" and c["C1"]["value"] == "980 of 1,000 inside 1e-05; worst 2.3e-04"
    assert "980 of 1,000" in c["C2"]["value"] and "0.900 %" in c["C2"]["value"] and "no limit" in c["C2"]["value"]   # 0.9 % has no limit


@pytest.mark.parametrize("change", [lambda d: d.update(partition="validation"), lambda d: d.update(conditions=20), lambda d: d["C2"].pop("encoder"), lambda d: d["C1"].pop("per_condition"), lambda d: d["C1"]["per_condition"].pop(),
                                    lambda d: d.update(C1={"value": 5e-6}, C2={"i_q_rmse_pct_of_i_max": 0.02, "omega_rmse_pct_of_nominal": 0.01, "encoder": evidence.C2_ENCODER})])
def test_parity_with_an_older_definition_or_fewer_conditions_does_not_count(art, tmp_path, change):
    d = json.loads(json.dumps(GOOD["parity"]))
    change(d)
    fill(art, parity=d)
    r = run(art, tmp_path)
    assert status(r, "C1") == status(r, "C2") == "not_executed" and status(r, "M1") == "pass" and r["verdicts"]["simulation"] == "INCOMPLETE"


def test_the_bus_option_decides_whether_b2_counts(art, tmp_path):
    fill(art)
    r = run(art, tmp_path)
    assert "B2" not in {c["id"] for c in r["checks"]} and r["bus"]["option"] == "stiff" and "not judged" in r["bus"]["text"] and status(r, "G4-bus") == "not_executed"
    for mf, want, verdict in ((5, "fail", "NO-GO"), (20, "pass", "GO — SIMULATION ONLY"), (7, "not_executed", "INCOMPLETE")):
        r = run(art, tmp_path, bus="one_quadrant", bus_capacitance_f=1e-3 * mf)
        assert status(r, "B2") == want and r["verdicts"]["simulation"] == verdict and f"{mf} mF (assumed)" in report.markdown(r | {"written_utc": ""})
    for bad in ({"worst_s": 0.72, "runs": 4000, "late": 0}, {"worst_s": float("nan"), "runs": 4000, "late": 0}):
        fill(art, braking=GOOD["braking"] | {"B1": bad})
        assert status(run(art, tmp_path), "B1") == "fail"
    fill(art, braking=GOOD["braking"] | {"B1": {"worst_s": 0.7, "runs": 40, "late": 0}})
    assert status(run(art, tmp_path), "B1") == "not_executed"
    with pytest.raises(ValueError, match="bus"):
        run(art, tmp_path, bus="regenerative")


def test_one_missing_or_late_injection_fails(art, tmp_path):
    rows = GOOD["trips"]["injections"]
    for bad in (rows[:-1], [dict(rows[0], worst_periods=1000), *rows[1:]], [dict(rows[0], latched=False), *rows[1:]]):
        fill(art, trips={"injections": bad})
        assert status(run(art, tmp_path), "S1") == "fail"


def test_a_changed_hash_is_no_go(art, tmp_path):
    fill(art)
    p = art / "params.json"
    p.write_text(p.read_text(encoding="utf-8").replace('"kp_w"', '"kp_w" '), encoding="utf-8")
    r = run(art, tmp_path)
    assert status(r, "ART") == "fail" and set(r["verdicts"].values()) == {"NO-GO"}


def test_a_template_or_another_profile_is_no_go(art, tmp_path, stock):
    fill(art)
    assert set(run(art, tmp_path, profile="bench_motor_template")["verdicts"].values()) == {"NO-GO"}
    other = tmp_path / "other.yaml"
    stock.dump(other)
    other.write_text(other.read_text(encoding="utf-8").replace("spade_pmsm_stock", "another_motor"), encoding="utf-8")
    assert set(run(art, tmp_path, profile=other)["verdicts"].values()) == {"NO-GO"}


def test_evidence_of_another_artifact_or_of_older_sources_does_not_count(art, tmp_path):
    for key, value in (("artifact", "foc-000000000000"), ("core_sha256", "0" * 64), ("controller_sha256", "0" * 64)):
        fill(art)
        p = art / "evidence" / "parity.json"
        p.write_text(json.dumps(json.loads(p.read_text(encoding="utf-8")) | {key: value}), encoding="utf-8")
        assert status(run(art, tmp_path), "C1") == "not_executed", key


def test_validation_does_not_replace_the_test_partition(art, tmp_path):
    fill(art, gate1=GOOD["gate1"] | {"partition": "validation"})
    assert status(run(art, tmp_path), "E3") == "not_executed"


def test_c3_belongs_to_the_topologies_with_an_esp32(art, tmp_path):
    fill(art)
    assert "C3" not in {c["id"] for c in run(art, tmp_path)["checks"]}
    assert status(run(art, tmp_path, "T2"), "C3") == "not_executed"
    a = artifact.load(art)
    for sha, want in (("0" * 64, "not_executed"), (a["manifest"]["files"]["params.json"], "pass")):
        levels.write_evidence("esp32s3", "Emulated", True, {"C3": 1e-7, "params_sha256": sha}, "synthetic", tmp_path / "boards")
        assert status(run(art, tmp_path, "T2"), "C3") == want


def test_no_combination_gives_go_for_bring_up():
    ok = [checks.Check(i, 0, "", "", "", "pass") for i in (*checks.SIMULATION, "M3", "G4-approval", "G4-motor")]
    assert checks.verdicts(ok) == ("GO — SIMULATION ONLY", "INCOMPLETE")
    for s in ("estimated", "not_executed"):
        assert checks.verdicts([*ok[1:], checks.Check(ok[0].id, 0, "", "", "", s)])[0] == "INCOMPLETE"
    assert checks.verdicts(ok[1:])[0] == "INCOMPLETE"


def test_report_says_what_is_missing_and_avoids_claims(art, tmp_path):
    fill(art)
    j, m = report.write(run(art, tmp_path), tmp_path / "out")
    text = m.read_text(encoding="utf-8")
    assert "SIMULATED" in text and "Not executed or only estimated" in text and str(tmp_path) not in text
    assert not re.search(r"production ready|hardware verified|\blive\b|safe to energize", text, re.I)
    assert json.loads(j.read_text(encoding="utf-8"))["label"] == "SIMULATED"


# ------------------------------------------------------------------------------ approval
def test_no_approval_no_safe_bringup(art, tmp_path):
    m = artifact.load(art)["manifest"]
    for path in (None, tmp_path / "none.yaml"):
        with pytest.raises(PermissionError):
            approval.build_flags(path, m)


def test_approval_is_checked_field_by_field(art, monkeypatch):
    """In memory and with a made-up name: no approval file is written, here or anywhere."""
    monkeypatch.setattr(approval, "APPROVER", "Test Person")
    m = artifact.load(art)["manifest"]
    good = {"approved_by": "Test Person", "date": "2026-01-01", "artifact_id": m["id"], "params_sha256": m["files"]["params.json"], "profile_sha256": m["profile"]["sha256"], "statement": "x"}
    assert approval.check(good, m) == []
    for k, v in {"approved_by": "Someone", "date": "2999-01-01", "artifact_id": "x", "params_sha256": "x", "profile_sha256": "x", "statement": ""}.items():
        assert approval.check(good | {k: v}, m), k


def test_spade_never_writes_an_approval():
    text = (REPO_ROOT / "src/driveflow/twin/gate/approval.py").read_text(encoding="utf-8")
    assert not re.search(r"write_text|\.dump\(|open\(", text)
    assert not [p for p in (REPO_ROOT / "configs" / "motor_twin").rglob("*") if "approval" in p.name.lower()]


# ------------------------------------------------------------------------------ real injections, small
@pytest.mark.parametrize("name", [n for n in INJECTIONS if n not in ("open_phase", "link_loss", "frozen_encoder")])
def test_injection_disables_the_output(foc_artifact, name):
    r = inject(artifact.load(foc_artifact), name, n=2)
    assert r["pass"], r


@pytest.mark.slow
@pytest.mark.parametrize("name", ["open_phase", "link_loss", "frozen_encoder"])
def test_slow_injections(foc_artifact, name):
    r = inject(artifact.load(foc_artifact), name, n=6)
    assert r["pass"], r


def test_no_false_trip_in_a_few_healthy_motors(foc_artifact):
    assert false_trips(artifact.load(foc_artifact), range(6))["false_trips"] == 0
