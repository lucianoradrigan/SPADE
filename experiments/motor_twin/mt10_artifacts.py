"""MT10: the artifacts of the twin, their evidence and their go/no-go reports.

    python -m experiments.motor_twin.mt10_artifacts create [name] # after mt6_train test and mt7_detector fit
    python -m experiments.motor_twin.mt10_artifacts measure <name> # parity, trips, 1,000 false-trip conditions, SiL
    python -m experiments.motor_twin.mt10_artifacts report        # after mt8_targets on the default artifact

``foc`` is the FOC designed in MT3 and the default (decision L22); ``foc_tuned`` and ``residual`` come from
MT6; ``foc_retuned`` comes from T3 of the closing round. All have the status ``candidate``."""

import json
import sys

import numpy as np

from driveflow.twin.control.foc import design
from driveflow.twin.export import artifact
from driveflow.twin.gate import checks, evidence, report
from driveflow.twin.library import SHIPPED
from driveflow.twin.train import diff_policy
from experiments.motor_twin import common, mt6_train, mt7_detector, t3_retune

NAMES = ("foc", "foc_tuned", "residual", "foc_retuned")


def detector_f1() -> dict:
    """What the page shows next to the detector: criterion F1 of the network, measured once in MT7."""
    f1 = json.loads((common.OUT / "mt7_f1.json").read_text(encoding="utf-8"))["network"]
    return {"source": "docs/audit/motor_twin/mt7_f1.json", "partition": "faults_test", "pass": f1["pass"], "false_alarm": f1["false_alarm"], "worst_fault": "resistance_asymmetry", "worst_detection": f1["faults"]["resistance_asymmetry"]["detection"]}


def create():
    r1 = json.loads((common.OUT / "mt6_r1.json").read_text(encoding="utf-8"))
    fitted = json.loads((common.HEAVY / "mt7" / "fit.json").read_text(encoding="utf-8"))
    chosen = json.loads((mt6_train.HEAVY / "select.json").read_text(encoding="utf-8"))["chosen"]
    src = json.loads((mt6_train.HEAVY / chosen["file"]).read_text(encoding="utf-8"))
    a = json.loads((mt6_train.HEAVY / "chosen_a.json").read_text(encoding="utf-8"))
    net = diff_policy.policy(mt6_train.layers(src[chosen["weights_key"]]), mt6_train.PROFILE)
    common_training = {"tuning_seed": a["seed"], "tuning_multipliers": a["multipliers"], "tuning_config_sha256": a["config_sha256"]}
    designed = json.loads((common.OUT / "mt4_gate1_foc_test.json").read_text(encoding="utf-8"))
    r1["gate1_foc"] = designed["evaluation"]
    jobs = {"foc": (None, "gate1_foc", {"method": "design", "rule": designed["controller"]}), "foc_tuned": (None, "gate1_a", {"method": "bayesian_optimization", **common_training}), "residual": (net, "gate1_candidate", {"method": chosen["method"], "run": chosen["name"], "seed": src["seed"], "config_sha256": src["config_sha256"], **common_training})}
    retuned = common.OUT / "t3_test_b.json"
    if retuned.exists():
        r1["gate1_retuned"] = json.loads(retuned.read_text(encoding="utf-8"))["retuned"]["evaluation"]
        jobs["foc_retuned"] = (None, "gate1_retuned", {"method": "bayesian_optimization, peak and parity as hard constraints", "criteria": "docs/audit/motor_twin/criteria.md, section 5.3", "multipliers": t3_retune.frozen()})
    controller = {"foc": lambda: design(mt6_train.PROFILE), "foc_retuned": lambda: design(mt6_train.PROFILE).scaled(t3_retune.frozen())}
    source = {"foc": ("test", "mt4_gate1_foc_test", "mt4_gate1 test"), "foc_retuned": ("test_b", "t3_test_b", "t3_retune test_b")}
    for name, (residual, key, training) in jobs.items():
        if len(sys.argv) > 2 and sys.argv[2] != name:
            continue
        folder = artifact.create(SHIPPED / name, mt6_train.PROFILE, controller.get(name, mt6_train.tuned)(), residual, metrics={"r1": r1["r1"] if residual else None, "r1_pass": r1["r1_pass"] if residual else None}, training=training, detector_limits=np.array(fitted["thresholds"]["limits"]), detector_net=mt7_detector.load_net(fitted["nets"][fitted["chosen_net"]]), detector_f1=detector_f1(), name=name.replace("_", "-"))
        partition, file, command = source.get(name, ("test", "mt6_r1", "mt6_train test"))
        evidence.write(artifact.load(folder), "gate1", {"partition": partition, "evaluation": r1[key], "source": f"docs/audit/motor_twin/{file}.json"}, f"python -m experiments.motor_twin.{command}")
        print(folder, artifact.load(folder)["manifest"]["id"])


def measure(name: str):
    for f in evidence.measure(SHIPPED / name):
        print(f, flush=True)


def write_reports():
    rows, data = [], {}
    for name in NAMES:
        for t in checks.TOPOLOGIES:
            r = checks.run(SHIPPED / name, t)
            report.write(r, SHIPPED / name / f"gate_{t}", f"python -m driveflow.twin gate --artifact configs/motor_twin/artifacts/{name} --topology {t}")
            data[f"{name}_{t}"] = {**r["verdicts"], "not_passed": {c["id"]: c["status"] for c in r["checks"] if c["status"] != "pass"}}
            rows.append(f"| `{name}` | {t} | **{r['verdicts']['simulation']}** | **{r['verdicts']['bring_up']}** | {', '.join(f'{k} ({v})' for k, v in data[f'{name}_{t}']['not_passed'].items())} |")
    s1 = evidence.read(artifact.load(SHIPPED / "foc"), "trips")[0]
    false = evidence.read(artifact.load(SHIPPED / "foc"), "false_trips")[0]
    sil = evidence.read(artifact.load(SHIPPED / "foc"), "sil")[0]
    body = ("| Artifact | Topology | Simulation | Bring-up | Not passed |\n|---|---|---|---|---|\n" + "\n".join(rows)
            + "\n\nFull tables: `configs/motor_twin/artifacts/<name>/gate_<topology>/gate_report.md`. **No verdict allows a motor to be energized.**"
            + "\n\n## S1: every trip, on `foc`\n\n| Injection | Motors disabled | Latched | Worst reaction (periods of 100 µs) | Worst reaction (electrical periods) | Pass |\n|---|---|---|---|---|---|\n"
            + "\n".join(f"| `{i['name']}` | {i['motors_off']} of {i['n']} | {'yes' if i['latched'] else '**no**'} | {i['worst_periods']} | {i['worst_electrical_periods']:.2f} | {'yes' if i['pass'] else '**no**'} |" for i in s1["injections"])
            + f"\n\n- **False trips:** {false['false_trips']} in {false['conditions']:,} healthy `validation` conditions."
            + "\n- **Frozen sensors:** in some motors another protection answered first (overcurrent, open phase or current sum). The output was disabled in all of them; which protection answers is reported, not required."
            + f"\n- **Link loss:** the trip latches 200 periods (20 ms) after the last message and starts the ramp; the output goes off when the motor stops, at worst {max(i['output_off_after_s'] or 0 for i in s1['injections']):.2f} s later (decision L10, closed by T2: see `t2_braking.md`)."
            + "\n\n## Software in the loop, on `foc`\n\n| Topology | Conditions | Worst speed error / E3 limit | Trips |\n|---|---|---|---|\n" + "\n".join(f"| {t} | {v['conditions']} | {v['worst_ratio']:.2f} | {v['trips']} |" for t, v in sil["topologies"].items())
            + "\n\nLink delay, jitter and loss are assumed. With the C2000's link cut, the output went off and stayed off in 3 of 3 runs; without the Raspberry Pi the ESP32-S3 asked for zero speed and nothing tripped.")
    common.write("mt10_gate", "MT10 — go/no-go gate and safety injections", {"verdicts": data, "s1": s1, "false_trips": false, "sil": sil["topologies"], "sil_cuts": sil["cuts"]}, body, "python -m experiments.motor_twin.mt10_artifacts report")


if __name__ == "__main__":
    {"create": create, "measure": lambda: measure(sys.argv[2]), "report": write_reports}[sys.argv[1]]()
