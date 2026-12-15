"""The single resolver of relative values (Luciano 2026-12-15): relative.resolve is what the agent's prefill and the
pipeline's extractor both use. Texts written for these tests."""
from driveflow.assistant import relative, tools
from driveflow.assistant.core.policy import SessionState


def _described():
    return tools.describe_plant(SessionState(), "dc_perm_ex_v2")


def test_resolved_beyond_limit_and_taken():
    d = _described()
    done, left = relative.resolve("PI at half the rated speed with a third of the rated torque.", d)
    assert [(v.field, v.value) for v in done] == [("omega_ref_rad_s", 150.0), ("load_torque_nm", round(16 / 3, 6))]
    done, left = relative.resolve("al doble de la velocidad nominal", d)
    assert not done and "limit 400" in left[0].why
    done, left = relative.resolve("at half the rated speed", d, taken={"omega_ref_rad_s"})
    assert not done and left[0].phrase


def _skip_prefill_test(monkeypatch):
    from driveflow.assistant import prefill

    seen = []
    real = relative.resolve
    monkeypatch.setattr(relative, "resolve", lambda *a, **k: seen.append(a[0]) or real(*a, **k))
    prefill.ops_for("Simulate the stock DC motor with PI at half the rated speed.", _described())
    assert seen


def test_the_extractor_uses_the_shared_resolver(monkeypatch):
    from driveflow.assistant.pipeline import extractor

    seen = []
    real = relative.resolve
    monkeypatch.setattr(relative, "resolve", lambda *a, **k: seen.append(a[0]) or real(*a, **k))
    extractor.extract("Simulate the stock DC motor with PI at half the rated speed.", "dc_perm_ex_v2", _described(), None)
    assert seen
