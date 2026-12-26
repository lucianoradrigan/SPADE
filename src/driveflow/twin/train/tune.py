"""A. Classical tuning of the FOC, the rival of every learned policy (round document, MT6.1).

Two stages with ``optim.bayes``: the current gains against the tracking error over recorded current
references, then the speed gains against the load rejection. Every objective is a ratio to the designed
FOC on the same conditions, so 1.0 means "no better than the design"."""

from __future__ import annotations

import numpy as np

from driveflow.optim.bayes import bayes_opt
from driveflow.twin import randomize, sweep
from driveflow.twin.control.foc import FocController, FocParams, design


class TuningProblem:
    def __init__(self, profile, index, penalty: dict):
        self.profile, self.penalty = profile, penalty
        self.base = design(profile)
        self.i_max = profile.si()["i_max"]
        self.cond = randomize.conditions("tuning", index)
        self.stock = self._run(self.base, record_refs=True)
        self.refs = self.stock.pop("refs")
        self.replayed = self._run(self.base, i_ref=self.refs)

    def _run(self, params, **kw):
        return sweep.run_group(self.profile, self.cond, lambda n: FocController(params, n), **kw)

    def _penalty(self, r) -> float:
        over = np.maximum(r["peak_a"] / self.i_max - self.penalty["peak_factor"], 0.0).max()
        over += np.maximum(r["ripple_a"] / self.i_max - self.penalty["ripple_frac"], 0.0).max()
        return self.penalty["weight"] * float(over) + 100.0 * float(r["bad"].any())

    def current(self, x) -> float:
        r = self._run(self.base.scaled([x[0], x[1], x[2], 1.0, 1.0]), i_ref=self.refs)
        if r["bad"].any():
            return 100.0
        return float(np.median(r["tracking_rms_a"] / self.replayed["tracking_rms_a"])) + self._penalty(r)

    def speed(self, x, current_x) -> float:
        r = self._run(self.base.scaled([*current_x, x[0], x[1]]))
        if r["bad"].any():
            return 100.0
        return float(np.median(r["speed_rms_after_load_rad_s"] / self.stock["speed_rms_after_load_rad_s"])) + self._penalty(r)


def tune(profile, cfg: dict, seed: int) -> dict:
    p = TuningProblem(profile, range(*cfg["conditions"]), cfg["penalty"])
    c, s = cfg["current_loop"], cfg["speed_loop"]
    one = bayes_opt(p.current, c["bounds"], n_init=c["n_init"], iterations=c["iterations"], seed=seed)
    two = bayes_opt(lambda x: p.speed(x, one.x_best), s["bounds"], n_init=s["n_init"], iterations=s["iterations"], seed=seed)
    return {"seed": seed, "multipliers": [*map(float, one.x_best), *map(float, two.x_best)], "current_objective": one.f_best, "speed_objective": two.f_best,
            "evaluations": one.n_evaluations + two.n_evaluations, "current_history": one.best_so_far.tolist(), "speed_history": two.best_so_far.tolist()}


def tuned_params(profile, multipliers) -> FocParams:
    return design(profile).scaled(multipliers)
