"""C6 (round 2026-12-02): an API key is never written anywhere SPADE writes. With keys of every provider in the
environment and one typed in the page, this runs what writes: spade doctor (text and --json), the beta report zip, a
whole cloud-provider turn recorded in SPADE's session store with a launched job, the provider's errors, the logs; then
searches every byte written (the workspace, the zip, stdout, stderr, log records) for the keys and for key shapes."""

import json
import logging
import re
import zipfile
from pathlib import Path

import pytest

from driveflow.assistant.providers import ProviderError, cloud
from tests.assistant import provider_contract as pc

KEYS = {"ANTHROPIC_API_KEY": "sk-ant-api03-" + "Kx9" * 16, "OPENAI_API_KEY": "sk-proj-" + "Lm8" * 16, "GEMINI_API_KEY": "AIza" + "Nq7" * 12,
        "GOOGLE_API_KEY": "AIza" + "Gg5" * 12, "OPENAI_COMPATIBLE_API_KEY": "sk-or-v1-" + "Pp6" * 16}
TYPED = "sk-typed-" + "Tt4" * 16
SHAPES = re.compile(r"sk-[A-Za-z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{30,}")


def _blob_of(root: Path) -> str:
    out = []
    for p in root.rglob("*"):
        if p.is_file():
            data = p.read_bytes()
            if p.suffix == ".zip":
                with zipfile.ZipFile(p) as z:
                    data += b"".join(z.read(n) for n in z.namelist())
            out.append(data.decode("utf-8", "replace"))
    return "\n".join(out)


def test_no_key_anywhere_spade_writes(tmp_path, monkeypatch, capsys, caplog):
    from driveflow import doctor
    from driveflow.assistant.cli import build_agent
    from driveflow.assistant.config import load_config
    from driveflow.assistant.sessions import SessionRecorder, SessionStore

    ws = tmp_path / "ws"
    monkeypatch.setenv("SPADE_WORKSPACE", str(ws))
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:9")
    for k, v in KEYS.items():
        monkeypatch.setenv(k, v)
    caplog.set_level(logging.DEBUG)

    assert doctor.main(["--no-load"]) in (0, 1)
    assert doctor.main(["--json", "--no-load"]) in (0, 1)
    assert doctor.main(["--report", "--out", str(tmp_path / "report.zip"), "--skip-smoke", "--skip-assistant"]) == 0

    # a whole cloud turn (the page's path), recorded in the session store, then a confirmed launch
    p = cloud.make("openai", "gpt-6-luna", session_key=TYPED)
    turns = [t for t in pc.TURNS if t[1]] + [("", [("run_experiments", {})])]  # proposal_fixed_text: no text reply after propose / run
    from tests.assistant.test_c5_cloud_providers import openai_native

    answers = [openai_native(t, c, i) for i, (t, c) in enumerate(turns)]
    p._send = lambda req: answers.pop(0)
    agent = build_agent(client=p, config=load_config())
    rec = SessionRecorder(agent, SessionStore(ws), model_id=f"{p.model_id()}@cloud", prompt_version="prompt@test")
    agent.user_turn(pc.USER)
    rec.sync()
    agent.user_turn("yes, run it", confirmed_how="typed: yes, run it")
    rec.close()
    assert agent.state.jobs, "the confirmed launch should have queued a job"
    # and the errors of every kind, from a provider holding a key
    for kind in ("auth", "quota", "bad_request", "bad_response"):
        e = ProviderError(kind, "openai", secret=TYPED, detail=f"echo {TYPED} {KEYS['OPENAI_API_KEY']}")
        logging.getLogger("spade.test").error("provider failed: %s", e)

    out = capsys.readouterr()
    written = "\n".join([_blob_of(tmp_path), out.out, out.err, caplog.text, repr(p), str(vars(p)), json.dumps(agent.trace.events, default=str),
                         json.dumps(agent.messages, default=str)])
    for name, value in {**KEYS, "typed": TYPED}.items():
        assert value not in written, name
        assert value[:16] not in written, name
    assert not SHAPES.findall(written), SHAPES.findall(written)[:3]
    assert "key present (ANTHROPIC_API_KEY)" in out.out  # doctor names the variable, never the key
