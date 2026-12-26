"""The three artifacts of the round: intact, with evidence of the present C sources, and with the verdicts the reports state."""

import pytest

from driveflow.twin.export import artifact
from driveflow.twin.gate import checks
from driveflow.twin.library import SHIPPED

VERDICT = {"foc": "GO — SIMULATION ONLY", "foc_tuned": "NO-GO", "residual": "NO-GO"}


@pytest.mark.parametrize("name", VERDICT)
@pytest.mark.parametrize("topology", checks.TOPOLOGIES)
def test_the_verdict_of_each_artifact(name, topology):
    a = artifact.load(SHIPPED / name)   # refuses a changed file
    assert a["manifest"]["status"] == "candidate" and a["manifest"]["build_mode"] == "DRY_RUN"
    assert a["manifest"]["core_sha256"] == artifact.core_sha256(), "the C sources changed: measure the evidence again"
    r = checks.run(SHIPPED / name, topology)
    assert r["verdicts"]["simulation"] == VERDICT[name]
    assert "GO" != r["verdicts"]["bring_up"] and r["verdicts"]["bring_up"] in ("INCOMPLETE", "NO-GO")


def test_the_failures_of_the_two_others_are_the_measured_ones():
    failed = {n: {c["id"] for c in checks.run(SHIPPED / n, "T1")["checks"] if c["status"] == "fail"} for n in VERDICT}
    assert failed["foc"] == set() and {"E2", "C1"} <= failed["foc_tuned"] and {"E2", "C1"} <= failed["residual"]


def test_a_windows_checkout_is_not_a_changed_artifact(tmp_path, monkeypatch):
    """CI on Windows, 2026-12-26: with CRLF line ends SPADE refused its own artifacts. A changed number still fails."""
    from driveflow.twin import cbridge

    crlf = lambda src, dst: dst.write_bytes(src.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    a = tmp_path / "foc"
    a.mkdir()
    for f in (p for p in (SHIPPED / "foc").iterdir() if p.is_file()):
        crlf(f, a / f.name)
    assert artifact.load(a)["manifest"]["id"] == artifact.load(SHIPPED / "foc")["manifest"]["id"]
    core, src = artifact.core_sha256(), tmp_path / "csrc"
    src.mkdir()
    for f in cbridge.CSRC.glob("spade_*.[ch]"):
        crlf(f, src / f.name)
    monkeypatch.setattr(cbridge, "CSRC", src)
    assert artifact.core_sha256() == core
    text = (a / "params.json").read_text(encoding="utf-8")
    (a / "params.json").write_text(text.replace("0", "1", 1), encoding="utf-8")
    with pytest.raises(artifact.ArtifactError):
        artifact.load(a)
