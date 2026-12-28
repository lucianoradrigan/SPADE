"""``python -m driveflow.twin <command>``: the motor twin from a terminal. SIMULATED."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _profile(args):
    from driveflow.twin.profile import MotorProfile

    return MotorProfile.load(args.profile)


def _step(args):
    from driveflow.twin.export.plecs import VoltageStep

    return VoltageStep(args.u_d, args.u_q, args.omega0, args.load, args.duration)


def cmd_profile(args) -> int:
    p = _profile(args)
    if args.out:
        print(p.dump(args.out))
        return 0
    print(json.dumps({"id": p.id, "status": p.status, "sha256": p.sha256, "missing": p.missing(), "assumed": p.assumed(), "si": None if p.missing() else p.si()}, indent=1))
    return 0


def cmd_plecs(args) -> int:
    from driveflow.twin.export import plecs

    p, out = _profile(args), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{p.id}_manifest.yaml").write_text(plecs.manifest_yaml(p), encoding="utf-8")
    (out / f"{p.id}_parameters.m").write_text(plecs.parameters_m(p), encoding="utf-8")
    print(f"{out}: {p.id}_manifest.yaml, {p.id}_parameters.m ({plecs.NOT_EXECUTED})")
    return 0


def cmd_compare_csv(args) -> int:
    from driveflow.twin.export import plecs

    p = _profile(args)
    if args.write_example:
        plecs.write_csv(args.csv, p, _step(args), "driveflow.twin, the twin itself")
        print(f"{args.csv}: example written by the twin (SIMULATED)")
        return 0
    try:
        print(json.dumps(plecs.compare_csv(args.csv, p, _step(args)), indent=1))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


def cmd_run(args) -> int:
    """One simulated run of the FOC, or of an artifact, at a chosen operating point."""
    import numpy as np

    from driveflow.twin.experiment import simulate
    from driveflow.twin.gate import bench

    counts = args.encoder_counts
    if counts == "bench":
        try:
            counts = bench.encoder_counts()
        except bench.BenchError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    r = simulate(args.artifact or None, _profile(args), args.speed, args.load, args.duration, seed=args.seed, engine=args.engine, fault=args.fault, bus=args.bus, bus_capacitance_f=1e-3 * args.bus_mf, brake=args.brake, encoder_counts=counts)
    print(json.dumps(r["metrics"], indent=1))
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(out, **r["signals"])
        print(f"signals: {out}")
    return 0


def cmd_tune(args) -> int:
    import yaml

    from driveflow.twin.profile import REPO_ROOT
    from driveflow.twin.train import tune

    cfg = yaml.safe_load(Path(args.config or REPO_ROOT / "configs/motor_twin/training/tune_classical.yaml").read_text(encoding="utf-8"))
    if args.quick:
        cfg["conditions"], cfg["current_loop"]["n_init"], cfg["current_loop"]["iterations"], cfg["speed_loop"]["n_init"], cfg["speed_loop"]["iterations"] = [0, 6], 3, 2, 2, 1
    r = tune.tune(_profile(args), cfg, args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    print(f"{out}: multipliers {[round(m, 3) for m in r['multipliers']]}, objective {r['current_objective']:.3f} (current), {r['speed_objective']:.3f} (speed); 1 = the designed FOC")
    return 0


def _params(args, profile):
    from driveflow.twin.control.foc import design

    foc = design(profile)
    return foc.scaled(json.loads(Path(args.tuning).read_text(encoding="utf-8"))["multipliers"]) if args.tuning else foc


def cmd_train(args) -> int:
    """Residual policy by the differentiable twin. The output is a candidate artifact."""
    from driveflow.twin.train import pipeline

    p = _profile(args)
    folder, info = pipeline.train_residual(p, _params(args, p), Path(args.out), seed=args.seed, config=args.config, quick=args.quick)
    print(json.dumps({"artifact": str(folder), **info}, indent=1))
    return 0


def cmd_export(args) -> int:
    from driveflow.twin.export import artifact
    from driveflow.twin.targets.stage import TARGETS, stage

    folder = Path(args.artifact) if args.artifact else artifact.create(Path(args.out) / "artifact", _profile(args), _params(args, _profile(args)), name="foc")
    for t in TARGETS if args.target == "all" else [args.target]:
        print(f"{t}: {stage(t, folder, Path(args.out) / t)}")
    print(f"artifact: {folder}")
    return 0


def cmd_gate(args) -> int:
    from driveflow.twin.gate import checks, evidence, report

    if args.measure:
        for f in evidence.measure(args.artifact):
            print(f"measured: {f}")
    r = checks.run(args.artifact, args.topology, args.motor_profile, args.approval, bus=args.bus, bus_capacitance_f=1e-3 * args.bus_mf)
    j, m = report.write(r, args.out or Path(args.artifact) / f"gate_{args.topology}", f"python -m driveflow.twin gate --artifact {Path(args.artifact).name} --topology {args.topology}" + (f" --bus one_quadrant --bus-mf {args.bus_mf:g}" if args.bus == "one_quadrant" else ""))
    print(f"simulation: {r['verdicts']['simulation']}\nbring-up:   {r['verdicts']['bring_up']}\n{m}\n{j}")
    return 1 if "NO-GO" in r["verdicts"].values() else 0


def cmd_kit(args) -> int:
    from driveflow.twin.targets import kit

    if args.target != "c2000":
        print("error: only the C2000 has a measurement kit", file=sys.stderr)
        return 2
    if args.log:
        r = kit.read_log(args.out, args.log)
    elif args.artifact:
        r = kit.create(args.artifact, args.out)
    else:
        print("error: --artifact is needed to make a kit", file=sys.stderr)
        return 2
    print(json.dumps(r, indent=1))
    return 0


def cmd_testbench(args) -> int:
    """A long run of the test bench, faster than the motor would take."""
    from driveflow.twin.testbench import engine, modes, runner

    if args.list:
        for n in modes.names():
            m = modes.get(n)
            print(f"{n:10} {m['title']}: {m['text']}")
        print(modes.INSPIRED)
        return 0
    if not engine.available()[0]:
        print(f"error: {runner.NO_COMPILER}", file=sys.stderr)
        return 2
    try:
        hours = args.hours if args.hours is not None else (args.minutes / 60 if args.minutes is not None else None)
        ageing = {"kind": args.ageing, "final": modes.config()["ageing"][args.ageing].get("final", 0.0), "hours": hours or modes.get(args.mode)["total_s"] / 3600}
        s = runner.setup(artifact=args.artifact, mode=args.mode, total_s=None if hours is None else 3600 * hours, topology=args.topology, board=args.board, bus=args.bus, resistor=not args.no_resistor, seed=args.seed, ageing=ageing)
        shown = lambda k, n: print(f"\r{100 * k / n:5.1f} %", end="", file=sys.stderr, flush=True)
        r = runner.run(s, progress=shown)
    except (ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(file=sys.stderr)
    print(json.dumps({"label": r["label"], "mode": s["mode"], "topology": s["topology"], "bus": s["bus"], "state_hash": r["state_hash"], **r["summary"]}, indent=1))
    if args.out:
        import numpy as np

        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(out, t_s=r["overview"]["t_s"], **{f"{n}_{w}": v for n, d in r["overview"]["signals"].items() for w, v in d.items()})
        print(f"overview: {out}")
    return 0


def _counts(text: str):
    if text == "bench":
        return text
    n = int(text)
    if n < 4:
        raise argparse.ArgumentTypeError("the encoder counts per turn must be at least 4")
    return n


def _bus(s) -> None:
    s.add_argument("--bus", choices=("stiff", "one_quadrant"), default="stiff", help="one_quadrant: a capacitor and a source that absorbs nothing")
    s.add_argument("--bus-mf", type=float, default=5.0, help="capacitance of the one_quadrant bus in mF (assumed)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m driveflow.twin", description="Motor twin of SPADE. Everything is SIMULATED.")
    sub = ap.add_subparsers(dest="command", required=True)

    def add(name, func, text, profile="spade_pmsm_stock"):
        s = sub.add_parser(name, help=text, description=text)
        s.add_argument("--profile", default=profile, help="profile name or .yaml/.json file")
        s.set_defaults(func=func)
        return s

    s = add("profile", cmd_profile, "show a motor profile, or convert it between YAML and JSON")
    s.add_argument("--out", help="write it to this .yaml or .json file")
    s = add("plecs", cmd_plecs, "write the PLECS manifest template and parameter file (not executed in PLECS)")
    s.add_argument("--out", default="workspace/motor_twin/plecs")
    s = add("compare-csv", cmd_compare_csv, "NRMS between an external CSV (time_s, i_d_a, i_q_a, omega_rad_s) and the twin")
    s.add_argument("csv")
    s.add_argument("--write-example", action="store_true", help="write the twin's own response to this file instead")
    for flag, default in (("--u-d", -4.0), ("--u-q", 12.0), ("--omega0", 0.0), ("--load", 0.0), ("--duration", 0.05)):
        s.add_argument(flag, type=float, default=default)
    s = add("run", cmd_run, "simulate one operating point and print its metrics")
    s.add_argument("--artifact", help="artifact folder; default: the FOC designed from the profile")
    s.add_argument("--speed", type=float, default=200.0, help="rad/s")
    s.add_argument("--load", type=float, default=60.0, help="N·m, applied in the middle of the run")
    s.add_argument("--duration", type=float, default=0.6)
    s.add_argument("--engine", choices=("python", "c"), default="python")
    s.add_argument("--fault", help="fault kind, from the middle of the run")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--encoder-counts", type=_counts, help="counts per turn after quadrature, or `bench` for the value of bench/sensors.yaml; default: 16384, assumed")
    s.add_argument("--brake", action="store_true", help="the reference goes to zero at 65 %% of the run")
    _bus(s)
    s.add_argument("--out", help="write the signals to this .npz")
    s = add("tune", cmd_tune, "tune the FOC gains by Bayesian optimization on the partition `tuning`")
    s.add_argument("--config")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--quick", action="store_true", help="a small example, not a real tuning")
    s.add_argument("--out", default="workspace/motor_twin/tuning.json")
    s = add("train", cmd_train, "train the bounded residual on the differentiable twin; writes a candidate artifact")
    s.add_argument("--config")
    s.add_argument("--tuning", help="JSON of `tune`; default: the designed FOC")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--quick", action="store_true", help="a small example, not a real training")
    s.add_argument("--out", default="workspace/motor_twin/residual")
    s = add("export", cmd_export, "write the project folder of one board, or of the three")
    s.add_argument("--artifact", help="artifact folder; default: make one with the designed FOC")
    s.add_argument("--tuning", help="JSON of `tune`, used when no artifact is given")
    s.add_argument("--target", choices=("c2000", "esp32s3", "rpi5", "all"), default="all")
    s.add_argument("--out", default="workspace/motor_twin/export")
    s = sub.add_parser("gate", help="go/no-go report of an artifact", description="go/no-go report of an artifact")
    s.set_defaults(func=cmd_gate)
    s.add_argument("--artifact", required=True)
    s.add_argument("--profile", dest="motor_profile", help="default: the artifact's own profile")
    s.add_argument("--topology", choices=("T1", "T2", "T3"), default="T1")
    _bus(s)
    s.add_argument("--approval", help="approval file, written by the responsible person")
    s.add_argument("--measure", action="store_true", help="run parity, static review and every trip first (a few minutes)")
    s.add_argument("--out")
    s = sub.add_parser("testbench", help="long run of the simulated test bench", description="long run of the simulated test bench: operating mode, one-quadrant bus and braking resistor. SIMULATED.")
    s.set_defaults(func=cmd_testbench)
    s.add_argument("--list", action="store_true", help="the operating modes")
    s.add_argument("--mode", default="s1", help="operating mode, for example S5")
    s.add_argument("--hours", type=float, help="simulated hours; default: those of the mode")
    s.add_argument("--minutes", type=float, help="the same in minutes")
    s.add_argument("--artifact", default="foc")
    s.add_argument("--topology", choices=("T1", "T2", "T3", "one"), default="T2", help="one: a single board does everything, as in the page")
    s.add_argument("--board", choices=("c2000", "esp32s3", "rpi5"), default="c2000", help="which one, with --topology one; the numbers are the same")
    s.add_argument("--bus", choices=("stiff", "one_quadrant"), default="one_quadrant")
    s.add_argument("--no-resistor", action="store_true", help="without the braking resistor")
    s.add_argument("--ageing", choices=("none", "phase_resistance", "magnet", "current_offset"), default="none", help="slow synthetic ageing, not a life prediction")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--out", help="write the overview to this .npz")
    s = sub.add_parser("kit", help="measurement kit of the C2000 (builds files, never loads a board)", description="measurement kit of the C2000")
    s.set_defaults(func=cmd_kit)
    s.add_argument("--target", default="c2000")
    s.add_argument("--artifact")
    s.add_argument("--out", required=True)
    s.add_argument("--log", help="serial text of the replay: turns it into evidence")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
