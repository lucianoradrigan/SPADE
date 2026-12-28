"""Where the residual detector gives an opinion (finding AI-N88). One rule for the page and the test bench:
``configs/motor_twin/detector_limits.yaml``. It changes neither the network nor its thresholds."""

from __future__ import annotations

import functools

import yaml

from driveflow.twin.profile import REPO_ROOT

PATH = REPO_ROOT / "configs" / "motor_twin" / "detector_limits.yaml"
LOW_CURRENT = "Not evaluated: current too low"
WEAK_NAMES = {"resistance_asymmetry": "a resistance asymmetry", "current_gain": "a gain error of a current sensor"}


@functools.lru_cache(maxsize=1)
def limits() -> dict:
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))


def out_of_range() -> str:
    lo, hi = limits()["speed_rad_s"]
    return f"Not evaluated: speed outside {lo:g} to {hi:g} rad/s, where it was measured"


def refusal(i_q_a: float, speed_rad_s: float) -> str | None:
    """Why there is no opinion at this point, or ``None``."""
    c = limits()
    if not c["speed_rad_s"][0] <= abs(speed_rad_s) <= c["speed_rad_s"][1]:
        return out_of_range()
    return LOW_CURRENT if abs(i_q_a) < c["min_iq_a"] else None


def weak_text() -> str:
    c = limits()
    return f"Between {c['min_iq_a']:g} and {c['weak_below_iq_a']:g} A of i_q it can miss {' or '.join(WEAK_NAMES[k] for k in c['weak'])}."


def weak(i_q_a: float) -> str | None:
    """The warning between the limit and the current from which every fault is detected well."""
    return weak_text() if limits()["min_iq_a"] <= abs(i_q_a) < limits()["weak_below_iq_a"] else None
