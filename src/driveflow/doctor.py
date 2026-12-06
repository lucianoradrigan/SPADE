"""``spade doctor``: checks this computer for SPADE and says, in plain words, what to do about each problem.

    spade doctor            # one line per check: OK / WARN / FAIL, the detail and the suggested action
    spade doctor --json     # the same, machine-readable
    spade doctor --report   # the beta tester report (driveflow.beta_report; also scripts/beta/collect_report.py)
    python -m driveflow.doctor [--json]

Round 2026-12-01, task C1. Standard library only: no new dependency. Nothing is written except a temporary file in
the workspace (to test that it is writable), removed at once. Exit code 1 if any check FAILs, else 0 (WARN is not a
failure: SPADE runs without the assistant).

What is checked: operating system; Python 3.11–3.12; the installed package and its version against the source tree
(the stale ``.venv`` case: an old editable install still reports 0.1.0); the required distributions; the workspace is
writable; the GUI port is free; Ollama answers at OLLAMA_HOST / configs/assistant.yaml, the pinned model is
downloaded and its digest matches; where Ollama runs the model (GPU / CPU, GET /api/ps, loading it first without
generating text unless --no-load) and the timeout that follows (round 2026-12-02, A1); RAM and GPU/VRAM ("unknown" when they cannot be detected without extra
dependencies, never an error); a warning when the machine is below the measured requirements (docs/HARDWARE.md).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SUPPORTED_PYTHON = ((3, 11), (3, 12))
DEFAULT_GUI_PORT = 8501  # Streamlit's default; `spade gui --port N` changes it
REQUIRED_DISTRIBUTIONS = ("numpy", "scipy", "pandas", "tensorflow", "pyyaml", "streamlit", "plotly")

#: Hardware requirements of the assistant's model (docs/HARDWARE.md, measured in task C5 on 2026-12-01). The GUI and
#: the simulations alone need far less. A test keeps this table and docs/HARDWARE.md in agreement.
REQUIREMENTS = {
    "ram_gb_min": 16.0,          # CPU-only assistant: the model and SPADE in RAM
    "ram_gb_recommended": 32.0,
    "vram_gb_recommended": 8.0,  # the pinned model fits on the GPU; below it Ollama offloads to the CPU (slower turns)
}

STATUSES = ("OK", "WARN", "FAIL")


@dataclass
class Check:
    name: str
    status: str            # OK / WARN / FAIL
    detail: str
    action: str = ""       # what the user should do (empty when nothing)
    data: dict = field(default_factory=dict)


# ------------------------------------------------------------------------------------------------- helpers
def _source_version() -> str | None:
    """The version in pyproject.toml of the source tree this package was imported from (None for a wheel install)."""
    p = REPO_ROOT / "pyproject.toml"
    if not p.is_file():
        return None
    m = re.search(r'^version\s*=\s*"([^"]+)"', p.read_text(encoding="utf-8"), re.MULTILINE)
    return m.group(1) if m else None


def _installed_version(dist: str) -> str | None:
    from importlib import metadata

    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


def _ram_gb() -> float | None:
    try:
        if sys.platform.startswith("linux"):
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 1024 ** 2
        elif sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout
            return int(out.strip()) / 1024 ** 3
        elif sys.platform == "win32":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullTotalPhys / 1024 ** 3
    except Exception:  # noqa: BLE001 -- unknown, never an error
        return None
    return None


def _gpus() -> list[dict] | None:
    """NVIDIA GPUs through nvidia-smi when it is on PATH; None when nothing can be detected without new dependencies."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
    except Exception:  # noqa: BLE001
        return None
    gpus = []
    for line in out.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 2:
            try:
                gpus.append({"name": parts[0], "vram_gb": float(parts[1]) / 1024})
            except ValueError:
                continue
    return gpus or None


def _get_json(url: str, timeout: float) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 -- a loopback (or explicitly allowed) Ollama URL
        return json.loads(r.read().decode("utf-8"))


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


# -------------------------------------------------------------------------------------------------- checks
def check_os() -> Check:
    return Check("operating system", "OK", f"{platform.system()} {platform.release()} ({platform.machine()})",
                 data={"system": platform.system(), "release": platform.release(), "machine": platform.machine()})


def check_python() -> Check:
    v = sys.version_info[:2]
    detail = f"Python {platform.python_version()} at {sys.executable}"
    if v in SUPPORTED_PYTHON:
        return Check("python", "OK", detail, data={"version": platform.python_version()})
    return Check("python", "FAIL", detail + " (SPADE supports 3.11 and 3.12 only)",
                 "Create the environment with Python 3.12: uv venv --python 3.12 .venv, then reinstall (docs/INSTALL.md)",
                 data={"version": platform.python_version()})


def check_package() -> Check:
    installed, source = _installed_version("driveflow"), _source_version()
    data = {"installed": installed, "source": source}
    if installed is None:
        return Check("spade package", "FAIL", "the driveflow package is not installed in this Python", "Install it: uv pip install -e \".[dev,viz]\" (docs/INSTALL.md)", data)
    if source is not None and installed != source:
        return Check("spade package", "WARN", f"installed metadata says {installed}, the source tree is {source}: an old install in this environment",
                     "Reinstall in this environment: uv pip install -e \".[dev,viz]\" (the code runs from the source tree, but the version shown in the GUI and in run records is the stale one)", data)
    return Check("spade package", "OK", f"driveflow {installed}" + (" (source tree)" if source else ""), data=data)


def check_distributions() -> Check:
    missing = [d for d in REQUIRED_DISTRIBUTIONS if _installed_version(d) is None]
    versions = {d: _installed_version(d) for d in REQUIRED_DISTRIBUTIONS}
    if missing:
        return Check("dependencies", "FAIL", "missing: " + ", ".join(missing), "Reinstall: uv pip install -e \".[dev,viz]\"", versions)
    return Check("dependencies", "OK", ", ".join(f"{d} {v}" for d, v in versions.items()), data=versions)


def check_workspace() -> Check:
    ws = Path(os.environ.get("SPADE_WORKSPACE") or REPO_ROOT / "workspace")
    try:
        ws.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=ws, prefix=".doctor_", delete=True, mode="w", encoding="utf-8") as f:
            f.write("ok")
        return Check("workspace", "OK", f"writable: {ws}", data={"path": str(ws)})
    except OSError as exc:
        return Check("workspace", "FAIL", f"cannot write to {ws}: {exc.strerror or exc}",
                     "Point SPADE_WORKSPACE to a folder you can write to, or fix the folder's permissions", {"path": str(ws)})


def check_port(port: int = DEFAULT_GUI_PORT) -> Check:
    if _port_free(port):
        return Check("gui port", "OK", f"port {port} is free", data={"port": port})
    return Check("gui port", "WARN", f"port {port} is in use (another app, or SPADE already running)",
                 f"Close the other app, or start SPADE on another port: spade gui --port {port + 1}", {"port": port})


def check_ollama(timeout: float = 3.0) -> list[Check]:
    """The assistant's runtime. Every problem here is a WARN: SPADE works without the assistant."""
    from driveflow.assistant.config import ConfigError, load_config

    try:
        cfg = load_config()
    except ConfigError as exc:
        return [Check("assistant", "WARN", f"assistant unavailable: {exc}", "Fix OLLAMA_HOST or configs/assistant.yaml (docs/INSTALL.md)")]
    base, tag, pinned = cfg["base_url"].rstrip("/"), (cfg.get("model") or {}).get("tag"), (cfg.get("model") or {}).get("digest")
    data = {"base_url": base, "base_url_source": cfg.get("base_url_source"), "model": tag, "pinned_digest": pinned}
    try:
        version = _get_json(base + "/api/version", timeout).get("version")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return [Check("assistant", "WARN", f"assistant unavailable: Ollama does not answer at {base} ({getattr(exc, 'reason', exc)})",
                      "Install Ollama (https://ollama.com/download) and start it, or set OLLAMA_HOST to where it runs. The rest of SPADE works without it.", data)]
    data["ollama_version"] = version
    out = [Check("ollama", "OK", f"Ollama {version} at {base} ({cfg.get('base_url_source')})", data=dict(data))]
    try:
        models = _get_json(base + "/api/tags", timeout).get("models", [])
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return out + [Check("assistant model", "WARN", f"assistant unavailable: cannot list Ollama's models ({exc})", "Restart Ollama", data)]
    found = next((m for m in models if tag in (m.get("name"), m.get("model"))), None)
    if found is None:
        return out + [Check("assistant model", "WARN", f"assistant unavailable: model {tag} is not downloaded", f"Download it: ollama pull {tag}", data)]
    data["installed_digest"] = found.get("digest")
    if pinned and found.get("digest") != pinned:
        return out + [Check("assistant model", "WARN", f"{tag} is downloaded but its digest {str(found.get('digest'))[:12]}… differs from the pinned {pinned[:12]}…: answers may differ from the tested ones",
                            f"Re-download the pinned model: ollama rm {tag} && ollama pull {tag}, then run spade doctor again", data)]
    return out + [Check("assistant model", "OK", f"{tag} downloaded, digest matches the pinned {pinned[:12]}…", data=data)]


def _load_model(base: str, tag: str, timeout: float) -> None:
    """Ask Ollama to load the model without generating anything (POST /api/generate with only the model name; it is
    unloaded again after 1 minute). Errors are ignored: the placement then stays unknown."""
    from driveflow.assistant import hardware

    hardware.load_model(base, tag, keep_alive="1m", timeout=timeout)


def check_placement(base: str, tag: str, cfg: dict, load: bool = True, load_timeout: float = 120.0) -> Check:
    """Round 2026-12-02, A1 (D1, D2): where Ollama reports the model (GET /api/ps) and the timeout that follows. When
    the model is not loaded and ``load`` is set, it is loaded first (no text is generated). Never a FAIL."""
    from driveflow.assistant import hardware

    info = hardware.query_placement(base, tag)
    if info["placement"] == "unknown" and load and "not loaded" in info["reason"]:
        _load_model(base, tag, load_timeout)
        info = hardware.query_placement(base, tag)
    timeout = hardware.timeout_for(info["placement"], cfg)
    data = {**info, "timeout_s": timeout}
    detail = f"{hardware.placement_label(info)}: {info['reason']}; timeout per model call {timeout:.0f} s"
    warning = hardware.warning_for(info)
    if info["placement"] == "cpu":
        return Check("assistant hardware", "WARN", f"{warning}. Ollama reports the model on the CPU; timeout per model call {timeout:.0f} s",
                     "The rest of SPADE is not affected. For the assistant use an NVIDIA GPU with at least 8 GB of VRAM (docs/HARDWARE.md)", data)
    if info["placement"] == "partial":
        return Check("assistant hardware", "WARN", f"{warning}; timeout per model call {timeout:.0f} s",
                     "Close other programs that use the GPU (SPADE never stops them), then run spade doctor again. "
                     "Until the whole model is on the GPU, do not rely on the assistant's answers (docs/HARDWARE.md)", data)
    return Check("assistant hardware", "OK", detail, data=data)


def check_hardware(ram_gb: float | None = None, gpus: list[dict] | None = None, detect: bool = True) -> list[Check]:
    ram = _ram_gb() if detect and ram_gb is None else ram_gb
    gpu = _gpus() if detect and gpus is None else gpus
    out = []
    if ram is None:
        out.append(Check("ram", "OK", "unknown (cannot be detected here without extra dependencies)", data={"ram_gb": None}))
    elif ram < REQUIREMENTS["ram_gb_min"]:
        # AI-N53 (2026-12-06): 15.96 GB printed as "16.0 GB, below the 16 GB" read as a contradiction; never round up to the limit
        shown = f"{ram:.1f}" if round(ram, 1) < REQUIREMENTS["ram_gb_min"] else f"{int(ram * 100) / 100:.2f}"
        out.append(Check("ram", "WARN", f"{shown} GB, below the {REQUIREMENTS['ram_gb_min']:.0f} GB the assistant needs (docs/HARDWARE.md)",
                         "Simulations and the GUI work; the assistant may not load or may be very slow", {"ram_gb": round(ram, 1)}))
    else:
        out.append(Check("ram", "OK", f"{ram:.1f} GB", data={"ram_gb": round(ram, 1)}))
    if gpu is None:
        detail = "Apple Silicon: unified memory, see RAM" if sys.platform == "darwin" and platform.machine() == "arm64" else "unknown (no NVIDIA GPU found with nvidia-smi; other GPUs are not detected)"
        out.append(Check("gpu", "OK", detail, "Without a supported GPU the assistant runs on the CPU: turns are slower (docs/HARDWARE.md)" if "unknown" in detail else "", {"gpus": None}))
    else:
        best = max(g["vram_gb"] for g in gpu)
        desc = "; ".join(f"{g['name']} {g['vram_gb']:.1f} GB" for g in gpu)
        if best < REQUIREMENTS["vram_gb_recommended"]:
            out.append(Check("gpu", "WARN", f"{desc}: below the {REQUIREMENTS['vram_gb_recommended']:.0f} GB of VRAM recommended for the assistant",
                             "The assistant still runs, partly on the CPU and slower (docs/HARDWARE.md)", {"gpus": gpu}))
        else:
            out.append(Check("gpu", "OK", desc, data={"gpus": gpu}))
    return out


def check_cloud(check: bool = False) -> list[Check]:
    """Round 2026-12-02, C6: for each cloud provider, "key present / absent" (the variable's name only; the key is never
    printed), whether the [cloud] extra is installed, and, only with ``--check-cloud``, a cheap connectivity check
    (listing the models, which uses no tokens). Never a FAIL and never a WARN: the default assistant is local."""
    import importlib.util

    from driveflow.assistant.providers import ProviderError, keys
    from driveflow.assistant.providers import cloud as C

    try:
        pcfg = keys.load_providers()["providers"]
    except Exception as exc:  # noqa: BLE001
        return [Check("cloud providers", "OK", f"not configured ({type(exc).__name__})")]
    sdks = {name: importlib.util.find_spec(name) is not None for name in ("anthropic", "openai")}
    out = []
    for name, cfg in pcfg.items():
        key, var = keys.env_key(cfg)
        sdk = "anthropic" if name == "anthropic" else "openai"
        data = {"key": "present" if key else "absent", "key_variable": var, "sdk_installed": sdks[sdk]}
        detail = (f"key present ({var})" if key else f"key absent ({' / '.join(cfg.get('key_env') or [])} not set)") + \
                 ("" if sdks[sdk] else '; the [cloud] extra is not installed (uv pip install -e ".[cloud]")') + "; not benchmarked"
        if check and key and sdks[sdk] and (name != "openai_compatible"):
            p = C.make(name, None)
            try:
                p.list_models()
                detail += "; connectivity OK (models listed, no tokens used)"
                data["connectivity"] = "ok"
            except ProviderError as exc:
                detail += f"; connectivity failed: {exc}"
                data["connectivity"] = exc.kind
        out.append(Check(f"cloud: {name}", "OK", detail, data=data))
    return out


def run_checks(port: int = DEFAULT_GUI_PORT, ollama_timeout: float = 3.0, load_model: bool = True, check_cloud_conn: bool = False) -> list[Check]:
    assistant = check_ollama(ollama_timeout)
    model = next((c for c in assistant if c.name == "assistant model"), None)
    if model is not None and model.status == "OK":  # A1: only when the pinned model is there to be placed
        from driveflow.assistant.config import load_config

        cfg = load_config()
        assistant.append(check_placement(cfg["base_url"].rstrip("/"), (cfg.get("model") or {}).get("tag"), cfg, load=load_model))
    return [check_os(), check_python(), check_package(), check_distributions(), check_workspace(), check_port(port),
            *assistant, *check_hardware(), *check_cloud(check_cloud_conn)]


def summarize(checks: list[Check]) -> dict:
    counts = {s: sum(1 for c in checks if c.status == s) for s in STATUSES}
    overall = "FAIL" if counts["FAIL"] else ("WARN" if counts["WARN"] else "OK")
    return {"overall": overall, "counts": counts}


def report(checks: list[Check]) -> dict:
    return {"tool": "spade doctor", "spade_version": _installed_version("driveflow"), "source_version": _source_version(),
            "summary": summarize(checks), "checks": [asdict(c) for c in checks]}


def format_text(checks: list[Check]) -> str:
    width = max(len(c.name) for c in checks)
    lines = ["SPADE doctor: checks of this computer (everything SPADE simulates is simulated; this checks the installation)", ""]
    for c in checks:
        lines.append(f"[{c.status:<4}] {c.name:<{width}}  {c.detail}")
        if c.action:
            lines.append(f"       {'':<{width}}  -> {c.action}")
    s = summarize(checks)
    lines += ["", f"Summary: {s['counts']['OK']} OK, {s['counts']['WARN']} WARN, {s['counts']['FAIL']} FAIL -> {s['overall']}"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--report" in argv:  # C7: the beta tester report (driveflow.beta_report)
        from driveflow import beta_report

        return beta_report.main([a for a in argv if a != "--report"])
    ap = argparse.ArgumentParser(prog="spade doctor", description="Check this computer for SPADE: OK / WARN / FAIL with a suggested action per line.")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--report", action="store_true", help="write the beta tester report (a zip; see docs/BETA_TESTING.md)")
    ap.add_argument("--check-cloud", action="store_true", help="for each cloud provider with a key, a connectivity check (lists models; uses no tokens)")
    ap.add_argument("--no-load", action="store_true", help="do not ask Ollama to load the assistant's model to see whether it runs on the GPU or the CPU")
    ap.add_argument("--port", type=int, default=DEFAULT_GUI_PORT, help=f"the GUI port to check (default {DEFAULT_GUI_PORT})")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # a Windows console or pipe in cp1252 must not crash on a non-ASCII model name or path
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    checks = run_checks(port=args.port, load_model=not args.no_load, check_cloud_conn=args.check_cloud)
    if args.json:
        print(json.dumps(report(checks), indent=1, ensure_ascii=False))
    else:
        print(format_text(checks))
    return 1 if summarize(checks)["overall"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
