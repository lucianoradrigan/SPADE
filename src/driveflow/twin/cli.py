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
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
