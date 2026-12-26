"""The C core on the PC: builds ``csrc`` with gcc into a temporary folder and runs it in batches.

It is the same ``spade_ctrl.c`` and ``spade_safety.c`` the boards get (float32), always as a DRY_RUN
build. Without gcc (Windows) :func:`available` is False, the C tests are skipped with that reason and
the twin works with the Python controller."""

from __future__ import annotations

import ctypes
import functools
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from driveflow.twin.control import limits as lim
from driveflow.twin.control.foc import FocParams
from driveflow.twin.plant.sensors import SensorConfig, observer_gains
from driveflow.twin.plant.twin_plant import Measured

CSRC = Path(__file__).resolve().parent / "csrc"
KIT = Path(__file__).resolve().parents[1] / "ai" / "c2000_kit"      # spade_dense and spade_relu
CORE_SOURCES = tuple(CSRC / f"spade_{n}.c" for n in ("ctrl", "safety", "detect", "link"))
CORE_HEADERS = tuple(p.with_suffix(".h") for p in CORE_SOURCES)
WATCH_SOURCES, WATCH_HEADERS = (CSRC / "spade_dnet.c",), (CSRC / "spade_dnet.h",)      # the detector network: not for the C2000
NN_SOURCES, NN_HEADERS = (KIT / "spade_nn.c",), (KIT / "spade_nn.h",)
STRICT = ("-std=c99", "-Wall", "-Wextra", "-Wconversion", "-Werror")
TABLE_POINTS, MAX_WEIGHTS, MAX_BIASES, MAX_LAYERS = 65, 100, 26, 3

STATES = {0: "DRY_RUN", 1: "ARMED", 2: "SAFE_BRINGUP", 3: "TRIPPED"}
TRIPS = {0x1: "overcurrent", 0x2: "overvoltage", 0x4: "undervoltage", 0x8: "overspeed", 0x10: "overtemperature", 0x20: "nan", 0x40: "current_sum",
         0x80: "frozen_sensor", 0x100: "open_phase", 0x200: "period_overrun", 0x400: "watchdog", 0x800: "link_loss", 0x1000: "bringup_time_limit"}
FLAG_OVERRUN, FLAG_WATCHDOG, FLAG_LINK_USED, FLAG_LINK_FRESH, FLAG_START, FLAG_NO_TEMP = 1, 2, 4, 8, 16, 32
OUT_GATES, OUT_VALID, OUT_ASC = 1, 2, 4

F, I, U = ctypes.c_float, ctypes.c_int32, ctypes.c_uint32


class CLimits(ctypes.Structure):
    _fields_ = [(n, F) for n in ("i_trip", "v_dc_max", "v_dc_min", "omega_trip", "temp_trip", "i_sum_trip", "omega_ref_max", "frozen_omega_min", "open_i_min", "open_ratio", "omega_stop", "ramp_step", "v_brake_lo", "v_brake_hi")] + [
        (n, I) for n in ("frozen_periods", "link_periods", "ramp_periods", "safe_state_asc", "bringup_periods")] + [(n, F) for n in ("bringup_omega_max", "bringup_t_max", "bringup_v_frac")]


class CParams(ctypes.Structure):
    _fields_ = [(n, F) for n in ("pole_pairs", "l_d", "l_q", "psi_p", "kp_d", "kp_q", "ki_d_ts", "ki_q_ts", "kp_w", "ki_w_ts", "t_max", "w_ref_step", "comp_s", "est_kp_ts", "est_ki_ts", "period_s")] + [
        ("speed_divider", I), ("table_d", F * TABLE_POINTS), ("table_q", F * TABLE_POINTS), ("net_layers", I), ("net_width", I * MAX_LAYERS), ("net_limit", F),
        ("net_in_scale", F * 6), ("net_w", F * MAX_WEIGHTS), ("net_b", F * MAX_BIASES), ("limits", CLimits)]


class CSafety(ctypes.Structure):
    _fields_ = [("state", I), ("trips", U), ("first_trip", U)] + [(n, I) for n in ("frozen_theta", "frozen_a", "frozen_b", "frozen_c")] + [
        (n, F) for n in ("last_theta", "last_a", "last_b", "last_c", "open_angle", "open_skipped", "open_sum_a", "open_sum_b", "open_sum_c")] + [
        ("link_age", I), ("link_lost", I), ("link_ref", F), ("ramp_count", I), ("bringup_count", I), ("started", I)]


class CCtrl(ctypes.Structure):
    _fields_ = [("p", ctypes.POINTER(CParams))] + [(n, F) for n in ("int_d", "int_q", "int_w", "rem_d", "rem_q", "rem_w", "i_d_ref", "i_q_ref", "torque_ref", "w_ref")] + [("count", I), ("started", I), ("limited", I), ("safety", CSafety)]


MEAS = np.dtype([("i_a", "f4"), ("i_b", "f4"), ("i_c", "f4"), ("theta_e", "f4"), ("omega_m", "f4"), ("v_dc", "f4"), ("temp_c", "f4"), ("flags", "u4")])
OUT = np.dtype([("duty_a", "f4"), ("duty_b", "f4"), ("duty_c", "f4"), ("enable", "u4")])


def params_values(foc: FocParams, si: dict, residual=None, sensor: SensorConfig | None = None) -> dict:
    """Plain values of ``spade_params_t`` (float64 or int), the single source of the ctypes struct and of
    the C initializer the exporter writes."""
    kp, ki = observer_gains((sensor or SensorConfig()).speed_bandwidth_rad_s, foc.period_s)
    if len(foc.table_d) != TABLE_POINTS:
        raise ValueError(f"the core has a table of {TABLE_POINTS} points, got {len(foc.table_d)}")
    layers = residual.weights if residual is not None and residual.enabled else []
    pad = lambda v, n: [float(x) for x in v] + [0.0] * (n - len(v))
    return {
        "pole_pairs": foc.pole_pairs, "l_d": foc.l_d, "l_q": foc.l_q, "psi_p": foc.psi_p, "kp_d": foc.kp_d, "kp_q": foc.kp_q,
        "ki_d_ts": foc.ki_d * foc.period_s, "ki_q_ts": foc.ki_q * foc.period_s, "kp_w": foc.kp_w, "ki_w_ts": foc.ki_w * foc.period_s * foc.speed_divider,
        "t_max": foc.t_max, "w_ref_step": foc.accel_max * foc.period_s * foc.speed_divider, "comp_s": foc.comp_periods * foc.period_s,
        "est_kp_ts": kp, "est_ki_ts": ki, "period_s": foc.period_s, "speed_divider": int(foc.speed_divider),
        "table_d": [float(v) for v in foc.table_d], "table_q": [float(v) for v in foc.table_q],
        "net_layers": len(layers), "net_width": [len(b) for _, b in layers] + [0] * (MAX_LAYERS - len(layers)), "net_limit": float(residual.limit) if layers else 0.0,
        "net_in_scale": pad(residual.in_scale if layers else [], 6), "net_w": pad(np.concatenate([w.ravel() for w, _ in layers]) if layers else [], MAX_WEIGHTS),
        "net_b": pad(np.concatenate([b for _, b in layers]) if layers else [], MAX_BIASES),
        "limits": lim.protection_limits(si, foc),
    }


def c_params(values: dict) -> CParams:
    p = CParams()
    for name, ctype in CParams._fields_:
        v = values[name]
        if name == "limits":
            p.limits = CLimits(**v)
        elif isinstance(v, list):
            setattr(p, name, ctype(*v))
        else:
            setattr(p, name, v)
    return p


def available() -> tuple[bool, str]:
    if os.name == "nt":
        return False, "the C core is built with gcc on Linux and macOS only"
    if shutil.which("gcc") is None:
        return False, "gcc is not installed"
    return True, ""


def compile_library(out: Path, flags=()) -> None:
    cmd = ["gcc", *STRICT, "-O2", "-ffp-contract=off", "-fPIC", "-shared", *flags, f"-I{CSRC}", f"-I{KIT}", *map(str, CORE_SOURCES), *map(str, WATCH_SOURCES), str(CSRC / "host_bridge.c"), *map(str, NN_SOURCES), "-lm", "-o", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gcc failed:\n{r.stderr[-3000:]}")


@functools.lru_cache(maxsize=1)
def library():
    ok, why = available()
    if not ok:
        raise RuntimeError(why)
    sources = [*CORE_SOURCES, *CORE_HEADERS, *WATCH_SOURCES, *WATCH_HEADERS, CSRC / "host_bridge.c", *NN_SOURCES, *NN_HEADERS]
    key = hashlib.sha256(b"".join(p.read_bytes() for p in sources) + repr(STRICT).encode()).hexdigest()[:16]
    folder = Path(tempfile.gettempdir()) / f"spade_motor_twin_{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.stat().st_uid != os.getuid():
        raise RuntimeError(f"{folder} belongs to another user")
    so = folder / f"spade_core_{key}.so"
    if not so.exists():
        tmp = folder / f"{key}.{os.getpid()}.tmp.so"
        compile_library(tmp)
        os.replace(tmp, so)
    lib = ctypes.CDLL(str(so))
    vp = ctypes.c_void_p
    lib.spade_batch_init.argtypes = [vp, I, vp]
    lib.spade_batch_step.argtypes = [vp, I, vp, vp, I, vp]
    lib.spade_replay.argtypes = [vp, I, vp, vp, vp]
    lib.spade_est_replay.argtypes = [I, vp, F, vp, vp]
    lib.spade_resid_step.argtypes, lib.spade_resid_step.restype = [vp, vp, vp, F, F, F, F, F, vp], I
    lib.spade_batch_resid.argtypes, lib.spade_batch_resid.restype = [vp, I, vp, vp, vp, vp, vp], I
    lib.spade_batch_resid_init.argtypes, lib.spade_batch_resid_init.restype = [vp, I], None
    lib.spade_detect_run.argtypes, lib.spade_detect_run.restype = [vp, vp, vp, vp, vp], None
    lib.spade_link_encode.argtypes, lib.spade_link_encode.restype = [ctypes.c_uint16, ctypes.c_uint16, vp, I, vp], I
    lib.spade_link_rx.argtypes, lib.spade_link_rx.restype = [vp, ctypes.c_uint16], I
    for f in ("spade_batch_init", "spade_batch_step", "spade_replay", "spade_est_replay", "spade_resid_init", "spade_detect_init", "spade_link_rx_init"):
        getattr(lib, f).restype = None
    if lib.spade_sizeof_params() != ctypes.sizeof(CParams) or lib.spade_sizeof_ctrl() != ctypes.sizeof(CCtrl) or lib.spade_sizeof_link_rx() != ctypes.sizeof(CLinkRx) or lib.spade_sizeof_dnet() != ctypes.sizeof(CDetNet):
        raise RuntimeError("the ctypes structures do not match spade_ctrl.h")
    return lib


def pack_measured(m: Measured, flags=0) -> np.ndarray:
    out = np.empty(len(m.theta_e_rad), dtype=MEAS)
    out["i_a"], out["i_b"], out["i_c"] = m.i_abc_a[:, 0], m.i_abc_a[:, 1], m.i_abc_a[:, 2]
    out["theta_e"], out["omega_m"], out["v_dc"], out["temp_c"], out["flags"] = m.theta_e_rad, m.omega_rad_s, m.v_dc_v, m.temp_c, flags
    return out


class CoreBatch:
    """``n`` independent copies of the C controller. ``step`` gives (duty (n, 3), enable (n,))."""

    def __init__(self, values: dict, n: int = 1):
        self.lib, self.n = library(), n
        self.params = c_params(values)
        self.ctrl = (CCtrl * n)()
        self.lib.spade_batch_init(ctypes.byref(self.ctrl), n, ctypes.byref(self.params))

    def step(self, m: Measured, omega_ref=None, flags=0, i_ref=None):
        if not isinstance(m, Measured):
            raise TypeError("the controller only accepts the measured part of the twin's output")
        return self.step_packed(pack_measured(m, flags), omega_ref, i_ref)

    def step_packed(self, meas: np.ndarray, omega_ref=None, i_ref=None):
        refs = np.stack(i_ref, -1) if i_ref is not None else np.broadcast_to(np.asarray(omega_ref, dtype=np.float32), (self.n,))
        refs = np.ascontiguousarray(refs, dtype=np.float32)
        out = np.empty(self.n, dtype=OUT)
        self.lib.spade_batch_step(ctypes.byref(self.ctrl), self.n, meas.ctypes.data, refs.ctypes.data, int(i_ref is not None), out.ctypes.data)
        return np.stack([out["duty_a"], out["duty_b"], out["duty_c"]], -1).astype(np.float64), out["enable"].copy()

    def replay(self, meas: np.ndarray, omega_ref: np.ndarray) -> np.ndarray:
        """One controller (the first) over a recorded sequence."""
        out = np.empty(len(meas), dtype=OUT)
        refs = np.ascontiguousarray(omega_ref, dtype=np.float32)
        self.lib.spade_replay(ctypes.byref(self.ctrl[0]), len(meas), np.ascontiguousarray(meas).ctypes.data, refs.ctypes.data, out.ctypes.data)
        return out

    def field(self, name: str) -> np.ndarray:
        """A field of the controller or of its safety layer, for every copy."""
        own = any(name == f for f, _ in CCtrl._fields_)
        return np.array([getattr(c if own else c.safety, name) for c in self.ctrl])

    def states(self) -> list[str]:
        return [STATES[int(s)] for s in self.field("state")]


def trip_names(mask: int) -> list[str]:
    return [n for bit, n in TRIPS.items() if int(mask) & bit]


WINDOW_FLOATS = 30     # of spade_window_t, and the longest message of the link


class CDetCfg(ctypes.Structure):
    _fields_ = [(n, F) for n in ("r_s", "l_d", "l_q", "psi_p", "pole_pairs", "period_s")] + [("limits", F * 30)]


NET_SHAPE = (33, 32, 16, 1)


class CDetNet(ctypes.Structure):
    _fields_ = [("enabled", I), ("threshold", F), ("mean", F * 33), ("scale", F * 33), ("w1", F * (33 * 32)), ("b1", F * 32), ("w2", F * (32 * 16)), ("b2", F * 16), ("w3", F * 16), ("b3", F * 1)]


class CVerdict(ctypes.Structure):
    _fields_ = [("score", F), ("thresholds", F), ("network", I)]


class CLinkRx(ctypes.Structure):
    _fields_ = [("octets", ctypes.c_uint16 * (6 + 4 * WINDOW_FLOATS)), ("have", I), ("payload", F * WINDOW_FLOATS), ("type", ctypes.c_uint16), ("sequence", ctypes.c_uint16), ("floats", I), ("rejected", U)]


LINK_REFERENCE, LINK_WINDOW, LINK_STATUS = 1, 2, 3


class ResidualC:
    """``spade_resid_step`` for one motor. ``step`` returns the 30 numbers of a window when it closes."""

    def __init__(self, detector: dict):
        self.lib = library()
        self.cfg = CDetCfg(*[detector[k] for k in ("r_s", "l_d", "l_q", "psi_p", "pole_pairs", "period_s")], (F * 30)(*detector["limits"]))
        self.state = ctypes.create_string_buffer(self.lib.spade_sizeof_resid())
        self.lib.spade_resid_init(self.state)

    def step(self, meas: np.ndarray, u_ab, omega_ref: float, i_ref):
        """``i_ref`` is the pair (i_d, i_q) of references the controller has just used."""
        w = np.empty(WINDOW_FLOATS, dtype=np.float32)
        closed = self.lib.spade_resid_step(self.state, ctypes.byref(self.cfg), meas.ctypes.data, float(u_ab[0]), float(u_ab[1]), float(omega_ref), float(i_ref[0]), float(i_ref[1]), w.ctypes.data)
        return w if closed else None


class ResidualBatch:
    """The same accumulator for ``n`` motors: ``step`` returns (n, 30) when the windows close."""

    def __init__(self, detector: dict, n: int):
        self.lib, self.n, self.cfg = library(), n, ResidualC(detector).cfg
        self.state = ctypes.create_string_buffer(n * self.lib.spade_sizeof_resid())
        self.lib.spade_batch_resid_init(self.state, n)

    def step(self, meas: np.ndarray, u_ab, omega_ref, i_ref):
        f32 = lambda *v: np.ascontiguousarray(np.stack([np.broadcast_to(x, (self.n,)) for x in v], -1), dtype=np.float32)
        u, ref, w = f32(*u_ab), f32(omega_ref, *i_ref), np.empty((self.n, WINDOW_FLOATS), dtype=np.float32)
        closed = self.lib.spade_batch_resid(self.state, self.n, ctypes.byref(self.cfg), meas.ctypes.data, u.ctypes.data, ref.ctypes.data, w.ctypes.data)
        return w if closed else None


def c_net(net: dict | None) -> CDetNet:
    """``spade_dnet_t`` from the plain values of an artifact; without them, a network that is not enabled."""
    n = CDetNet()
    for name, ctype in CDetNet._fields_ if net else ():
        setattr(n, name, ctype(*net[name]) if isinstance(net[name], list) else net[name])
    return n


class DetectorC:
    """``spade_detect_run`` for one motor: score above 1 is an alarm, -1 is "no reference yet". The network answers
    when the artifact has one; ``last`` keeps the whole verdict, with the thresholds as backup."""

    def __init__(self, detector: dict):
        self.lib, self.cfg, self.net, self.last = library(), ResidualC(detector).cfg, c_net(detector.get("net")), CVerdict(-1.0, -1.0, 0)
        self.state = ctypes.create_string_buffer(self.lib.spade_sizeof_detector())
        self.lib.spade_detect_init(self.state)

    def window(self, w: np.ndarray) -> float:
        self.lib.spade_detect_run(self.state, ctypes.byref(self.cfg), ctypes.byref(self.net), np.ascontiguousarray(w, dtype=np.float32).ctypes.data, ctypes.byref(self.last))
        return float(self.last.score)


def link_encode(kind: int, sequence: int, payload) -> np.ndarray:
    p = np.atleast_1d(np.asarray(payload, dtype=np.float32))
    out = np.empty(6 + 4 * len(p), dtype=np.uint16)
    library().spade_link_encode(kind, sequence & 0xFF, p.ctypes.data, len(p), out.ctypes.data)
    return out


class LinkRx:
    def __init__(self):
        self.lib, self.rx = library(), CLinkRx()
        self.lib.spade_link_rx_init(ctypes.byref(self.rx))

    def feed(self, octets) -> list:
        """Valid messages found in the octets: ``(type, sequence, payload)``."""
        got = []
        for o in octets:
            if self.lib.spade_link_rx(ctypes.byref(self.rx), int(o)):
                got.append((self.rx.type, self.rx.sequence, np.array(self.rx.payload[: self.rx.floats], dtype=np.float32)))
        return got

    @property
    def rejected(self) -> int:
        return int(self.rx.rejected)
