"""Beta tester report (round 2026-12-01, task C7): one ``.zip`` a tester sends back after trying SPADE.

    spade doctor --report [--out spade_beta_report.zip] [--skip-smoke] [--skip-assistant]
    python scripts/beta/collect_report.py [same options]

**What it contains** (and nothing else; the list is also written inside the zip as MANIFEST.md):

- ``doctor.json``: the output of ``spade doctor --json``;
- ``version.json``: SPADE's version (installed and source), the git commit when SPADE runs from a clone, Python, OS;
- ``smoke.txt``: the output of a short smoke test (``scripts/smoke_test.py``, about 1 min) and its exit code;
- ``assistant_turn.json``: one scripted assistant turn with the pinned model (the same request for every tester),
  its time, number of model and tool calls, the answer and the titles of its cards; or why it was not run;
- ``logs/worker.log``: the last 200 lines of SPADE's job worker log, if there is one;
- ``collector.log``: what this collector did, step by step, with times.

**What it never contains:** any file of the user (documents, datasheets, uploads, FMUs), SPADE's database
(``spade.db``, which holds the user's own assistant conversations and runs), the runs folder, environment variables,
the user name, the computer name or personal paths. Every text is anonymized before it is written: the home folder
becomes ``~``, the SPADE folder ``<SPADE>``, the workspace ``<workspace>``, the Python environment ``<python>``, the user
and computer names ``<user>`` and ``<host>``; the values of environment variables named like secrets (``*KEY*``, ``*TOKEN*``…)
and anything shaped like an API key are removed (round 2026-12-02, A2). Nothing is sent anywhere: the tester attaches the
zip to a GitHub issue ("Beta report" template, which is public) or sends it another way (docs/BETA_TESTING.md).
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ASSISTANT_REQUEST = "Simulate the stock DC motor with a PI controller at 100 rad/s for 0.5 s."
INCLUDED = ("doctor.json", "version.json", "smoke.txt", "assistant_turn.json", "logs/worker.log (last 200 lines, if present)", "collector.log", "MANIFEST.md")
EXCLUDED = ("files of the user (documents, datasheets, uploads, FMUs)", "spade.db (the user's assistant conversations and runs)",
            "the runs folder and any dataset", "environment variables", "the user name and the computer name (replaced by <user>, <host>)",
            "personal paths (replaced by ~, <SPADE>, <workspace>, <python>)", "API keys and tokens (removed if they appear anywhere)")


#: Environment variable names whose values are secrets (A2/C6, round 2026-12-02).
SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH)", re.IGNORECASE)
#: Shapes of API keys of the cloud providers (Anthropic sk-ant-…, OpenAI sk-…/sk-proj-…, Google AIza…, OpenRouter sk-or-…,
#: Hugging Face hf_…, GitHub ghp_/github_pat_…), so a key that reached a text by accident is still removed.
KEY_PATTERNS = (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), re.compile(r"hf_[A-Za-z0-9]{20,}"),
                re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), re.compile(r"github_pat_[A-Za-z0-9_]{20,}"))


def _workspace() -> Path:
    return Path(os.environ.get("SPADE_WORKSPACE") or REPO_ROOT / "workspace")


class Anonymizer:
    """Replaces personal strings in every text that goes into the zip. Longest first, so a path inside the home folder
    becomes <SPADE>/... rather than ~/...; both slash styles (Windows)."""

    def __init__(self, extra: dict | None = None):
        paths = {str(_workspace()): "<workspace>", str(REPO_ROOT): "<SPADE>", str(Path.home()): "~", **(extra or {})}
        flags = re.IGNORECASE if sys.platform == "win32" else 0
        variants = {}
        for k, v in paths.items():
            for form in {k, k.replace("\\", "/"), k.replace("/", "\\")}:
                variants[form] = v
        # paths: longest first; names (user, computer) as whole words only, so "seven" does not eat "seventeen"
        self.rules = [(re.compile(re.escape(k), flags), v) for k, v in sorted(variants.items(), key=lambda kv: -len(kv[0]))]
        names = [(_safe(socket.gethostname), "<host>"), (_safe(getpass.getuser), "<user>")]
        for name, label in sorted(names, key=lambda nl: -len(nl[0])):  # the longer first: a host name often contains the user name
            if name and len(name) >= 3:
                self.rules.append((re.compile(r"(?<![\w])" + re.escape(name) + r"(?![\w])", flags), label))

        # A2 (round 2026-12-02, D4): the Python environment may live outside the home folder (a venv on another disk)
        # (only a virtual environment: a system Python such as /usr is not personal and stays readable)
        if sys.prefix != sys.base_prefix:
            for k in {str(Path(sys.prefix)), str(Path(sys.prefix)).replace("\\", "/")}:
                self.rules.insert(0, (re.compile(re.escape(k), flags), "<python>"))
        # A2 / C6: never an API key or token: the values of variables that look like secrets, then the known key shapes
        for name, value in os.environ.items():
            if SECRET_NAME.search(name) and len(value) >= 8:
                self.rules.insert(0, (re.compile(re.escape(value)), "<redacted>"))
        self.rules.extend((rx, "<redacted key>") for rx in KEY_PATTERNS)

    def __call__(self, text: str) -> str:
        for rx, v in self.rules:
            text = rx.sub(v, text)
        return text


def _safe(fn) -> str:
    try:
        return fn() or ""
    except Exception:  # noqa: BLE001
        return ""


def _git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None if out.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


def _smoke(log) -> tuple[str, dict]:
    script = REPO_ROOT / "scripts" / "smoke_test.py"
    if not script.is_file():
        return "not run: scripts/smoke_test.py is not in this installation\n", {"run": False}
    t0 = time.perf_counter()
    env = {**os.environ, "TF_CPP_MIN_LOG_LEVEL": "2"}
    out = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=REPO_ROOT, env=env, timeout=900)
    dt = time.perf_counter() - t0
    log(f"smoke test: exit {out.returncode} in {dt:.0f} s")
    return f"$ python scripts/smoke_test.py\nexit code {out.returncode}, {dt:.1f} s\n\n{out.stdout}\n{out.stderr[-4000:]}", {"run": True, "exit_code": out.returncode, "seconds": round(dt, 1)}


def _assistant_turn(log) -> dict:
    from driveflow.assistant.cli import build_agent
    from driveflow.assistant.config import load_config
    from driveflow.assistant.core import llm

    cfg = load_config()
    rec = {"request": ASSISTANT_REQUEST, "model": (cfg.get("model") or {}).get("tag"), "base_url_source": cfg.get("base_url_source")}
    client = llm.OllamaClient(cfg)
    try:
        info = client.check()
    except (llm.RuntimeUnavailable, llm.ModelNotAvailable) as exc:
        log(f"assistant turn: not run ({type(exc).__name__})")
        return {**rec, "run": False, "reason": f"{type(exc).__name__}: {exc}"}
    rec.update(ollama_version=info["runtime_version"], digest_match=info["digest_match"])
    agent = build_agent(client=client, config=cfg)
    t0 = time.perf_counter()
    try:
        res = agent.user_turn(ASSISTANT_REQUEST)
    except Exception as exc:  # noqa: BLE001 -- the report must say what broke
        log(f"assistant turn: error {type(exc).__name__}")
        return {**rec, "run": True, "ok": False, "error": f"{type(exc).__name__}: {exc}", "seconds": round(time.perf_counter() - t0, 1)}
    dt = time.perf_counter() - t0
    log(f"assistant turn: {res.model_calls} model calls in {dt:.0f} s")
    return {**rec, "run": True, "ok": True, "seconds": round(dt, 1), "model_calls": res.model_calls, "tool_calls": res.tool_calls, "stopped": res.stopped,
            "answer": res.text, "cards": [c.get("title") for c in res.cards], "proposal": agent.state.proposal is not None}


def _manifest(version: dict) -> str:
    lines = ["# SPADE beta tester report", "", f"SPADE {version.get('source') or version.get('installed')} · generated {version['generated_utc']}", "",
             "Everything SPADE produces is simulated. This zip describes the installation and one short trial, nothing else.", "",
             "## Included", *[f"- {x}" for x in INCLUDED], "", "## Never included", *[f"- {x}" for x in EXCLUDED], "",
             "Anonymized: the home folder is `~`, the SPADE folder `<SPADE>`, the workspace `<workspace>`, the Python environment `<python>`, the user and computer names `<user>` and `<host>`; API keys and tokens are removed.",
             "Nothing was sent: this file stays on this computer until you send it yourself (docs/BETA_TESTING.md)."]
    return "\n".join(lines) + "\n"


def collect(out: Path, skip_smoke: bool = False, skip_assistant: bool = False) -> Path:
    from driveflow import doctor

    anon = Anonymizer()
    log_lines: list[str] = []
    t_start = time.perf_counter()

    def log(msg: str) -> None:
        log_lines.append(f"[{time.perf_counter() - t_start:7.1f} s] {msg}")
        print(msg, flush=True)

    log("doctor")
    rep = doctor.report(doctor.run_checks())
    version = {"installed": doctor._installed_version("driveflow"), "source": doctor._source_version(), "git_commit": _git_commit(),
               "python": platform.python_version(), "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
               "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if skip_smoke:
        smoke_text = "not run: --skip-smoke\n"
    else:
        log("smoke test (about 1 min)")
        smoke_text, _ = _smoke(log)
    if skip_assistant:
        turn = {"request": ASSISTANT_REQUEST, "run": False, "reason": "--skip-assistant"}
    else:
        log("one assistant turn with the pinned model (minutes on a CPU)")
        turn = _assistant_turn(log)
    worker = _workspace() / "worker.log"
    worker_tail = None
    if worker.is_file():
        worker_tail = "\n".join(worker.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]) + "\n"
    log(f"writing {out.name}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("MANIFEST.md", _manifest(version))
        z.writestr("doctor.json", anon(json.dumps(rep, indent=1, ensure_ascii=False)))
        z.writestr("version.json", anon(json.dumps(version, indent=1, ensure_ascii=False)))
        z.writestr("smoke.txt", anon(smoke_text))
        z.writestr("assistant_turn.json", anon(json.dumps(turn, indent=1, ensure_ascii=False, default=str)))
        if worker_tail is not None:
            z.writestr("logs/worker.log", anon(worker_tail))
        z.writestr("collector.log", anon("\n".join(log_lines) + "\n"))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="spade doctor --report", description="Write the beta tester report (a zip; see what it includes with --help-contents).")
    ap.add_argument("--out", default="spade_beta_report.zip", help="where to write the zip (default: ./spade_beta_report.zip)")
    ap.add_argument("--skip-smoke", action="store_true", help="do not run the 1-minute smoke test")
    ap.add_argument("--skip-assistant", action="store_true", help="do not run the assistant turn (it takes minutes without a GPU)")
    ap.add_argument("--help-contents", action="store_true", help="print what the zip includes and never includes, then exit")
    args = ap.parse_args(argv)
    if args.help_contents:
        print("Included:\n" + "\n".join(f"  - {x}" for x in INCLUDED) + "\nNever included:\n" + "\n".join(f"  - {x}" for x in EXCLUDED))
        return 0
    out = collect(Path(args.out).resolve(), args.skip_smoke, args.skip_assistant)
    print(f"Report written: {out}\nOpen it and check MANIFEST.md before sending it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
