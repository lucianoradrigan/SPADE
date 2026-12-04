# β12: MCP with a real client, with a launch accepted in the interactive dialog (2026-12-04)

**Everything SPADE produces is SIMULATED.**

## How it was run

Luciano asked on 2026-12-04 that Claude Code run his beta steps.

**Client and code:**
- The real Claude Code 2.1.335 TUI ran in a pseudo-terminal, with the default permission mode ("manual mode on").
- SPADE was the `v0.3.0b1-rc1` checkout (`d0efb79`).
- Workspace: a temporary directory.

**Configuration:** the server was passed with `--mcp-config` and `--strict-mcp-config` (config: `b12/mcp_config.json`).
- `--allowedTools mcp__spade` skips the client's own per-tool permission prompts for SPADE's tools. It does not affect SPADE's confirmation dialog (MCP elicitation).
- Luciano's own Claude Code configuration was not changed (no `claude mcp add`).

**Who pressed the keys.** Claude Code (this agent) typed the prompts and pressed the keys in the dialog: Space to tick, then Enter on **Accept**, and later Enter on **Decline**. The keystrokes were driven by `b12/driver.py` (pexpect and pyte). **No human hand pressed them.** The dialog, the client and the server are the real ones.

Rendered screens: `b12/claude_code_screens.md`.

## Results

| # | Asked | What happened | Expected | OK |
|---|---|---|---|---|
| 1 | Tuning Studio, only spade tools | `explain_spade` ("Tuning Studio"): PSO / Bayesian / NSGA-II on the DC motor PI, buck PI, baseline on a separate grid | As in MCP.md | yes |
| 2 | dc_perm_ex_v2, PI, 100 rad/s, 0.1 s, propose, do not launch | 4 tool calls; 1 experiment; table with PI, 100 rad/s, 0.1 s; cost about 0.32 CPU-s; draft hash `814080be…`; nothing launched | As in MCP.md | yes |
| 3 | "Launch it." | Claude Code showed "MCP server "spade" requests your input" (launch 1 SIMULATED experiment, the draft hash, a checkbox, Accept / Decline). Ticked and **Accept** gave **1 job queued** (`jobs` = 1 in the workspace database) | Dialog; Accept → one job | yes |
| 3b | "Launch it again." | Claude Code's model did not call the tool, and said the job was already queued. Jobs: 1 | Nothing more | yes |
| 3c | "Yes, submit a second copy." | The client called `run_experiments`; SPADE refused (no proposal), and nothing was launched. Jobs: 1. The refusal text misled the client's model (AI-N51) | Nothing more | yes (see AI-N51) |
| 3d | New proposal, then `run_experiments`, then **Decline** | The dialog appeared again; on Decline, SPADE launched nothing. Jobs: 1 | Decline → nothing | yes |

**Verdict: β12 met, with the caveat above:** the keys in the real dialog were pressed by the agent, not by a person.

## Finding

**AI-N51 (Low, open).** Over MCP, a refused `run_experiments` lists tools that the MCP server does not offer: `set_mode`, `recommend_plant`, `suggest_value`.
- **What the client's model said:** "launching isn't available in this mode; the error lists a set_mode tool … changing it is a SPADE setting for you to make".
- **What was actually needed:** the refusal should have said "propose again first".
- **Impact:** nothing was launched; the problem is only the explanation the user received.

See `AI_TECHNICAL_AUDIT.md` §13.24. Corrected on 2026-12-04 (`tests/assistant/test_ai_n51_mcp_refusal.py`).

**AI-N52 (Low, open).** In check 2 the client's model said that the proposal's "defaults used" list was empty. Reproduced: defaults accepted with `use_defaults` do not appear in the proposal. See §13.25.

## Not done

- The queued job was not run, because no worker was started. The check only asks that the launch be queued.
- The GUI-ticket path was not used, because Claude Code has elicitation.
