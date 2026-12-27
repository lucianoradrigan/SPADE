"""W1 (2026-12-27): current with the output open and a phase fault in `TwinPlant`, against the C bench (finding S-30).

    python -m experiments.motor_twin.w1_open_output"""

from __future__ import annotations

import argparse

import numpy as np

from driveflow.twin.export import artifact
from driveflow.twin.library import SHIPPED
from driveflow.twin.plant.faults import Fault
from driveflow.twin.plant.twin_plant import Conditions, TwinOptions, TwinPlant
from driveflow.twin.testbench import engine
from experiments.motor_twin import common

ON, STEPS = 200, 4000
CASES = ((None, 0.0), ("resistance_asymmetry", 0.5), ("open_phase", 1.0))


def currents(kind, severity: float, omega: float, block: int | None) -> np.ndarray:
    """Current amplitude at each period: 20 ms with voltage, then the output open. ``block`` None: `TwinPlant`."""
    art, one = artifact.load(SHIPPED / "foc"), lambda v: np.array([v], dtype=float)
    duty = np.where(np.arange(STEPS)[:, None] < ON, [[0.52, 0.5, 0.48]], 0.5)
    gates = (np.arange(STEPS) < ON).astype(np.int32)
    if block is None:
        p = TwinPlant(TwinOptions())
        p.reset(art["profile"], Conditions(n_env=1, omega0_rad_s=one(omega), omega_ref_rad_s=one(omega), load_nm=one(0), seeds=np.array([1]), faults=[Fault(kind, 0.0, severity, 1)] if kind else None))
        return np.array([np.hypot(o.i_d_a[0], o.i_q_a[0]) for o in (p.step_duty(duty[k: k + 1], [bool(gates[k])]).true for k in range(STEPS))])
    b, out = engine.Bench(engine.configure(art["profile"], art, bus="stiff", noise=False, start_running=True, load_type="constant", plant={"omega0": omega, "block_faulted": block})), np.empty((STEPS, 8))
    b.lib.tb_replay_fault(b.at, engine.FAULTS.index(kind or "none"), severity, 1, 0.0)
    b.lib.tb_replay(b.at, STEPS, duty.ctypes.data, gates.ctypes.data, np.zeros(STEPS).ctypes.data, out.ctypes.data)
    return np.hypot(out[:, 0], out[:, 1])


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    rows = [{"fault": kind or "none", "omega0_rad_s": w, **{name: float(currents(kind, s, w, block)[STEPS // 2:].mean()) for name, block in (("twin_plant_a", None), ("bench_a", 1))}} for kind, s in CASES for w in (0.0, 60.0)]
    lines = ["| Fault | Speed at the start | `TwinPlant` | Test bench |", "|---|---|---|---|"] + [f"| {r['fault']} | {r['omega0_rad_s']:g} rad/s | {r['twin_plant_a']:.1f} A | {r['bench_a']:.1f} A |" for r in rows]
    body = "Mean current amplitude from 0.18 s to 0.38 s after the output opens. The diodes should have ended it within a few milliseconds.\n\n" + "\n".join(lines) + """

**Cause.** With the output open, `TwinPlant` applies the voltage of the diodes, which opposes each phase current, for a whole period of 100 µs. When a current would change sign it is blocked (`_block`), but the motors with an open phase or unequal resistances leave the period by another path that skips it: the current goes back and forth around zero.

**Effect.** Only after a trip or an emergency stop with one of these two faults. Currents with the output on, the trips and the detector's data are not affected. The bench blocks them (`block_faulted = 1`); K1 uses 0 to compare with `TwinPlant` as it is."""
    common.write("w1_open_output", "W1: current with the output open and a phase fault (S-30)", {"rows": rows}, body, "python -m experiments.motor_twin.w1_open_output")


if __name__ == "__main__":
    main()
