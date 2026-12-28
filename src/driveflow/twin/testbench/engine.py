"""The engine of the test bench: ``csrc/testbench_*.c`` with the controller of ``twin/csrc``, through ctypes.

Python fills the parameters and is their only source: the browser receives the same bytes (:func:`config_bytes`) and
runs the same C compiled to WebAssembly. The structures are read from the X lists of the headers, so a computer without
a compiler can still prepare a run for the browser. SIMULATED."""

from __future__ import annotations

import ctypes
import functools
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import yaml

from driveflow.twin import cbridge, opinion
from driveflow.twin.control import limits as lim
from driveflow.twin.control import startup
from driveflow.twin.control.foc import design
from driveflow.twin.plant import thermal
from driveflow.twin.plant.sensors import SensorConfig, observer_gains
from driveflow.twin.plant.twin_plant import PERIOD_S, _mtpa_torque
from driveflow.twin.profile import REPO_ROOT, MotorProfile

CSRC = Path(__file__).resolve().parent / "csrc"
SOURCES = (*(CSRC / f"testbench_{n}.c" for n in ("run", "align", "boards", "plant")), *cbridge.CORE_SOURCES, *cbridge.WATCH_SOURCES, *cbridge.NN_SOURCES)
HEADERS = (CSRC / "testbench_run.h", CSRC / "testbench_plant.h", CSRC / "testbench_math.h", CSRC / "shim" / "math.h", *cbridge.CORE_HEADERS, *cbridge.WATCH_HEADERS, *cbridge.NN_HEADERS)
INCLUDES = (CSRC / "shim", CSRC, cbridge.CSRC, cbridge.KIT)
FLAGS = ("-O3", "-ffp-contract=off")           # the same two in WebAssembly: no fused operation, no fast math
RIG = REPO_ROOT / "configs" / "motor_twin" / "testbench" / "rig.yaml"
LOAD_TYPES = {"constant": 0, "opposing": 1, "quadratic": 2, "table": 3}
FAULTS = ("none", "open_phase", "resistance_asymmetry", "demagnetization", "mechanical_ripple", "current_gain", "current_offset", "encoder_offset")
AGEING = ("none", "phase_resistance", "magnet", "current_offset")
COMMANDS = {"power": 1, "run": 2, "stop": 3, "estop": 4, "rearm": 5, "setpoint": 6, "load": 7, "fault": 8, "resistor": 9, "link": 10, "link_rpi": 11}
PHASES = ("off", "precharge", "ready", "running", "stopping", "tripped", "estop", "aligning")
ALIGN_REASONS = ("", *startup.REASONS[1:])
TOPOLOGIES = {"T1": 1, "T2": 2, "T3": 3, "one": 4}          # one: a single board does everything
D, F, I = ctypes.c_double, ctypes.c_float, ctypes.c_int32


class RigError(ValueError):
    pass


def _names(header: str, macro: str) -> list[str]:
    text = re.sub(r"/\*.*?\*/", "", (CSRC / header).read_text(encoding="utf-8").replace("\\\n", " "), flags=re.S)
    return re.findall(r"X\((?:\d+, *)?(\w+)\)", re.search(rf"#define {macro}\(X\)(.*)", text)[1])


def _constant(name: str) -> int:
    return int(re.search(rf"#define {name} (\d+)", (CSRC / "testbench_run.h").read_text(encoding="utf-8"))[1])


MAX_SEGMENTS, RING, ABI = _constant("TB_MAX_SEGMENTS"), _constant("TB_RING"), _constant("TB_ABI")
SIGNALS = tuple(_names("testbench_run.h", "TB_SIGNALS"))
EVENTS = {int(c): n for c, n in re.findall(r"X\((\d+), *(\w+)\)", (CSRC / "testbench_run.h").read_text(encoding="utf-8"))}


class CPlant(ctypes.Structure):
    _fields_ = [(n, D) for n in _names("testbench_plant.h", "TB_PLANT_PARAMS")] + [("table", D * 9)] + [(n, I) for n in _names("testbench_plant.h", "TB_PLANT_OPTIONS")]


class CSegment(ctypes.Structure):
    _fields_ = [(n, D) for n in ("duration_s", "value", "load_nm", "ramp_s")] + [("load_type", I), ("pad", I)]


class CConfig(ctypes.Structure):
    _fields_ = [("plant", CPlant)] + [(n, D) for n in _names("testbench_run.h", "TB_RUN_PARAMS")] + [(n, I) for n in _names("testbench_run.h", "TB_RUN_OPTIONS")] + [
        ("seed", ctypes.c_uint64), ("segment", CSegment * MAX_SEGMENTS), ("ctrl", cbridge.CParams), ("align_ctrl", cbridge.CParams), ("det", cbridge.CDetCfg), ("net", cbridge.CDetNet)]


BIN = np.dtype([("lo", "f4"), ("hi", "f4"), ("sum", "f4")])
EVENT = np.dtype([("t", "f8"), ("a", "f8"), ("b", "f8"), ("code", "i4"), ("pad", "i4")])
COMMAND = np.dtype([("a", "f8"), ("b", "f8"), ("c", "f8"), ("k", "i4"), ("id", "i4")])


# ---------------------------------------------------------------------------------------------- the rig
def rig(path: Path = RIG) -> dict:
    r = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    check_rig(r)
    return r


def check_rig(r: dict) -> None:
    """The resistor must not burn with a high source, and must act before the controller gives up braking."""
    b, top = r["braking_resistor"], 1.0 + r["bus"]["source_tolerance"]
    if not top < b["turn_off"] < b["turn_on"] < lim.BRAKE_BAND[0]:
        raise RigError(f"the resistor must switch between the highest source ({top:g} times the nominal voltage) and {lim.BRAKE_BAND[0]:g}, where the braking torque starts to fall; got off at {b['turn_off']:g} and on at {b['turn_on']:g}")
    if not (b["resistance_ohm"] > 0 and r["bus"]["capacitance_f"] > 0):
        raise RigError("the resistance and the capacitance must be positive")


# ---------------------------------------------------------------------------------------------- the configuration
def controller(artifact: dict | None, profile: MotorProfile) -> dict:
    return artifact["controller"] if artifact else cbridge.params_values(design(profile), profile.si())


def thermal_step(si: dict, dt: float) -> tuple[list, list]:
    """The step of ``thermal.ThermalModel``, with the series of the exponential in sums and products only. The one of SciPy
    changes in its last bit from one processor to another, and with it the final state of a run (finding S-33)."""
    a, b = (x.tolist() for x in thermal.matrices(si))
    m, term, phi = [[x * dt for x in row] for row in a], [[1.0, 0.0], [0.0, 1.0]], [[1.0, 0.0], [0.0, 1.0]]
    for k in range(2, 12):                                       # phi = 1 + m/2! + m²/3! + …; m is about 1e-6
        term = [[(term[i][0] * m[0][j] + term[i][1] * m[1][j]) / k for j in (0, 1)] for i in (0, 1)]
        phi = [[phi[i][j] + term[i][j] for j in (0, 1)] for i in (0, 1)]
    ad = [[(1.0 if i == j else 0.0) + (m[i][0] * phi[0][j] + m[i][1] * phi[1][j]) for j in (0, 1)] for i in (0, 1)]
    return ad, [dt * (phi[i][0] * b[0] + phi[i][1] * b[1]) for i in (0, 1)]


def configure(profile: MotorProfile, artifact: dict | None = None, *, rig_values: dict | None = None, mode: dict | None = None, topology: str = "T1", bus: str | None = None, resistor: bool | None = None,
              control: str = "speed", noise: bool = True, seed: int = 0, v_source: float | None = None, load_type: str = "opposing", ageing: dict | None = None, start_running: bool = False, alignment: bool = False, plant: dict | None = None, options: dict | None = None) -> CConfig:
    """Everything a run needs, as the C structure. ``mode`` is an entry of ``modes.py`` (``None``: manual). ``plant``
    and ``options`` override single fields, for the measurements against the Python twin."""
    si, r = profile.si(), rig_values or rig()
    c, p, s = CConfig(), None, r["sensors"]
    p, sensor, (ad, bd) = c.plant, SensorConfig(), thermal_step(si, PERIOD_S)
    kp, ki = observer_gains(sensor.speed_bandwidth_rad_s, PERIOD_S)
    res = r["braking_resistor"]
    values = {
        "dt": PERIOD_S, "r_s": si["r_s"], "l_d": si["l_d"], "l_q": si["l_q"], "psi": si["psi_p"], "pole_pairs": si["pole_pairs"], "j": si["j_rotor"] + si["j_load"], "j_load": si["j_load"], "b": si["b_viscous"],
        "v_source": si["v_dc"] if v_source is None else v_source, "noise_a": s["current_noise_a"], **{f"off_{x}": v for x, v in zip("abc", s["current_offset_a"])}, **{f"gain_{x}": v for x, v in zip("abc", s["current_gain"])},
        "enc_offset": np.deg2rad(s["encoder_offset_deg_e"]), "enc_step": 2 * np.pi * si["pole_pairs"] / sensor.encoder_counts, "dead_time": s["dead_time_s"],
        "i_step": 2 * sensor.current_full_scale_a / 2**sensor.adc_bits, "i_full_scale": sensor.current_full_scale_a, "v_step": sensor.vdc_full_scale_v / 2**sensor.adc_bits, "temp_step": sensor.temp_resolution_c, "est_kp": kp, "est_ki": ki,
        "ad00": ad[0][0], "ad01": ad[0][1], "ad10": ad[1][0], "ad11": ad[1][1], "bd0": bd[0], "bd1": bd[1], "ambient": si["temp_ambient"], "temp_reference": si["temp_reference"], "alpha_copper": si["alpha_copper"], "alpha_magnet": si["alpha_magnet"],
        "bus_c": r["bus"]["capacitance_f"], "res_on_v": res["turn_on"] * si["v_dc"], "res_off_v": res["turn_off"] * si["v_dc"], "res_ohm": res["resistance_ohm"], "res_c_th": res["c_th_j_per_k"], "res_r_th": res["r_th_k_per_w"], "nominal_torque": _mtpa_torque(si, si["i_max"]),
        "load_base": r["load_machine"]["quadratic_base_rad_s"], "load_smooth": r["load_machine"]["smooth_rad_s"], "table_w_max": r["load_machine"]["table_w_max_rad_s"], "brake_nm": r["holding_brake"]["torque_nm"],
        "bus": int((bus or r["bus"]["kind"]) == "one_quadrant"), "resistor": int(res["installed"] if resistor is None else resistor), "noise": int(noise), "block_faulted": 1,
    }
    if ageing and ageing["kind"] != "none":
        values.update(age_kind=AGEING.index(ageing["kind"]), age_final=float(ageing["final"]), age_seconds=3600.0 * float(ageing["hours"]), age_phase=int(ageing.get("phase", 0)))
    _fill(p, {**values, **(plant or {})})
    p.table = (D * 9)(*r["load_machine"]["table"])
    down, up, sup = r["links"]["c2000_esp32"], r["links"]["esp32_rpi"], r["supervisor"]
    det = artifact["detector"] if artifact else None
    fitted = bool(artifact and artifact["manifest"]["detector"]["fitted"])
    segments = (mode or {}).get("segments") or []
    if len(segments) > MAX_SEGMENTS:
        raise ValueError(f"a mode has at most {MAX_SEGMENTS} segments, got {len(segments)}")
    ctrl = controller(artifact, profile)
    _fill(c, {
        "precharge_s": r["bus"]["precharge_tau_s"], "discharge_s": r["bus"]["discharge_tau_s"], "total_s": float((mode or {}).get("total_s") or 0.0), "base_v_source": si["v_dc"], "torque_limit": ctrl["t_max"],
        "link_delay_s": down["delay_s"], "link_jitter_s": down["jitter_s"], "link_loss": down["loss"], "link_corrupt": down["corrupt"], "up_delay_s": up["delay_s"], "up_jitter_s": up["jitter_s"], "up_loss": up["loss"],
        "rpi_accel": sup["accel_rad_s2"], "rpi_jerk": sup["jerk_rad_s3"], "rpi_speed_max": sup["speed_max_rad_s"], "det_renew_c": r["detector"]["renew_after_c"], "det_speed_min": opinion.limits()["speed_rad_s"][0], "det_speed_max": opinion.limits()["speed_rad_s"][1], "det_iq_min": opinion.limits()["min_iq_a"], "det_settle_s": r["detector"]["settle_s"],
        "topology": TOPOLOGIES[topology], "torque_control": int(control == "torque"), "manual": int(not segments), "segments": len(segments), "start_running": int(start_running), "detector": int(fitted and control == "speed"), "load_type": LOAD_TYPES[load_type], **(options or {})})
    c.seed = int(seed) & (2**64 - 1)
    for k, g in enumerate(segments):
        c.segment[k] = CSegment(float(g["duration_s"]), float(g["value"]), float(g["load_nm"]), float(g.get("ramp_s", 0.0)), LOAD_TYPES[g.get("load_type", "opposing")], 0)
    c.ctrl = cbridge.c_params(ctrl)
    _fill_alignment(c, profile, r["encoder"], alignment)
    if det:
        c.det = cbridge.CDetCfg(*[det[k] for k in ("r_s", "l_d", "l_q", "psi_p", "pole_pairs", "period_s")], (F * 30)(*det["limits"]))
        c.net = cbridge.c_net(det.get("net"))
    return c


def _fill_alignment(c: CConfig, profile: MotorProfile, encoder: dict, on: bool) -> None:
    """The start of ``control/startup.py``, a study that the firmware does not have. Its numbers always travel, so the page
    can turn it on; its currents and gains belong to the stock motor."""
    si, cfg, foc = profile.si(), startup.StartupConfig(), design(profile)
    possible = cfg.current_a <= lim.BRINGUP_FRACTION * si["i_max"] and cfg.search_rad_s <= lim.BRINGUP_FRACTION * si["omega_nominal"]
    if on and not possible:
        raise ValueError("the start with alignment was studied only with the stock motor: its current is over 10 % of this one's")
    _fill(c, {"alignment": int(on), "index_present": 1, "al_index": np.deg2rad(encoder["index_deg"]), "al_current": cfg.current_a, "al_calibrate_s": cfg.calibrate_s, "al_ramp_s": cfg.ramp_s, "al_hold_s": cfg.hold_s, "al_move_s": cfg.move_s, "al_settle_s": cfg.settle_s,
              "al_window_s": cfg.window_s, "al_damping": cfg.damping_a_s, "al_damping_share": cfg.damping_share, "al_follow": cfg.follow_tol_index_rad, "al_still": cfg.still_rad, "al_speed": cfg.search_rad_s, "al_accel": cfg.search_accel_rad_s2, "al_turns": cfg.search_turns, "al_search_s": cfg.search_s,
              "al_runaway_speed": cfg.runaway_rad_s, "al_runaway_turns": cfg.runaway_turns, "al_after_s": cfg.after_s})
    if on:
        c.plant.theta0 = np.deg2rad(encoder["initial_angle_deg_e"])
    c.align_ctrl = cbridge.c_params(cbridge.params_values(startup.startup_params(foc, si, cfg), si))


def _fill(struct, values: dict) -> None:
    known = {n for n, _ in struct._fields_}
    for k, v in values.items():
        if k not in known:
            raise KeyError(f"unknown field of the bench: {k!r}")
        setattr(struct, k, v)


def config_bytes(c: CConfig) -> bytes:
    """What the browser copies into its engine: the same bytes the native engine uses."""
    return bytes(c)


# ---------------------------------------------------------------------------------------------- the native library
def sources_sha256() -> str:
    """Hash of everything that is compiled, with LF line ends: ties ``testbench.wasm`` to its sources."""
    h = hashlib.sha256(" ".join(FLAGS).encode())
    for p in (*SOURCES, *HEADERS):
        h.update(p.name.encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def available() -> tuple[bool, str]:
    return cbridge.available()


def _vector_flag() -> tuple[str, ...]:
    import platform

    return ("-march=x86-64-v2",) if platform.machine() in ("x86_64", "AMD64") else ()  # rint and floor as instructions


def command(compiler, out, extra=()) -> list[str]:
    return [*compiler, "-std=gnu11", *FLAGS, *extra, *(f"-I{p}" for p in INCLUDES), *map(str, SOURCES), "-o", str(out)]


@functools.lru_cache(maxsize=1)
def library():
    ok, why = available()
    if not ok:
        raise RuntimeError(why)
    folder = Path(tempfile.gettempdir()) / f"spade_motor_twin_{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.stat().st_uid != os.getuid():
        raise RuntimeError(f"{folder} belongs to another user")
    so = folder / f"spade_testbench_{sources_sha256()[:16]}.so"
    if not so.exists():
        tmp = folder / f"testbench.{os.getpid()}.tmp.so"
        r = subprocess.run(command(["gcc"], tmp, ("-Wall", "-Wextra", "-Werror", "-fPIC", "-shared", *_vector_flag(), "-lm")), capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"gcc failed:\n{r.stderr[-3000:]}")
        os.replace(tmp, so)
    lib = ctypes.CDLL(str(so))
    vp = ctypes.c_void_p
    for name, args, res in (("tb_sizeof", [I], I), ("tb_start", [vp], None), ("tb_command", [vp, I, D, D, D], I), ("tb_schedule", [vp, I, I, D, D, D], I), ("tb_run", [vp, I], None), ("tb_trace", [vp, I, vp], None), ("tb_seek", [vp, I], I),
                            ("tb_review", [vp, I], I), ("tb_read", [vp, I, vp], I), ("tb_names", [I], ctypes.c_char_p), ("tb_at", [vp, I], vp), ("tb_count", [vp, I], I), ("tb_trend", [vp, I], D), ("tb_export", [vp, I, vp], I), ("tb_hash", [vp, I, I], ctypes.c_uint32),
                            ("tb_replay", [vp, I, vp, vp, vp, vp], None), ("tb_replay_fault", [vp, I, D, I, D], None), ("tb_heat", [vp, I, D], None)):
        f = getattr(lib, name)
        f.argtypes, f.restype = args, res
    want = {1: ctypes.sizeof(CConfig), 2: ctypes.sizeof(CPlant), 3: ctypes.sizeof(CSegment), 4: ctypes.sizeof(cbridge.CParams), 5: ctypes.sizeof(cbridge.CDetNet), 6: CConfig.seed.offset, 7: CConfig.segment.offset, 8: CConfig.ctrl.offset, 9: CConfig.det.offset, 10: CConfig.net.offset,
            11: BIN.itemsize, 12: EVENT.itemsize, 13: COMMAND.itemsize, 14: len(SIGNALS), 15: ABI, 16: RING, 17: CConfig.align_ctrl.offset}
    bad = {k: (v, lib.tb_sizeof(k)) for k, v in want.items() if lib.tb_sizeof(k) != v}
    if bad:
        raise RuntimeError(f"the ctypes structures do not match the C headers: {bad}")
    return lib


def layout() -> dict:
    """Sizes and offsets the browser checks before it copies the bytes."""
    return {"config": ctypes.sizeof(CConfig), "seed": CConfig.seed.offset, "segment": CConfig.segment.offset, "ctrl": CConfig.ctrl.offset, "det": CConfig.det.offset, "net": CConfig.net.offset, "abi": ABI, "signals": len(SIGNALS)}


def fields() -> dict:
    """``{name: [offset, type]}`` of every number of the configuration, for the choices the page writes itself."""
    out = {f"plant.{n}": [CConfig.plant.offset + getattr(CPlant, n).offset, "d" if t is D else "i"] for n, t in CPlant._fields_ if t in (D, I)}
    out |= {n: [getattr(CConfig, n).offset, "d" if t is D else "i"] for n, t in CConfig._fields_ if t in (D, I)}
    return {**out, "seed": [CConfig.seed.offset, "u64"], "segment": [CConfig.segment.offset, "segments"]}


class Bench:
    """One bench. ``command`` acts at the next period; ``run`` advances; ``seek`` goes back to any instant."""

    def __init__(self, config: CConfig):
        self.lib = library()
        self._raw = ctypes.create_string_buffer(self.lib.tb_sizeof(0) + 16)
        self.at = (ctypes.addressof(self._raw) + 15) & ~15
        ctypes.memmove(self.lib.tb_at(self.at, 0), ctypes.byref(config), ctypes.sizeof(config))
        self.config = config
        self.lib.tb_start(self.at)
        self._names = self.lib.tb_names(0).decode().split()
        self._values = (D * len(self._names))()

    def command(self, name: str, a: float = 0.0, b: float = 0.0, c: float = 0.0) -> bool:
        return bool(self.lib.tb_command(self.at, COMMANDS[name], float(a), float(b), float(c)))

    def fault(self, kind: str, severity: float = 1.0, phase: int = 0) -> bool:
        return self.command("fault", FAULTS.index(kind), severity, phase)

    def schedule(self, k: int, ident: int, a: float, b: float, c: float) -> bool:
        return bool(self.lib.tb_schedule(self.at, int(k), int(ident), float(a), float(b), float(c)))

    def run(self, seconds: float) -> "Bench":
        return self.run_periods(int(round(seconds / PERIOD_S)))

    def run_periods(self, n: int) -> "Bench":
        self.lib.tb_run(self.at, int(n))
        return self

    def trace(self, seconds: float) -> dict:
        """Every signal of every period. It keeps no record: for sweeps."""
        n = int(round(seconds / PERIOD_S))
        out = np.empty((n, len(SIGNALS)), dtype=np.float32)
        self.lib.tb_trace(self.at, n, out.ctypes.data)
        return dict(zip(SIGNALS, out.T))

    def seek(self, k: int) -> int:
        return self.lib.tb_seek(self.at, int(k))

    def review(self, n: int) -> int:
        return self.lib.tb_review(self.at, int(n))

    def read(self, review: bool = False) -> dict:
        self.lib.tb_read(self.at, int(review), self._values)
        return dict(zip(self._names, self._values))

    @property
    def phase(self) -> str:
        return PHASES[int(self.read()["phase"])]

    @property
    def k(self) -> int:
        return self.lib.tb_count(self.at, 7)

    def _array(self, what: int, dtype, count) -> np.ndarray:
        n = int(np.prod(count)) * np.dtype(dtype).itemsize
        return np.frombuffer(ctypes.string_at(self.lib.tb_at(self.at, what), n), dtype=dtype).reshape(count)

    def overview(self) -> dict:
        """``{"t_s", "signals": {name: {"lo", "hi", "mean"}}}``: up to 4,000 stretches of equal length."""
        n, size = self.lib.tb_count(self.at, 0), self.lib.tb_count(self.at, 1)
        b = self._array(3, BIN, (n, len(SIGNALS)))
        return {"t_s": (np.arange(n) + 0.5) * size * PERIOD_S, "bin_s": size * PERIOD_S, "signals": {s: {"lo": b["lo"][:, i], "hi": b["hi"][:, i], "mean": b["sum"][:, i] / size} for i, s in enumerate(SIGNALS)}}

    def events(self) -> list[dict]:
        return [{"t_s": float(e["t"]), "event": EVENTS[int(e["code"])], "a": float(e["a"]), "b": float(e["b"])} for e in self._array(4, EVENT, (self.lib.tb_count(self.at, 2),))]

    def commands(self) -> list[list]:
        return [[int(e["k"]), int(e["id"]), float(e["a"]), float(e["b"]), float(e["c"])] for e in self._array(5, COMMAND, (self.lib.tb_count(self.at, 4),))]

    def state(self, review: bool = False) -> bytes:
        out = ctypes.create_string_buffer(self.lib.tb_export(self.at, int(review), None))
        self.lib.tb_export(self.at, int(review), out)
        return out.raw

    def hash(self, review: bool = False) -> str:
        return f"{self.lib.tb_hash(self.at, int(review), 1):08x}{self.lib.tb_hash(self.at, int(review), 0):08x}"

    def trips(self) -> list[str]:
        return cbridge.trip_names(int(self.read()["trips"]))
