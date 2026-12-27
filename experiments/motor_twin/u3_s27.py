"""U3 (2026-12-27): finding S-27 by kind of load (criteria.md, section 5.6). Braking to zero on a one-quadrant bus of
20 mF, designed FOC in the C core, 1,000 loaded `validation` motors with each load.

    python -m experiments.motor_twin.u3_s27"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import concurrent.futures as cf

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.export import artifact
from driveflow.twin.gate import braking, evidence
from driveflow.twin.library import SHIPPED
from driveflow.twin.plant.twin_plant import TwinOptions, TwinPlant
from driveflow.twin.train.detector import wilson
from experiments.motor_twin import common

CAPACITANCE_F, SMOOTH_RAD_S = 20e-3, 0.5
LOADS = {"constant": "constant torque (a hanging weight)", "opposing": "only opposes the motion (friction)"}
OVERSPEED = next(b for b, t in cbridge.TRIPS.items() if t == "overspeed")


class OpposingLoad(TwinPlant):
    """The load's magnitude, always against the speed; proportional to the speed under 0.5 rad/s."""

    def reset(self, *a, **kw):
        out = super().reset(*a, **kw)
        self._magnitude = np.abs(self.load)
        return out

    def _advance(self, u, dt_s):
        self.load = self._magnitude * np.clip(self.x[2] / SMOOTH_RAD_S, -1.0, 1.0)
        return super()._advance(u, dt_s)


def _job(job):
    kind, index = job
    art = artifact.load(SHIPPED / "foc")
    r = braking.episode(art["profile"], art["controller"], braking.running("validation", index, True), TwinOptions(bus="one_quadrant", bus_capacitance_f=CAPACITANCE_F), braking.OBSERVE_S, False,
                        plant_class=OpposingLoad if kind == "opposing" else TwinPlant)
    return kind, {k: r[k] for k in ("trips", "stop_s", "peak_v", "reverse_rad_s")}


def main():
    parts = [range(k, k + 250) for k in range(0, 1000, 250)]
    with cf.ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(_job, [(k, p) for k in LOADS for p in parts]))
    out = {}
    for kind in LOADS:
        r = {k: np.concatenate([d[k] for kk, d in rows if kk == kind]) for k in ("trips", "stop_s", "peak_v", "reverse_rad_s")}
        over, volt, n = int(((r["trips"] & OVERSPEED) > 0).sum()), int(((r["trips"] & braking.OVERVOLTAGE) > 0).sum()), len(r["trips"])
        out[kind] = {"runs": n, "overspeed_trips": over, "overspeed_wilson": wilson(over, n), "overvoltage_trips": volt, "overvoltage_wilson": wilson(volt, n), "any_trip": int((r["trips"] != 0).sum()),
                     "stopped": int(np.isfinite(r["stop_s"]).sum()), "reverse_max_rad_s": float(r["reverse_rad_s"].max()), "reversed_over_1_rad_s": int((r["reverse_rad_s"] > 1.0).sum())}
    art = artifact.load(SHIPPED / "foc")
    t2 = evidence.read(art, "braking")[0]["B2"]["20 mF"]["cells"][0]
    same = (t2["other_trips"].get("overspeed", 0), t2["overvoltage_trips"]) == (out["constant"]["overspeed_trips"], out["constant"]["overvoltage_trips"])
    pc = lambda w: f"[{100 * w['low']:.1f}, {100 * w['high']:.1f}] %"
    a, b = out["constant"], out["opposing"]
    body = f"""Definition: [`criteria.md`](criteria.md), section 5.6, committed before running it. Artifact `{art['manifest']['id']}`, C core, bus `one_quadrant`, 20 mF (assumed), 1.5 s after the reference goes to zero. S-27 has no criterion: these are counts.

| Load | Overspeed trips, 95 % Wilson | Overvoltage trips | Stopped within 1.5 s | Turned backwards faster than 1 rad/s | Highest speed backwards |
|---|---|---|---|---|---|
""" + "\n".join(f"| {LOADS[k].capitalize()} | **{r['overspeed_trips']} of {r['runs']:,}** {pc(r['overspeed_wilson'])} | {r['overvoltage_trips']} {pc(r['overvoltage_wilson'])} | {r['stopped']} | {r['reversed_over_1_rad_s']} | {r['reverse_max_rad_s']:.1f} rad/s |" for k, r in out.items()) + f"""

- **S-27 depends on the kind of load.** With a torque that keeps pushing after the stop, the motor turns backwards until the overspeed trip in {a['overspeed_trips']} of {a['runs']:,} runs. With a load that only opposes the motion, in {b['overspeed_trips']}.
- After the trip the output is off and the constant torque keeps accelerating the motor: that is the highest speed backwards of the first row.
- **Same counts as T2 for the constant torque:** {'yes' if same else '**no**'}.
- **Exploration before this run** (Luciano, `tuning` seeds 17000–17299): 104 of 300 and 0 of 300.
- **What it means for the bench:** a fan, a brake or friction does not show it; a hanging weight, a crane or a second machine that keeps its torque does. The braking resistor decided for the bench keeps the bus under the +13 % where the limit starts, so the drive would keep its holding torque. **That was not simulated here:** the twin has no braking resistor and its value is not defined.
- **S-27 stays open.** The braking rule did not change."""
    common.write("u3_s27", "U3 — S-27 depends on the kind of load", {"capacitance_f": CAPACITANCE_F, "loads": out, "same_counts_as_t2": same, "artifact": art["manifest"]["id"], "core_sha256": artifact.core_sha256()}, body, "python -m experiments.motor_twin.u3_s27")


if __name__ == "__main__":
    main()
