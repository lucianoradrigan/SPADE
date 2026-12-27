"""Multirate software-in-the-loop: the twin, the C core and the upper boards, each at its own period.

    T1  C2000 alone                                   its own speed request
    T2  C2000 + ESP32-S3                              reference (1 ms) and residual windows over the link
    T3  C2000 + ESP32-S3 + Raspberry Pi 5             trajectory at 10 ms on top

The current loop, the protections, the residual, the detector and the framing are the C code. The two
schedulers are Python copies of ``targets/esp32s3/main/main.c`` and the module
``targets/rpi5/supervisor.py`` itself. The link has delay, jitter and loss; its numbers are ``assumed``.
SIMULATED."""

from __future__ import annotations

import dataclasses
import heapq
import importlib.util
from pathlib import Path

import numpy as np

from driveflow.twin import cbridge
from driveflow.twin.export import artifact
from driveflow.twin.plant import pmsm
from driveflow.twin.plant.twin_plant import PERIOD_S, Conditions, TwinPlant

TOPOLOGIES = ("T1", "T2", "T3")
SLOPE_RAD_S_PER_MS = 0.5  # the one of main.c
RPI_ACCEL_RAD_S2 = 400.0  # the one of supervisor.py
RPI_TIMEOUT_MS = 200      # without a trajectory for this long the ESP32-S3 asks for zero


@dataclasses.dataclass(frozen=True)
class LinkModel:
    delay_s: float
    jitter_s: float
    loss: float
    corrupt: float = 0.0


#: assumed: no wiring exists yet
C2000_ESP32 = LinkModel(0.0003, 0.0005, 0.01, 0.001)
ESP32_RPI = LinkModel(0.002, 0.003, 0.02)


class Channel:
    """One direction of a link. ``down_from_s`` cuts it for good."""

    def __init__(self, model: LinkModel, rng, down_from_s: float = np.inf):
        self.m, self.rng, self.down, self.queue, self.n = model, rng, down_from_s, [], 0
        self.sent = self.lost = 0

    def send(self, t: float, item):
        self.sent += 1
        if t >= self.down or self.rng.uniform() < self.m.loss:
            self.lost += 1
            return
        if self.rng.uniform() < self.m.corrupt and isinstance(item, np.ndarray):
            item = item.copy()
            item[self.rng.integers(len(item))] ^= 1 << int(self.rng.integers(8))
        self.n += 1
        heapq.heappush(self.queue, (t + self.m.delay_s + self.rng.uniform(0, self.m.jitter_s), self.n, item))

    def receive(self, t: float) -> list:
        out = []
        while self.queue and self.queue[0][0] <= t + 1e-12:
            out.append(heapq.heappop(self.queue)[2])
        return out


def _supervisor_module():
    path = Path(__file__).resolve().parent / "targets" / "rpi5" / "supervisor.py"
    spec = importlib.util.spec_from_file_location("spade_rpi5_supervisor", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(art: dict, topology: str, cond: Conditions, seed: int = 0, cut_link_s: float = np.inf, cut_rpi_s: float = np.inf, log=None) -> dict:
    """One motor. ``art`` is a loaded artifact; ``cut_link_s`` cuts the C2000's link at that instant."""
    if topology not in TOPOLOGIES or cond.n_env != 1:
        raise ValueError(f"topology must be one of {TOPOLOGIES} and the condition a single motor")
    rng = np.random.default_rng([seed, 31])
    target, steps = float(np.max(cond.omega_ref_rad_s) if np.ndim(cond.omega_ref_rad_s) else cond.omega_ref_rad_s), int(round(float(np.max(cond.duration_s)) / PERIOD_S))
    plant, ctrl = TwinPlant(), artifact.core(art)
    residual, detector = cbridge.ResidualC(art["detector"]), cbridge.DetectorC(art["detector"])
    down, up = Channel(C2000_ESP32, rng, cut_link_s), Channel(C2000_ESP32, rng, cut_link_s)
    rpi_down, rpi_up = Channel(ESP32_RPI, rng, cut_rpi_s), Channel(ESP32_RPI, rng, cut_rpi_s)
    rx_c2000, rx_esp = cbridge.LinkRx(), cbridge.LinkRx()
    esp = {"ref": 0.0, "request": 0.0, "seq": 0, "age": 0, "windows": [], "score": -1.0, "scores": []}
    sup = _supervisor_module().Supervisor(log) if topology == "T3" else None
    out = plant.reset(art["profile"], cond)
    link_ref, rpi_status, trace, enable = 0.0, None, np.empty((steps, 6)), np.empty(steps, dtype=np.uint32)
    linked = topology != "T1"
    for k in range(steps):
        t, m = k * PERIOD_S, out.measured
        fresh = False
        if linked:
            for frame in down.receive(t):
                for kind, _, payload in rx_c2000.feed(frame):
                    if kind == cbridge.LINK_REFERENCE:
                        link_ref, fresh = float(payload[0]), True
            if k % 1000 == 0 and k:                      # 100 ms: detector task of the ESP32-S3
                for w in esp["windows"]:
                    esp["score"] = detector.window(w)
                    esp["scores"].append((t, esp["score"]))
                esp["windows"] = []
            if k % 10 == 0:                              # 1 ms: reference task of the ESP32-S3
                for frame in up.receive(t):
                    esp["windows"] += [p for kind, _, p in rx_esp.feed(frame) if kind == cbridge.LINK_WINDOW]
                if topology == "T3":
                    esp["age"] += 1
                    for value in rpi_down.receive(t):
                        esp["request"], esp["age"] = value, 0
                    if esp["age"] > RPI_TIMEOUT_MS:
                        esp["request"] = 0.0
                else:
                    esp["request"] = target
                esp["ref"] += float(np.clip(esp["request"] - esp["ref"], -SLOPE_RAD_S_PER_MS, SLOPE_RAD_S_PER_MS))
                down.send(t, cbridge.link_encode(cbridge.LINK_REFERENCE, esp["seq"], esp["ref"]))
                esp["seq"] += 1
            if topology == "T3" and k % 100 == 0:        # 10 ms: supervision
                for s in rpi_up.receive(t):
                    rpi_status = s
                rpi_down.send(t, sup.step(target, rpi_status))
                rpi_up.send(t, {"omega_rad_s": float(m.omega_rad_s[0]), "temp_c": float(m.temp_c[0]), "score": esp["score"]})
        ref = link_ref if linked else target
        flags = (cbridge.FLAG_LINK_USED | (cbridge.FLAG_LINK_FRESH if fresh else 0)) if linked else 0
        packed = cbridge.pack_measured(m, flags)
        duty, en = ctrl.step_packed(packed, ref)
        u = pmsm.abc_to_ab(*(duty[0] * float(m.v_dc_v[0])))
        w = residual.step(packed, u, ref, (ctrl.ctrl[0].i_d_ref, ctrl.ctrl[0].i_q_ref))
        if linked and w is not None:
            up.send(t, cbridge.link_encode(cbridge.LINK_WINDOW, k, w))
        enable[k] = en[0]
        out = plant.step_duty(duty, en & cbridge.OUT_VALID)
        s = out.true
        trace[k] = s.omega_rad_s[0], s.i_d_a[0], s.i_q_a[0], ref, s.torque_nm[0], s.temp_winding_c[0]
    trips = int(ctrl.field("trips")[0])
    return {"t_s": PERIOD_S * np.arange(1, steps + 1), "omega": trace[:, 0], "i_d": trace[:, 1], "i_q": trace[:, 2], "ref": trace[:, 3], "torque": trace[:, 4], "temp": trace[:, 5], "enable": enable,
            "trips": cbridge.trip_names(trips), "state": ctrl.states()[0], "scores": esp["scores"], "messages": {"sent": down.sent, "lost": down.lost, "rejected": rx_c2000.rejected}, "target": target}
