# Testing the SPADE beta (v0.3.0b1-rc1) in 20 minutes

> Install the release candidate **v0.3.0b1-rc1** (a GitHub pre-release of 2026-12-03: <https://github.com/lucianoradrigan/SPADE/releases/tag/v0.3.0b1-rc1>; `git checkout v0.3.0b1-rc1`, see [INSTALL.md](INSTALL.md)). β5 (Windows) and β6 (macOS) are tested on it (decision D12, 2026-12-02). In the report, write **v0.3.0b1-rc1** as the SPADE version: the package itself still says 0.2.4.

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
