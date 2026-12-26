"""Profile export, PLECS template and the CSV comparison (MT5). PLECS itself has never been run."""

import json
import re

import pytest

from driveflow.integrations.plecs import kit, manifest
from driveflow.twin.cli import main
from driveflow.twin.export import plecs
from driveflow.twin.profile import REPO_ROOT, MotorProfile

PROFILE = MotorProfile.load("spade_pmsm_stock")
TEMPLATE = REPO_ROOT / "configs" / "plecs" / "manifest_templates" / "pmsm_twin_example.yaml"


def test_the_committed_template_is_the_generated_one_and_validates():
    assert TEMPLATE.read_text(encoding="utf-8") == plecs.manifest_yaml(PROFILE)
    man, k, text = kit.load_template(TEMPLATE)
    assert man.output_names == ["i_d_a", "i_q_a", "omega_rad_s"] and "NOT EXECUTED" in text and len(kit.design(man, k)) == 4
    assert man.var("Lq").default == PROFILE.si()["l_q"]
    with pytest.raises(manifest.ManifestError):
        man.check_values({"Rs": 100.0})


def test_parameter_file_has_the_profile_values():
    text = plecs.parameters_m(PROFILE)
    values = dict(re.findall(r"^(\w+) = ([^;]+);", text, flags=re.M))
    assert float(values["Ld"]) == PROFILE.si()["l_d"] and float(values["p"]) == 3 and plecs.NOT_EXECUTED in text


def test_compare_csv_with_the_twins_own_file(tmp_path, capsys):
    f = tmp_path / "ext.csv"
    assert main(["compare-csv", str(f), "--write-example"]) == 0
    assert "SIMULATED" in f.read_text(encoding="utf-8").splitlines()[0]
    capsys.readouterr()
    assert main(["compare-csv", str(f)]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["nrms_current"] < 1e-9 and r["nrms_omega"] < 1e-9 and "SIMULATED" in r["declared_source"][0]
    assert main(["compare-csv", str(f), "--u-q", "12.6"]) == 0
    assert json.loads(capsys.readouterr().out)["nrms_current"] > 0.02


def test_compare_csv_against_an_independent_integration(tmp_path):
    """pmsm_v1's equations through SciPy, the closest thing to an external tool in this repository."""
    import numpy as np

    from experiments.motor_twin.mt1_plant import spade_run
    si = PROFILE.si()
    data = json.loads(json.dumps(PROFILE.data))
    data["parameters"]["j_load"]["value"], data["parameters"]["b_viscous"]["value"] = 5.0, 0.0
    p = MotorProfile(data)
    ref = spade_run(0.0, -4.0, 12.0)
    t = 1e-4 * np.arange(1, len(ref) + 1)
    f = tmp_path / "v1.csv"
    f.write_text("# source: pmsm_v1 with RK45 (SIMULATED)\ntime_s,i_d_a,i_q_a,omega_rad_s\n" + "\n".join(f"{a},{b[0]},{b[1]},{b[2]}" for a, b in zip(t, ref)), encoding="utf-8")
    r = plecs.compare_csv(f, p, plecs.VoltageStep(duration_s=0.03))
    assert r["nrms_current"] < 1e-5 and r["nrms_omega"] < 1e-5 and si["j_load"] != 5.0


@pytest.mark.parametrize("text, message", [("time_s,i_d_a\n0,1\n", "missing"), ("time_s,i_d_a,i_q_a,omega_rad_s\n0,0,0,0\n0,1,1,1\n", "increasing"), ("time_s,i_d_a,i_q_a,omega_rad_s\n0,0,0,0\n1,nan,1,1\n", "finite")])
def test_bad_csv_is_explained(tmp_path, capsys, text, message):
    f = tmp_path / "bad.csv"
    f.write_text(text, encoding="utf-8")
    assert main(["compare-csv", str(f)]) == 2 and message in capsys.readouterr().err


def test_profile_conversion_by_cli(tmp_path, capsys):
    assert main(["profile", "--out", str(tmp_path / "p.json")]) == 0
    assert MotorProfile.load(tmp_path / "p.json").sha256 == PROFILE.sha256
    capsys.readouterr()
    assert main(["profile", "--profile", "bench_template"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "TEMPLATE"
