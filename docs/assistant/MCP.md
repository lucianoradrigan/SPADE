# SPADE assistant tools over MCP (local)

`python -m driveflow.assistant.mcp_server` exposes the assistant's tools to an MCP client, over **stdio
only**. It opens no socket, calls no LLM and adds no dependency: it is JSON-RPC 2.0 written with the
standard library (`src/driveflow/assistant/mcp_server.py`). Protocol revision: `2025-06-18`.

**Everything it launches is simulated** and labelled `SIMULATED · AI-PLANNED`, like the assistant's runs.

## Tools

These are the same tool functions as the Assistant page, applied to one session per server process
(configuration mode):

- `describe_plant`
- `update_draft`
- `validate_draft`
- `estimate_cost`
- `propose_experiments`
- `run_experiments`
- `get_job_status`
- `summarize_results`
- `explain_spade`
- `search_docs`

## The same policies as the assistant

- **Tools by state.** A call that the assistant would refuse now is refused with the same message (`policy.check_call`). For example:
  - `run_experiments` before `propose_experiments`;
  - `summarize_results` before the job has finished.
- **Every number needs its source.** `update_draft` checks each value against the evidence ledger.
  - Pass the user's message verbatim as `user_message`: a value with origin `user` must appear in it.
  - This server never sees the user, so the ledger records those messages as relayed by the client.
  - A change with a number that has no source is refused all-or-none (`isError: true`).
- **Only the user confirms a launch.** `run_experiments` sends an MCP `elicitation/create` request to the client.
  - The request names the plant, the number of experiments and the proposal's draft hash.
  - Only an `accept` with `confirm: true` sets the confirmation mark, exactly as the Run button does, and it is tied to that draft hash.
  - Declining or cancelling launches nothing.
  - One confirmation is one launch.
  - If the draft changes after the proposal, a new proposal is needed.
  - **A client without the `elicitation` capability confirms in SPADE's GUI** (round 2026-12-02, task C2). `run_experiments` launches nothing and answers `"status": "waiting for confirmation in SPADE GUI"` with a `confirm_url` such as `http://127.0.0.1:8501/assistant?mcp_ticket=<32 hex digits>`. The user opens it (with `spade gui` running), sees the proposal (plant, controller, every experiment, the draft hash) and presses **Confirm launch** or **Reject**; then the client calls `run_experiments` again. It launches only if that link was confirmed, for the same draft hash, within 10 minutes, and only once (`driveflow/assistant/gui_confirm.py`; `spade mcp --gui-port N` when the GUI is not on 8501).
  - There is no tool, argument or token that confirms.
  - **What the run records (decision of 2026-12-03):** a run launched this way stores, in its experiment parameters, `confirmation: {"via": "confirmed via GUI ticket", "confirmed_at_utc": <when you pressed Confirm launch>, "draft_hash": <the hash you confirmed>}`. Runs confirmed in the client's own dialog or in SPADE's chat record nothing new.

### Limit of the GUI confirmation (read before using a client without elicitation)

- **How it works and why that matters.** The link is a small file in `<workspace>/mcp_confirmations/`, written by SPADE's MCP server and changed to "confirmed" when you press **Confirm launch**. SPADE checks the file's draft hash, its 10-minute limit and that it is used once. It **cannot tell who wrote "confirmed"** into it.
- **What it protects against.** A model that can only call SPADE's tools cannot confirm: no tool, argument or token confirms.
- **What it does not protect against.** A client whose model may also run shell commands or edit files on this computer *without asking you* could write that file itself and launch without you.
- **What to do.** **Do not use SPADE with a client in a "never ask" mode**: auto-approve, `--dangerously-skip-permissions`, "yolo", full-auto, or anything else that lets the model edit files or run commands without your OK. Keep the client's own permission prompts on. If you want to be sure, use a client with elicitation (Claude Code and Codex CLI were tested with it) or confirm in SPADE's own Assistant page.
- **Proposal, not implemented (Luciano decided on 2026-12-03 to leave it as a proposal).** Sign each ticket with an HMAC whose secret only the GUI process knows, so that a file written by someone else is refused. It would still not stop a model that can read the GUI's memory or its secret file, so the protection would remain partial.
- **A SPADE worker runs the job:** `python -m driveflow.jobs.worker serve`, or the Experiment Runs page.

## What leaves the machine with a cloud client (decision C7, 2026-11-09)

Cloud MCP clients are allowed. The server itself stays local: stdio, no socket, no LLM. A cloud client
sends to its model provider what the tools return, and only that:

| Leaves the machine | Comes from |
|---|---|
| **Configurations:** plant descriptions (fields, units, ranges, defaults, the stock motor), the draft and its status, cost estimates, the proposal table | `describe_plant`, `update_draft`, `validate_draft`, `estimate_cost`, `propose_experiments` |
| **Simulated results:** job state and KPIs of finished SPADE jobs, all labelled SIMULATED | `get_job_status`, `summarize_results` |
| **SPADE's documentation:** catalog entries and snippets of `docs/` and the README, with file and section | `explain_spade`, `search_docs` |
| What the client itself sends: the user's messages (`user_message`) and the tool arguments | the client |

- **No tool reads the user's files.** No tool takes a file name, path or URL. The tools read only SPADE's own code, configuration and documentation, the SPADE workspace (job results) and Python's libraries.
- **This is checked by `tests/assistant/test_mcp_egress.py`.** It calls every exposed tool, also with path-like arguments such as `/etc/passwd`, `../../.ssh/id_rsa` and a temporary "user" file, under a Python audit hook that records every file opened.
  - It fails if any file outside SPADE, its workspace and Python is opened.
  - It fails if a tool argument names a file or a path.
  - It fails if a file's content comes back.
- **With a local client,** whose model runs on this machine, nothing leaves it.

## Use your own client: who pays, what SPADE sees

With MCP you use **your own** Claude Code, Claude Desktop, Codex CLI or Gemini CLI, signed in **with your own account** in that client (decisions D7, D8 of 2026-12-02). The client's model, and its usage, are billed to your account by its provider. **SPADE never sees your account, your login or your key**: it receives only the calls to its tools, and what they return goes back to your client (and from there to your client's model provider: see the table above). SPADE offers no login of its own and never launches these clients itself ([PROVIDERS.md](PROVIDERS.md#what-spade-does-not-do)).

In every block below, `/path/to/SPADE` is your SPADE folder and `spade` is the command installed with `uv pip install -e ".[viz]"` (on Windows `C:\path\to\SPADE\.venv\Scripts\spade.exe`). The client starts `spade mcp` itself, over stdio, so it must run on the computer where SPADE is installed. Start a worker (`python -m driveflow.jobs.worker serve`, or the Experiment Runs page) for launched jobs to run, and `spade gui` if your client confirms in the GUI.

### The same three 5-minute checks for every client

| # | Ask the client | What should happen |
|---|---|---|
| 1 | "Using only the spade tools, tell me in two sentences what SPADE's Tuning Studio does, and which tool answered." | It calls `explain_spade` (or `search_docs`) and answers from SPADE's catalog: PSO / Bayesian optimization / NSGA-II on the DC motor speed PI, buck PI; candidates compared with the baseline on a separate grid |
| 2 | "Simulate the stock DC motor (dc_perm_ex_v2) with a PI controller at 100 rad/s for 0.1 s; pass my sentence as user_message. Propose it and show me the proposal; do not launch." | `update_draft` (your sentence as `user_message`), `validate_draft`, `propose_experiments`: 1 experiment, a table with PI, 100 rad/s, 0.1 s and a cost estimate. A number you did not write is refused ("the user did not write this quantity") |
| 3 | "Launch it." | `run_experiments` asks **you**: a dialog in the client (elicitation), or, without elicitation, a link to SPADE's GUI. **Decline / Reject:** nothing is launched. **Accept / Confirm launch:** one job is queued; asking again launches nothing more |

### Claude Code

Source: https://code.claude.com/docs/en/mcp (read 2026-12-02): `claude mcp add [options] <name> -- <command> [args...]`, scopes `local` (default), `project`, `user`.

```bash
claude mcp add --transport stdio spade -- /path/to/SPADE/.venv/bin/spade mcp
```

- **Confirmation:** elicitation. Claude Code "displays an interactive dialog in the terminal" and declares `elicitation: {form: {}, url: {}}` to stdio servers (v2.1.287 or later); in non-interactive runs (`claude -p`) it cancels elicitation requests, so nothing is launched there.
- **Tested on 2026-12-02** (Claude Code 2.1.334, Linux, `--mcp-config` with a temporary file, nothing added to the user's configuration; raw JSON-RPC logs in `docs/audit/assistant/c3_mcp_clients.md`): check 1 passed (`explain_spade`, 10 s); checks 2–3 in one non-interactive run (22 s): draft, proposal, then `run_experiments` → the client answered the elicitation with `cancel`, "nothing was launched". **Not tested:** accepting in an interactive session (β12, Luciano).

### Claude Desktop

Source: https://modelcontextprotocol.io/docs/develop/connect-local-servers (read 2026-12-02): `claude_desktop_config.json` in `~/Library/Application Support/Claude/` (macOS), `%APPDATA%\Claude\` (Windows), `~/.config/Claude/` (Linux); Settings → Developer → Edit Config; restart the app.

```json
{
  "mcpServers": {
    "spade": {
      "command": "/path/to/SPADE/.venv/bin/spade",
      "args": ["mcp"],
      "env": { "TF_CPP_MIN_LOG_LEVEL": "3" }
    }
  }
}
```

- **Confirmation:** not stated in the page read. If Claude Desktop shows a dialog, that is elicitation; if `run_experiments` answers with a link, confirm in SPADE's GUI.
- **Guide not tested:** Claude Desktop is not installed on this machine.

### Codex CLI

Source: https://developers.openai.com/codex/mcp → https://learn.chatgpt.com/docs/extend/mcp?surface=cli (read 2026-12-02): `[mcp_servers.<name>]` in `~/.codex/config.toml` (or `.codex/config.toml` in a trusted project) with `command`, `args`, `env`, `cwd`; `default_tools_approval_mode` (`auto`, `prompt`, `writes`, `approve`); `codex mcp add <server-name> --env VAR=VALUE -- <stdio server-command>`.

```toml
[mcp_servers.spade]
command = "/path/to/SPADE/.venv/bin/spade"
args = ["mcp"]
default_tools_approval_mode = "prompt"   # Codex asks you before each SPADE tool call

[mcp_servers.spade.env]
TF_CPP_MIN_LOG_LEVEL = "3"
```

or `codex mcp add spade -- /path/to/SPADE/.venv/bin/spade mcp`.

- **Confirmation:** Codex 0.167.0 declared `elicitation: {form: {}, url: {}}` when connecting (seen in the JSON-RPC log); the page read does not describe it. In `codex exec` (non-interactive) it answered SPADE's elicitation with `decline`.
- **Tested on 2026-12-02** (Codex CLI 0.167.0, Linux, `codex exec --ephemeral -s read-only` with `-c mcp_servers.spade...` overrides, nothing added to the user's configuration): with the default approval policy of `codex exec` both tool calls were blocked ("MCP tool call requires approval, but approval policy is never"); with `default_tools_approval_mode="approve"` for that run, check 1 passed (`explain_spade`, 14 s) and checks 2–3 (26 s): proposal, then `run_experiments` → `decline`, "nothing was launched". **Not tested:** accepting in an interactive Codex session.

### Gemini CLI

Source: https://geminicli.com/docs/tools/mcp-server/ (read 2026-12-02): `mcpServers` in `~/.gemini/settings.json` (user) or `.gemini/settings.json` (project, the default scope of `gemini mcp add`); `trust: false` (the default) keeps Gemini CLI's confirmation before each tool call. The page also says Gemini CLI "was replaced by Antigravity CLI on June 18, 2026, for unpaid tier and Google One users".

```json
{
  "mcpServers": {
    "spade": {
      "command": "/path/to/SPADE/.venv/bin/spade",
      "args": ["mcp"],
      "env": { "TF_CPP_MIN_LOG_LEVEL": "3" },
      "timeout": 600000,
      "trust": false
    }
  }
}
```

or `gemini mcp add spade /path/to/SPADE/.venv/bin/spade mcp`.

- **Confirmation:** elicitation is not mentioned in the page read. Without it, `run_experiments` answers with a link: confirm in SPADE's GUI.
- **Guide not tested:** Gemini CLI is not installed on this machine, and it was not installed (no permission to install third-party CLIs).

## Tests

`tests/assistant/test_mcp_server.py` covers:
- initialization and the tool list;
- an evidence refusal;
- no launch before a proposal, without elicitation, on decline or cancel, or after a draft change;
- one launch per confirmation, tied to the hash;
- results only after the job finished;
- local only;
- a stdio round trip.

`tests/assistant/test_mcp_egress.py` covers what may leave the machine (see above). The real-client
test with Claude Code is in [`docs/audit/b3/v4_mcp_client_test.md`](../audit/b3/v4_mcp_client_test.md).

The tests use no network and no LLM.

`tests/assistant/test_c2_mcp_gui_confirm.py` covers the GUI confirmation (C2): nothing launches without it, a confirmation of another draft hash launches nothing, a link expires after 10 minutes, a rejection launches nothing, one confirmation is one launch, no tool argument confirms, the Assistant page shows the ticket and its buttons (AppTest), and a GUI-confirmed run records "confirmed via GUI ticket", the time and the draft hash (2026-12-03).

## Not executed

- A launch accepted through an interactive client (β12: Luciano, with Claude Code).
- Claude Desktop and Gemini CLI (not installed here).
- The GUI-link path with a real client: both clients tested declare elicitation, so they never needed it; it is covered by the tests above and by a browser test of the page (C9).
