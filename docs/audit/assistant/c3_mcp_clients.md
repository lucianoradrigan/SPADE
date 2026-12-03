# C3 (round 2026-12-02): real MCP clients against `spade mcp`

Everything SPADE produces is SIMULATED. Raw files: `c3_mcp_clients/` (`*.log`: every JSON-RPC line between client and server, written by a small tap that starts `python -m driveflow.assistant.mcp_server`; `*.out`: the client's output; Codex session ids removed).

**Setup (2026-12-02, Linux):** SPADE on `feat/C2-mcp-gui-confirm` (`PYTHONPATH` to that worktree), `SPADE_WORKSPACE` a temporary folder. The user's client configurations were **not** changed: Claude Code with `--strict-mcp-config --mcp-config <temporary file>`, Codex with `codex exec --ephemeral -c mcp_servers.spade...`. The models were the clients' defaults with the user's own sign-in in each client (Claude Code 2.1.334; Codex CLI 0.167.0, model `gpt-6.2-sol`). SPADE handled no credential.

| Client | What the client declared at `initialize` | Check 1 (docs) | Checks 2–3 (draft, proposal, launch) |
|---|---|---|---|
| Claude Code 2.1.334, `claude -p` | protocol `2025-11-25`, `elicitation: {form: {}, url: {}}`, `roots` | **pass**, 10 s: `explain_spade` ("Tuning Studio"), answer from SPADE's catalog | 22 s: `update_draft`, `validate_draft`, `propose_experiments` (1 experiment, PI, 100 rad/s, 0.1 s); `run_experiments` → `elicitation/create` with the draft hash → client answered `{"action": "cancel"}` (non-interactive mode, as documented) → "the user did not confirm (action 'cancel'); nothing was launched". No job |
| Codex CLI 0.167.0, `codex exec` | protocol `2025-06-18`, `elicitation: {form: {}, url: {}}` | first run: both tool calls **blocked by Codex** ("MCP tool call requires approval, but approval policy is never"); with `default_tools_approval_mode="approve"` for the run: **pass**, 14 s (`explain_spade`) | 26 s: same sequence; `run_experiments` → `elicitation/create` → `{"action": "decline"}` → nothing launched. No job |
| Claude Desktop | not tested: not installed here | | |
| Gemini CLI | not tested: not installed, and not installed for this test (§6 of the round) | | |

**What this shows:** both installed clients load SPADE's 10 tools, call them with the user's account, and reach `run_experiments`' confirmation; neither non-interactive mode can confirm, and SPADE launched nothing. **Not shown:** an accepted confirmation in an interactive session (β12), and the GUI-link path of C2 with a real client (both clients declare elicitation, so neither needed it; covered by `tests/assistant/test_c2_mcp_gui_confirm.py` and the C9 browser test).

Commands (from `/mnt/datos/spade/r1202/c3`, outside git):

```
claude -p --strict-mcp-config --mcp-config mcp_config.json --allowedTools "mcp__spade__explain_spade,..." -- "<check text>"
codex exec --ephemeral --skip-git-repo-check -s read-only -c 'mcp_servers.spade.command=...' -c 'mcp_servers.spade.args=[...]' \
  -c 'mcp_servers.spade.default_tools_approval_mode="approve"' -c 'mcp_servers.spade.env={...}' "<check text>"
```
