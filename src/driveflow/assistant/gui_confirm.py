"""Confirmation in SPADE's GUI for MCP clients without elicitation (round 2026-12-02, task C2). Standard library only.

Rule kept from V4: **only the user confirms, in an interface**; no tool, argument or token confirms. An MCP client that
can show elicitation dialogs (Claude Code) confirms there, as before. A client that cannot gets, from
``run_experiments``, a link to the Assistant page of SPADE's GUI on this computer::

    http://127.0.0.1:<port>/assistant?mcp_ticket=<ticket>

The page shows the proposal the ticket was made for (plant, controller, every experiment, the draft hash) with
**Confirm launch** and **Reject**. The MCP server launches only when, on a later ``run_experiments``, the ticket is

- confirmed in the GUI,
- for the same draft hash as the current proposal (a changed draft needs a new proposal and a new ticket),
- not expired (``DEFAULT_TTL_S``, 10 minutes from its creation), and
- not used before (one confirmation = one launch).

Tickets are small JSON files in ``<workspace>/mcp_confirmations/`` (SPADE's own folder; nothing of the user is read).
The ticket id is 128 random bits. Writes are atomic (temporary file + rename).

Limit, stated in docs/assistant/MCP.md: a client whose model may run shell commands or edit files on this computer
without asking could write a ticket file itself. The GUI confirmation guards against a model that only calls SPADE's
tools; keep the client's own permission prompts on.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TTL_S = 600
DEFAULT_GUI_PORT = 8501
WAITING = "waiting for confirmation in SPADE GUI"
_ID = re.compile(r"^[0-9a-f]{32}$")


#: What a run launched with a GUI ticket records (decision of Luciano, 2026-12-03).
CONFIRMED_VIA = "confirmed via GUI ticket"


def ticket_dir() -> Path:
    ws = Path(os.environ.get("SPADE_WORKSPACE") or REPO_ROOT / "workspace")
    return ws / "mcp_confirmations"


def gui_port() -> int:
    try:
        return int(os.environ.get("SPADE_GUI_PORT") or DEFAULT_GUI_PORT)
    except ValueError:
        return DEFAULT_GUI_PORT


def confirm_url(ticket_id: str, port: int | None = None) -> str:
    return f"http://127.0.0.1:{port or gui_port()}/assistant?mcp_ticket={ticket_id}"


def _path(ticket_id: str) -> Path | None:
    return ticket_dir() / f"{ticket_id}.json" if isinstance(ticket_id, str) and _ID.match(ticket_id) else None


def _write(t: dict) -> None:
    d = ticket_dir()
    d.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, indent=1)
    os.replace(tmp, d / f"{t['id']}.json")


def create(draft_hash: str, summary: dict, ttl_s: float = DEFAULT_TTL_S, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    t = {"id": secrets.token_hex(16), "draft_hash": draft_hash, "summary": summary, "created": now, "expires": now + ttl_s,
         "status": "pending", "decided": None, "simulated": True}
    _write(t)
    return t


def load(ticket_id: str) -> dict | None:
    p = _path(ticket_id)
    if p is None or not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def state_of(t: dict | None, now: float | None = None) -> str:
    """pending / confirmed / rejected / used / expired / unknown."""
    if not t:
        return "unknown"
    now = time.time() if now is None else now
    if t.get("status") in ("pending", "confirmed") and now > float(t.get("expires", 0)):
        return "expired"
    return str(t.get("status"))


def decide(ticket_id: str, draft_hash: str, accept: bool, now: float | None = None) -> tuple[bool, str]:
    """The GUI's buttons. ``draft_hash`` is the hash the page showed; it must be the ticket's own."""
    t = load(ticket_id)
    st = state_of(t, now)
    if st != "pending":
        return False, f"this confirmation link is {st}"
    if t["draft_hash"] != draft_hash:
        return False, "the proposal shown is not the one of this link"
    t["status"], t["decided"] = ("confirmed" if accept else "rejected"), (time.time() if now is None else now)
    _write(t)
    return True, t["status"]


def consume(ticket_id: str, draft_hash: str, now: float | None = None) -> tuple[bool, str]:
    """The MCP server, before launching: True only for a confirmed, unexpired, unused ticket of this draft hash."""
    t = load(ticket_id)
    st = state_of(t, now)
    if st != "confirmed":
        return False, st
    if t["draft_hash"] != draft_hash:
        return False, "hash mismatch"
    t["status"] = "used"
    _write(t)
    return True, "used"
