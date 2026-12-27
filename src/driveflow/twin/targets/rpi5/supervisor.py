"""Raspberry Pi 5 in the SPADE motor twin: supervision at 10 ms. **Never inside the current loop.**

    python3 supervisor.py --selftest

- jerk-limited speed trajectory, sent to the ESP32-S3;
- JSONL log of what the lower boards report;
- condition monitoring: slow trends of the detector score and of the winding temperature.

NumPy only, no import from SPADE. NOT EXECUTED ON A RASPBERRY PI: it has run on a PC. Its messages are
suggestions that need verification, and no message of this board can raise a limit of the C2000."""

from __future__ import annotations

import argparse
import collections
import json
import sys

import numpy as np

PERIOD_S = 0.010


class JerkLimitedSpeed:
    """Speed trajectory with bounded acceleration and jerk, for a target that may change at any time."""

    def __init__(self, accel_max: float, jerk_max: float, speed_max: float, period_s: float = PERIOD_S):
        self.a_max, self.j_max, self.w_max, self.dt = accel_max, jerk_max, speed_max, period_s
        self.w = self.a = 0.0

    def step(self, target: float) -> float:
        target = float(np.clip(target, -self.w_max, self.w_max)) if np.isfinite(target) else 0.0
        dj = self.j_max * self.dt
        if abs(target - self.w) <= dj * self.dt and abs(self.a) <= dj:
            self.w, self.a = target, 0.0
            return self.w
        # the error that will remain once the present acceleration has been brought back to zero
        e = target - self.w - 0.5 * self.a * abs(self.a) / self.j_max - 0.5 * self.a * self.dt
        want = np.sign(e) * min(self.a_max, abs(e) / self.dt)
        self.a += float(np.clip(want - self.a, -dj, dj))
        self.w += self.a * self.dt
        return self.w


class ConditionMonitor:
    """Least-squares trend over the last ``size`` samples of each signal, one sample every 100 ms."""

    def __init__(self, size: int = 600, temp_limit_c: float = 155.0):
        self.data = collections.deque(maxlen=size)
        self.temp_limit = temp_limit_c

    def add(self, t_s: float, score: float, temp_c: float | None) -> dict:
        """``temp_c`` is ``None`` when no temperature arrives: there is no trend then, and the output says so."""
        self.data.append((t_s, score, np.nan if temp_c is None else temp_c))
        d = np.array(self.data)
        out = {"alarm_share": float((d[:, 1] > 1.0).mean()), "temp_slope_c_per_s": None, "seconds_to_temp_limit": None, "temperature": "measured", "label": "AI SUGGESTION - REQUIRES VERIFICATION"}
        if not np.isfinite(d[:, 2]).all():
            out["temperature"] = "protection not available: no temperature channel"
        elif len(d) >= 10 and np.ptp(d[:, 0]) > 0:
            slope = float(np.polyfit(d[:, 0] - d[0, 0], d[:, 2], 1)[0])
            out["temp_slope_c_per_s"] = slope
            if slope > 1e-6:
                out["seconds_to_temp_limit"] = max(0.0, (self.temp_limit - temp_c) / slope)
        return out


class Supervisor:
    def __init__(self, log, accel_max: float = 400.0, jerk_max: float = 8000.0, speed_max: float = 314.0):
        self.path, self.monitor, self.log, self.k = JerkLimitedSpeed(accel_max, jerk_max, speed_max), ConditionMonitor(), log, 0
        self.health = {}

    def step(self, target: float, status: dict | None = None) -> float:
        """One 10 ms period: returns the reference to send; ``status`` is the last report from below."""
        ref = self.path.step(target)
        if status and self.k % 10 == 0:
            self.health = self.monitor.add(self.k * PERIOD_S, status.get("score", -1.0), status.get("temp_c"))
            if self.log is not None:
                self.log.write(json.dumps({"t_s": round(self.k * PERIOD_S, 3), "ref_rad_s": round(ref, 4), **status, **self.health}) + "\n")
        self.k += 1
        return ref


def selftest() -> int:
    sup = Supervisor(None)
    w = np.array([sup.step(200.0 if k < 150 else -100.0, {"score": 0.2, "temp_c": 25 + 0.01 * k}) for k in range(500)])
    a = np.diff(w) / PERIOD_S
    ok = abs(w[149] - 200) < 1e-6 and abs(w[-1] + 100) < 1e-6 and w.max() <= 200.5 and np.abs(a).max() <= 400.001 and np.abs(np.diff(a)).max() / PERIOD_S <= 8000.1
    print({"ok": bool(ok), "max_speed": float(w.max()), "max_accel": float(np.abs(a).max()), "max_jerk": float(np.abs(np.diff(a)).max() / PERIOD_S), "health": sup.health})
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true")
    if not ap.parse_args().selftest:
        ap.error("no link to a board is implemented: only --selftest runs here")
    sys.exit(selftest())
