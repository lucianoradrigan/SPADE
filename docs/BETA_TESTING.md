# Testing the SPADE beta (v0.3.0b1) in 20 minutes

Thank you for trying SPADE. This page tells you what to try, how to write the report, and where to send it. Install SPADE first with [INSTALL.md](INSTALL.md).

**What SPADE is.** A workbench that simulates electric drives (DC motor, PMSM, VSC, DC-DC converters), tunes their controllers and diagnoses simulated faults with small neural networks. **Everything it shows is simulated**: no result is a measurement of a real machine. The assistant ("PhD. Radrigan") is **experimental**: it runs a local model through Ollama on your computer, and it can state wrong things in its free text. Nothing you type leaves your computer.

## The five tasks (about 20 minutes)

Write down, for each task: did it work, how long it took, and anything surprising (a screenshot helps).

| # | Task | What should happen |
|---|---|---|
| 1 | **Check your computer.** In a terminal, in the SPADE folder with the environment active: `spade doctor` | One line per check: OK, WARN or FAIL, with what to do. A WARN for the assistant is fine if you have not installed Ollama. Note any FAIL |
| 2 | **A simulation.** `spade gui`, open **DC Motor**, keep the default values and press **Run simulation**. Then open the **Time signals** and **AI diagnosis** tabs | Speed, current and torque plots, labelled SIMULATED. The AI tab shows "normal" with the label *AI SUGGESTION — REQUIRES VERIFICATION* |
| 3 | **A diagnosis.** Open **AI Diagnostics**, choose a fault (for example `outer_race`), press **Generate**. Then tick **Custom value** under the speed, type 350 and press **Generate** again | At the default speed: a class with its probability bars. At 350 rad/s: a box "Outside the trained range (40–220 rad/s): no diagnosis", and no class. That box is correct behaviour: the models were trained only up to 220 rad/s |
| 4 | **The assistant, configuration mode.** Open **Assistant** and type, in your own words, a simulation you want, for example: *"Run the standard DC motor with a PI controller at 120 rad/s for 0.3 s"*. Check the draft panel, then press **Run** | The assistant fills a draft (each value shows where it came from), asks if something is missing, and launches nothing until you press Run. Note how long the answer took |
| 5 | **The assistant, objective mode.** Type a goal instead of values, for example: *"I want the DC motor's speed overshoot below 4 %; tune the PI"* | It proposes a tuning run (algorithm, budget) and waits for Run. It must not invent numbers you did not give: if one is missing it asks or shows a suggested value with its source |

If the assistant asks you a question instead of filling the proposal (the **Run** button stays disabled), answer it in the chat (for example *"yes, propose it"* or the value it asks for); note it in your report. Without a GPU a turn can take several minutes (measured: 7.8 min on a CPU, docs/HARDWARE.md).

If the assistant is unavailable (no Ollama, or a slow computer), do tasks 1–3 and say so in the report.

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

**What it never contains:** your files (documents, datasheets, uploads), SPADE's database (`spade.db`, which holds your own assistant conversations and runs), the runs folder, environment variables, your user name or computer name, or personal paths. Paths are rewritten as `~`, `<SPADE>` and `<workspace>`; your user and computer names as `<user>` and `<host>`. Open the zip and read it before sending it.

## Where to send it

Send the zip and your notes for the five tasks to: **<por definir por Luciano>**.

The report is not sent automatically: nothing leaves your computer until you send it yourself.
