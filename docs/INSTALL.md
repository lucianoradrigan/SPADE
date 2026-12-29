# Installing SPADE (v0.5.2): Linux, Windows, macOS

One guide for the three systems: install, check your computer, open the interface, and use the assistant with your own Ollama. Run the commands in order, one block at a time. Each step says what you should see.

> **Tested (2026-12-01).** The Linux section was followed word for word in a clean Ubuntu 24.04 container, as a new user (`docs/audit/install/install_guide_2026-12-01.md`). **The Windows and macOS sections have not been run on a real computer yet** (beta criteria β5 and β6): the same commands run every day on GitHub's Windows and macOS machines (CI), which is not the same as a real computer.

> **Prefer not to use a terminal?** There is an installer for Windows (`.exe`), Ubuntu and Debian (`.deb`) and macOS (`.pkg`), in the newest `app-v*` release of the [Releases page](https://github.com/lucianoradrigan/SPADE/releases). Which file to take and what the system asks the first time: [README, Installation](../README.md#installation-step-by-step). Your work is saved in `%LOCALAPPDATA%\SPADE\SPADE` (Windows), `~/.local/share/SPADE/SPADE` (Linux) or `~/Library/Application Support/SPADE/SPADE` (macOS). For the assistant, install Ollama as this guide says.

## What SPADE is, and what it is not

- **Everything is simulated.** SPADE simulates electric drives (DC motor, PMSM, VSC, DC-DC converters), tunes their controllers and diagnoses simulated faults with small neural networks. No result is a measurement of a real machine, and SPADE reads no data from hardware.
- **The assistant is experimental.** "PhD. Radrigan" answers through a local language model (Ollama, `qwen3.5:9b`). It does not meet its own benchmarks yet and can state wrong things in its free text; the values it uses always come from SPADE's tools and are shown with their source, and nothing runs until you press **Run**.
- **Your data stay on your computer.** The model runs locally; SPADE sends nothing to the internet.
- **MCP (optional).** `spade mcp` lets an MCP client (Claude Desktop, Claude Code…) use SPADE's tools. If that client's model runs in the cloud, it receives only simulation configurations, simulated results and SPADE's documentation: no tool reads your files (`docs/assistant/MCP.md`).

## What you need

- **Python 3.11 or 3.12** (installed below with `uv`; 3.13 is not supported), Git, about 4 GB of disk for SPADE.
- **For the assistant:** Ollama and about 7 GB more for the model. How fast it answers depends on your hardware: see [HARDWARE.md](HARDWARE.md) (measured: with an NVIDIA GPU of 16 GB a turn takes seconds; on the CPU alone, much longer). SPADE without the assistant needs no GPU.

---

## Linux (Ubuntu and similar)

**1. Tools.** Git, curl and zstd (the Ollama installer needs zstd):

```bash
sudo apt update
sudo apt install -y git curl zstd
```

**2. `uv`**, which installs the right Python by itself:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uv --version
```

You should see `uv 0.x.y`.

**3. SPADE:**

```bash
git clone https://github.com/lucianoradrigan/SPADE.git
cd SPADE
git checkout v0.5.2
```

`v0.5.2` is the current stable release (v0.5.0 made the assistant propose ready configurations, v0.5.1 added its avatar, v0.5.2 corrects texts; `spade doctor` shows the package version 0.5.2). Windows and macOS are validated on CI runners following this guide, not yet on users' machines. Or download its source zip from <https://github.com/lucianoradrigan/SPADE/releases/tag/v0.5.2>, unzip it and `cd` into it.

**4. Install** (a few minutes; most of it is TensorFlow):

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[viz]"
```

**5. Check your computer:**

```bash
spade doctor
```

Every line says OK, WARN or FAIL, with what to do. Before step 6, `assistant` is **WARN** ("assistant unavailable"): that is expected. There must be no FAIL.

**6. Ollama and the model** (for the assistant; skip if you only want simulations):

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3.5:9b
spade doctor
```

`ollama pull` downloads about 6.6 GB. The second `spade doctor` must say `assistant model ... digest matches the pinned 56671c2ab938…`. If it says the digest differs, your copy is a different build of the model: `ollama rm qwen3.5:9b && ollama pull qwen3.5:9b`.
If Ollama is not running as a service (a container, or a system without systemd), start it in another terminal with `ollama serve`. If it runs on another computer or port, set `OLLAMA_HOST` (for example `export OLLAMA_HOST=127.0.0.1:11500`).

**7. Open SPADE:**

```bash
spade gui
```

Open http://localhost:8501 in your browser. Stop SPADE with Ctrl+C in that terminal. Another port: `spade gui --port 8502`.

**8. First use of the assistant.** In the interface, open **Intelligence → Assistant** and type, for example, *"Run the standard DC motor with a PI controller at 120 rad/s for 0.3 s"*. The assistant fills the draft panel (each value shows its origin: user, default, suggested…), asks if something is missing and proposes the run; nothing starts until you press **Run**. Without a GPU the first answer can take minutes (HARDWARE.md).

**Every new terminal:** `cd SPADE && source .venv/bin/activate`, then `spade gui`.

**Uninstall:**

```bash
ollama rm qwen3.5:9b        # the model (optional)
cd .. && rm -rf SPADE       # SPADE, its environment and its workspace (your simulated runs)
uv cache clean              # optional: uv's download cache
```

Ollama itself: see https://github.com/ollama/ollama/blob/main/docs/linux.md#uninstall.

---

## Windows 10/11 (PowerShell)

*Not yet run on a real Windows computer (β5). Windows users can also use the double-click installer of the `app-v*` releases, which has no assistant setup (README).*

**1. Git** (skip if `git --version` already works), then close and reopen PowerShell:

```powershell
winget install --id Git.Git -e
```

**2. `uv`**, then close and reopen PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
uv --version
```

**3. SPADE:**

```powershell
git clone https://github.com/lucianoradrigan/SPADE.git
cd SPADE
git checkout v0.5.2
```

(`v0.5.2` is the stable release; `spade doctor` shows the package version 0.5.2.)

**4. Install:**

```powershell
uv venv --python 3.12 .venv
.venv\Scripts\activate
uv pip install -e ".[viz]"
```

If PowerShell refuses to run `activate` ("running scripts is disabled"), run once `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use `cmd` and `.venv\Scripts\activate.bat`.

**5. Check:** `spade doctor` (assistant WARN is expected before step 6; no FAIL).

**6. Ollama:** install it from https://ollama.com/download/windows (or `winget install Ollama.Ollama`), then in a new PowerShell:

```powershell
ollama pull qwen3.5:9b
spade doctor
```

The `assistant model` line must say the digest matches.

**7. Open SPADE:** `spade gui`, then http://localhost:8501. Stop it with Ctrl+C.

**8. First use of the assistant:** as in step 8 of Linux.

**Uninstall:** `ollama rm qwen3.5:9b`; delete the `SPADE` folder; uninstall Ollama from *Settings → Apps*.

---

## macOS (Apple Silicon)

*Not yet run on a real Mac (β6). Intel Macs need the constraints file of [INSTALL_MACOS.md](INSTALL_MACOS.md).*

**1. Tools** with Homebrew (https://brew.sh):

```bash
brew install git uv
```

**2. SPADE:**

```bash
git clone https://github.com/lucianoradrigan/SPADE.git
cd SPADE
git checkout v0.5.2
```

(`v0.5.2` is the stable release; `spade doctor` shows the package version 0.5.2.)

**3. Install:**

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[viz]"
```

**4. Check:** `spade doctor` (assistant WARN is expected before step 5; no FAIL). On Apple Silicon the GPU line says "unified memory, see RAM".

**5. Ollama:** install the app from https://ollama.com/download/mac (or `brew install ollama` and then `ollama serve` in another terminal), then:

```bash
ollama pull qwen3.5:9b
spade doctor
```

**6. Open SPADE:** `spade gui`, then http://localhost:8501.

**7. First use of the assistant:** as in step 8 of Linux.

**Uninstall:** `ollama rm qwen3.5:9b`; `rm -rf SPADE`; remove the Ollama app.

---

## Use a cloud model instead of a local one

The assistant's default is the local model (Ollama, `qwen3.5:9b`): nothing leaves your computer. Without a GPU it takes 8–10 minutes per turn ([HARDWARE.md](HARDWARE.md)), so you may prefer a commercial model **with your own account**. Two ways (decisions D7–D10 of 2026-12-02; details, sources and data policies in [assistant/PROVIDERS.md](assistant/PROVIDERS.md)):

**1. Your own MCP client (no key in SPADE).** Use Claude Code, Claude Desktop, Codex CLI or Gemini CLI, signed in with your account, and connect it to SPADE: `spade mcp` gives it SPADE's tools. Your client's model and its usage are billed to your account in that client; SPADE never sees your login. Configuration per client and three 5-minute checks: [assistant/MCP.md](assistant/MCP.md). Launches are confirmed by you, in your client or in SPADE's GUI.

**2. Your own API key in SPADE's Assistant page** (Anthropic, OpenAI, Google Gemini, or an endpoint compatible with OpenAI's API such as OpenRouter, LM Studio or vLLM):

```bash
uv pip install -e ".[viz,cloud]"        # the optional extra: the official anthropic and openai SDKs
export ANTHROPIC_API_KEY=...            # or OPENAI_API_KEY, GEMINI_API_KEY / GOOGLE_API_KEY, OPENAI_COMPATIBLE_API_KEY
spade doctor                            # "cloud: anthropic  key present (ANTHROPIC_API_KEY)"; --check-cloud also tests the connection
spade gui
```

On Windows (PowerShell): `$env:ANTHROPIC_API_KEY = "..."`. You can also type the key in the page instead: it is kept in memory for that session only and never written anywhere. In the page open **Language model**, choose the provider and the model (the price per million tokens is shown, with its date), read the notice and press **I understand: use cloud mode for this session**. While cloud mode lasts a badge says so; each answer shows its tokens and an estimated cost.

- What is sent: your chat messages, SPADE configurations, simulated results and SPADE's documentation. **No file from your computer is sent.**
- SPADE has **no** login of Claude.ai, ChatGPT or Google and never uses a subscription as the assistant's engine: for your subscription, use way 1.
- Every provider is **"not benchmarked"** with SPADE yet; cloud answers are not reproducible (no fixed seed). With a free-tier Gemini key Google may use your conversations to improve its products; use a paid-tier key.

---

## Updating with git pull

To update a copy of SPADE that you cloned before: `git pull`, then `uv pip install -e ".[viz]"` again, with the environment active.

**From v0.3.0 to a later version (AI-N59).** Git does not remove the folder `src/driveflow/viz/pages/`, because it only holds Python's cache (`__pycache__`). The pages moved to `app_pages/`. With that folder left over, a page opened by its URL right after the start (for example `http://localhost:8501/assistant`) shows "Page not found". `spade gui` warns about it and prints the command; it never deletes anything itself. Remove the folder once:

```bash
rm -rf src/driveflow/viz/pages                                   # Linux and macOS, from the SPADE folder
```

```powershell
Remove-Item -Recurse -Force src\driveflow\viz\pages            # Windows (PowerShell), from the SPADE folder
```

A fresh clone does not have this folder.

---

## If something goes wrong

- Run `spade doctor`: each problem comes with the action to take.
- `spade: command not found`: the environment is not active (`source .venv/bin/activate`, or `.venv\Scripts\activate` on Windows). Without the `spade` command: `python -m driveflow.spade_cli gui` (or `doctor`).
- Older, longer guides with every troubleshooting case: [INSTALL_UBUNTU.md](INSTALL_UBUNTU.md), [INSTALL_WINDOWS.md](INSTALL_WINDOWS.md), [INSTALL_MACOS.md](INSTALL_MACOS.md).
- Testing the beta: [BETA_TESTING.md](BETA_TESTING.md) (five tasks in 20 minutes and `spade doctor --report`).
