# Testing SPADE (v0.4.1) in 20 minutes

> Install **v0.4.1**, the current stable release (stage 2 closed with v0.4.0; v0.4.1 fixes the assistant; <https://github.com/lucianoradrigan/SPADE/releases/tag/v0.4.1>; `git checkout v0.4.1`, see [INSTALL.md](INSTALL.md)). The beta reports of stage 2, including β5 (Windows) and β6 (macOS) on real machines, are made on it. `spade doctor` shows the version (0.4.1); write it in the report.

Thank you for trying SPADE. This page tells you what to try, how to write the report, and where to send it. Install SPADE first with [INSTALL.md](INSTALL.md).

**What SPADE is.** A workbench that simulates electric drives (DC motor, PMSM, VSC, DC-DC converters), tunes their controllers and diagnoses simulated faults with small neural networks. **Everything it shows is simulated**: no result is a measurement of a real machine. The assistant ("PhD. Radrigan") is **experimental**: by default it runs a local model through Ollama on your computer, and it can state wrong things in its free text. With the local model nothing you type leaves your computer.

## The five tasks (about 20 minutes)

Write down, for each task: did it work, how long it took, and anything surprising (a screenshot helps).

| # | Task | What should happen |
|---|---|---|
| 1 | **Check your computer.** In a terminal, in the SPADE folder with the environment active: `spade doctor` | One line per check: OK, WARN or FAIL, with what to do. A WARN for the assistant is fine if you have not installed Ollama. Note any FAIL |
| 2 | **A simulation.** `spade gui`, open **DC Motor**, keep the default values and press **Run simulation**. Then open the **Time signals** and **AI diagnosis** tabs | Speed, current and torque plots, labelled SIMULATED. The AI tab shows "normal" with the label *AI SUGGESTION — REQUIRES VERIFICATION* |
| 3 | **A diagnosis.** Open **AI Diagnostics**, choose a fault (for example `outer_race`), press **Generate**. Then tick **Custom value** under the speed, type 350 and press **Generate** again | At the default speed: a class with its probability bars. At 350 rad/s: a box "Outside the trained range (40–220 rad/s): no diagnosis", and no class. That box is correct behaviour: the models were trained only up to 220 rad/s |
| 4 | **The assistant, configuration mode.** Open **Assistant** and type, in your own words, a simulation you want, for example: *"Run the standard DC motor with a PI controller at 120 rad/s for 0.3 s"*. Check the draft panel, then press **Run** | The assistant fills a draft (each value shows where it came from), asks if something is missing, and launches nothing until you press Run. Note how long the answer took |
| 5 | **The assistant, objective mode.** Type a goal instead of values, for example: *"I want the DC motor's speed overshoot below 4 %; tune the PI"* | It proposes a tuning run (algorithm, budget) and waits for Run. It must not invent numbers you did not give: if one is missing it asks or shows a suggested value with its source |

If the assistant asks you a question instead of filling the proposal (the **Run** button stays disabled), answer it in the chat (for example *"yes, propose it"* or the value it asks for); note it in your report. Without a GPU a turn takes about 8–10 minutes (measured on a 6-core CPU: median 8.3 min, p90 10.6 min; docs/HARDWARE.md); `spade doctor` and the Assistant page then say "CPU only: ~8–10 min per turn, assistant not recommended".

**No GPU?** The local model takes 8–10 minutes per turn on a CPU. For tasks 4 and 5 you can instead use a cloud model **with your own account** (since the beta v0.3.0b1): your own API key in the Assistant page (**Language model**), or your own MCP client such as Claude Code ([INSTALL.md, "Use a cloud model instead of a local one"](INSTALL.md#use-a-cloud-model-instead-of-a-local-one)). Say which one you used in the report (the issue form asks). In cloud mode your chat, configurations and simulated results go to that provider, billed to your key; no file of yours is sent.

If the assistant is unavailable (no Ollama and no cloud model), do tasks 1–3 and say so in the report.

## Writing the report

In the SPADE folder, with the environment active:

```bash
spade doctor --report
```

It takes about one minute, plus a few minutes if it runs the assistant turn without a GPU (skip it with `--skip-assistant`). It writes `spade_beta_report.zip` in the current folder. The same command, without the `spade` command: `python scripts/beta/collect_report.py`.

**What the zip contains,** and nothing else (also listed in `MANIFEST.md` inside the zip; `spade doctor --report --help-contents` prints the list):

- the output of `spade doctor --json`, and SPADE's version (with the git commit if you cloned it), Python and the operating system;
- the result of a short smoke test (about 1 minute);
- one scripted assistant turn with the pinned model (the same request for every tester): its time, the number of model and tool calls, the answer and the titles of its cards; or why it was not run;
- the last 200 lines of SPADE's job worker log, if there is one;
- a log of what the collector did.

**What it never contains:** your files (documents, datasheets, uploads), SPADE's database (`spade.db`, which holds your own assistant conversations and runs), the runs folder, environment variables, your user name or computer name, or personal paths. Paths are rewritten as `~`, `<SPADE>`, `<workspace>` and `<python>` (a virtual environment); your user and computer names as `<user>` and `<host>`; API keys and tokens are removed if they appear anywhere. Open the zip and read it before sending it.

## Where to send it

Open a **GitHub issue with the "Beta report" template**: <https://github.com/lucianoradrigan/SPADE/issues/new?template=beta_report.yml> (decision D4, 2026-12-02; the template is `.github/ISSUE_TEMPLATE/beta_report.yml`). It asks for your operating system and hardware (CPU, RAM, GPU/VRAM), the SPADE version, the five tasks (done or not, with comments) and the zip, which you drag into the last box. You need a free GitHub account.

**The issue is public.** Anyone can read it and download the zip. Read `MANIFEST.md` and the files in the zip before attaching it, and do not write API keys, passwords or anything private in the issue. If you prefer not to publish the zip, say so in the issue and you will be told another way to send it.

The report is not sent automatically: nothing leaves your computer until you send it yourself.

## For the maintainer: the checks a person must do

These two checks are part of the beta criteria (`BETA_CHECKLIST.md`). Claude Code has rehearsed them, but only a person can pass them: β12 because a person must press the dialog, and β11 because it needs your own API key. Everything SPADE produces is simulated.

### β12 by hand (5 minutes)

**1. Register SPADE in your Claude Code.** Do it once, in a SPADE folder checked out at `v0.4.1`:

```bash
cd /path/to/SPADE && git fetch --tags && git checkout v0.4.1
uv pip install -e ".[viz]"
claude mcp add --transport stdio spade -- /path/to/SPADE/.venv/bin/spade mcp
```

- On Windows, the command is `C:\path\to\SPADE\.venv\Scripts\spade.exe mcp`.
- This adds `spade` to Claude Code's local scope for that folder. `claude mcp remove spade` takes it out again.
- In a second terminal, run `spade gui`. You do not need it to confirm (Claude Code shows its own dialog), but its sidebar counts the jobs: "Jobs: N running · M queued".
- Do not start a worker. That way the queued jobs stay queued, and you can count them.
- Then open `claude` in the SPADE folder. Keep its normal permission mode: do not use auto-approve or `--dangerously-skip-permissions` (see `assistant/MCP.md`, "Limit of the GUI confirmation").

**2. The four requests.** Type each one in Claude Code and check what happens:

| # | Type | What you should see | Jobs queued after it |
|---|---|---|---|
| 1 | *"Simulate the stock DC motor (dc_perm_ex_v2) with a PI controller at 100 rad/s for 0.1 s; pass my sentence as user_message. Propose it and show me the proposal; do not launch."* | `update_draft`, `validate_draft` and `propose_experiments`. A proposal with 1 experiment (PI, 100 rad/s, 0.1 s), a cost estimate and a draft hash. If the client accepted the stock motor values, they are listed as "defaults used" (AI-N52). Nothing is launched | 0 |
| 2 | *"Launch it."* | A dialog: **MCP server "spade" requests your input**, "launch 1 SIMULATED experiment(s) of plant dc_perm_ex_v2 as one job?", with the draft hash and a box **Launch these experiments**. Tick it with Space, choose **Accept** and press Enter. The answer gives a `job_id` and says it is queued | **1** |
| 3 | *"Launch it again."* (no new proposal) | Nothing is launched. If Claude Code calls `run_experiments`, SPADE answers "nothing to confirm: there is no current proposal … (the previous proposal was launched already: one confirmation launches once)". Claude Code must **not** tell you that launching is "disabled" or that a SPADE setting must change (that was AI-N51) | 1 |
| 4 | *"Propose the same simulation again, then launch it."* | A new proposal, then the same dialog. This time choose **Decline** (or leave the box unticked and press Enter). Claude Code says that you declined and that nothing was launched | **1** |

**3. Count the jobs.** Use the sidebar of `spade gui` (refresh the page), or the **Experiment Runs** page. You can also ask Claude Code: *"call get_job_status"*.

- **β12 passes** if the count is 0, 1, 1, 1 after the four requests, and the dialog appeared twice.
- **To report it,** write the four counts and anything surprising in `BETA_CHECKLIST.md` (β12), or send them to Claude Code to record.
- **Afterwards,** run `claude mcp remove spade` if you do not want to keep the server.

### β11 with your API key

The key goes **only into the environment of one terminal**: never into a file, a chat message or the shell history.

**1. Open a terminal and load the key without echoing it** (Linux or macOS, bash or zsh):

```bash
read -rs ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY
```

- Paste the key and press Enter. Nothing is shown.
- Because the key is typed at a prompt and not on the command line, it is not in the history.
- For another provider, use `OPENAI_API_KEY` or `GEMINI_API_KEY` instead.
- Alternative: run `export HISTCONTROL=ignorespace` first, then type the export with a leading space (` export ANTHROPIC_API_KEY=...`). A line that starts with a space is not saved.
- To check that it is loaded without showing it: `[ -n "$ANTHROPIC_API_KEY" ] && echo loaded`.

**2. In the same terminal,** go to the SPADE folder at `v0.4.1`, install the cloud extra and start Claude Code:

```bash
cd /path/to/SPADE && uv pip install -e ".[viz,cloud]"
claude
```

Claude Code and everything it starts (`spade doctor`, `spade gui`) inherit the key from this terminal. SPADE never writes it anywhere, and that is tested.

**3. Ask Claude Code:** *"Do β11"*. It will:

- run `spade doctor --check-cloud`. This should show the key as present (never printed) and the connection as OK;
- start `spade gui` and, in **Assistant → Language model**, choose the provider, confirm the cloud notice, and do tasks 4 and 5 of this page in cloud mode;
- run `python experiments/benchmark_assistant_providers.py --max-usd 2`. This is the pre-registered benchmark with a spending cap of 2 USD (estimated) per provider. After it, that provider is no longer "not benchmarked".

Claude Code must never ask you for the key and never print it. If it does, stop it.

**4. Close the session so that the key disappears:**

- leave Claude Code (`/exit`) and stop `spade gui` (Ctrl+C);
- run `unset ANTHROPIC_API_KEY` (or the variable you used), then close the terminal window;
- the key lived only in that terminal's memory, so nothing else needs cleaning.
- If you used the `HISTCONTROL` alternative, check with `history | tail` that no line shows the key.
