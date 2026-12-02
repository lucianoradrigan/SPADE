"""API keys of the cloud providers (round 2026-12-02, task C6). Standard library only.

Where a key comes from, in this order:

1. the environment variables named in ``configs/assistant_providers.yaml`` (``key_env``; the first one set wins), e.g.
   ``ANTHROPIC_API_KEY``, ``OPENAI_API_KEY``, ``GOOGLE_API_KEY`` / ``GEMINI_API_KEY``, ``OPENAI_COMPATIBLE_API_KEY``;
2. a key the user typed in the Assistant page, kept **in memory for that session only** (``st.session_state``).

A key is never written to disk, logs, the workspace, ``spade doctor``'s output or report, cassettes, evidence or the
assistant's history: nothing in this module writes anything, the providers keep the key in a private attribute that
their ``repr`` masks, and the provider errors are passed through :func:`driveflow.assistant.providers.base.redact`.
On screen a key is only ever shown masked (:func:`mask`, e.g. ``sk-…abcd``).

Keeping keys in the operating system's keychain would need another dependency (keyring): a proposal, not implemented.
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]
PROVIDERS_PATH = REPO_ROOT / "configs" / "assistant_providers.yaml"


def load_providers(path: Path | str | None = None) -> dict:
    with Path(path or PROVIDERS_PATH).open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def env_key(provider_cfg: dict) -> tuple[str | None, str | None]:
    """(key, variable name) from the environment, or (None, None)."""
    for var in provider_cfg.get("key_env") or []:
        v = os.environ.get(var, "").strip()
        if v:
            return v, var
    return None, None


def resolve_key(provider_cfg: dict, session_key: str | None = None) -> tuple[str | None, str]:
    """(key, where it came from): the environment first, then the key typed in the page for this session."""
    key, var = env_key(provider_cfg)
    if key:
        return key, f"environment ({var})"
    if session_key and session_key.strip():
        return session_key.strip(), "typed in the page (this session only, in memory)"
    return None, "absent"


def mask(key: str | None) -> str:
    """``sk-…abcd``: at most the first 3 and the last 4 characters; short keys show only the last 2."""
    if not key:
        return "absent"
    key = key.strip()
    if len(key) < 12:
        return "…" + key[-2:]
    return f"{key[:3]}…{key[-4:]}"
