"""C3 (round 2026-12-01): the whole interface in a real browser (Chromium, Playwright) on Linux, Windows and macOS.

- `spade gui` is started; every one of the 19 pages opens without an exception, and every page with a simulation
  action runs one simulation; the result is labelled SIMULATED, and the pages with a prediction show
  "AI SUGGESTION — REQUIRES VERIFICATION";
- AI Diagnostics at 350 rad/s shows the "Outside the trained range … no diagnosis" box and no prediction (AI-N40);
- the Assistant completes a whole turn in the browser, avatar component included, on a recorded cassette (no Ollama
  on the runners): the lesson of AI-N39 (a turn that never finished in a real browser) on the three systems.

Marker `browser`; runs only with `pytest --run-browser` (CI job `gui-browser` in tests.yml) because it needs a
browser: `python -m playwright install chromium`. Uses the system Chrome when /usr/bin/google-chrome exists."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from driveflow.assistant.core.loop import FIXED_TEXT

pytestmark = pytest.mark.browser
ROOT = Path(__file__).resolve().parents[2]
CHROME = "/usr/bin/google-chrome"
SUGGESTION = "AI SUGGESTION — REQUIRES VERIFICATION"
OUTSIDE = "Outside the trained range"

#: page file stem -> the button that runs one simulation on that page, or (tab, button) when it sits in a tab
#: (None: the page has no simulation of its own, and why)
ACTIONS = {
    "overview": None,  # landing page: status and links
    "experiment_runs": None,  # queues a job for the worker; nothing is simulated in the page
    "dc_motor": "Run simulation",
    "pmsm": "Generate PMSM cloud",
    "vsc_dpc": "Generate DPC scenario",
    "dcdc_converters": "Generate Buck scenario",
    "motor_twin": ("Simulate", "Run motor twin"),  # the first tab, "Test bench", has its own test
    "plecs_plant_studio": None,  # needs a PLECS export or an FMU (not on the runners)
    "tuning_studio": None,  # queues a tuning job for the worker
    "rl_lab": ("Reward", "Preview on baseline episode"),  # one baseline episode with the reward terms
    "ai_diagnostics": "Generate",
    "edge_deployment": None,  # export and code generation, no simulation
    "transfer_learning": None,  # needs a dataset folder
    "model_registry": None,
    "assistant": None,  # its own test below (a whole turn)
    "monitoring": "Run monitoring",
    "alert_history": None,
    "documentation": None,
    "algorithm_guide": None,
}
WITH_PREDICTION = {"dc_motor", "ai_diagnostics", "monitoring"}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start(cmd, env) -> tuple[subprocess.Popen, str]:
    port = cmd[-1] if cmd[-1].isdigit() else None
    log = open(Path(env["SPADE_WORKSPACE"]) / f"server_{port}.log", "w", encoding="utf-8")
    # its own process group: `spade gui` starts Streamlit as a child, which must stop with it (2026-12-07: a test
    # run left that child serving after terminate() stopped only the parent)
    group = {"start_new_session": True} if os.name == "posix" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, **group)
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 240
    while time.time() < deadline:
        assert proc.poll() is None, f"server exited with {proc.returncode}: {cmd}"
        try:
            with urllib.request.urlopen(base + "/_stcore/health", timeout=2) as r:
                if r.status == 200:
                    return proc, base
        except OSError:
            time.sleep(1)
    _stop(proc)
    raise AssertionError(f"no health answer from {cmd}")


def _stop(proc):
    """Stop the server and its children (the whole process group / tree)."""
    if os.name == "posix":
        import signal

        for sig, wait in ((signal.SIGTERM, 20), (signal.SIGKILL, 5)):
            try:
                os.killpg(proc.pid, sig)
            except ProcessLookupError:
                break
            try:
                proc.wait(timeout=wait)
                break
            except subprocess.TimeoutExpired:
                continue
    else:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
        proc.wait(timeout=20)


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    ws = tmp_path_factory.mktemp("browser_ws")
    return {**os.environ, "SPADE_WORKSPACE": str(ws), "TF_CPP_MIN_LOG_LEVEL": "3", "OLLAMA_HOST": f"127.0.0.1:{_free_port()}"}


@pytest.fixture(scope="module")
def gui(env):
    """`spade gui`, as a user starts it."""
    exe = shutil.which("spade")
    if exe is None and os.environ.get("CI"):
        pytest.fail("the spade command is not installed (pip install -e .)")
    port = str(_free_port())
    cmd = [exe, "gui", "--port", port] if exe else [sys.executable, "-m", "driveflow.spade_cli", "gui", "--port", port]
    proc, base = _start(cmd, env)
    yield base
    _stop(proc)


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    kw = {"executable_path": CHROME} if Path(CHROME).exists() else {}
    b = pw.chromium.launch(args=["--no-sandbox"], **kw)
    yield b
    b.close()
    pw.stop()


def _settle(page, timeout=300):
    page.wait_for_selector("[data-testid='stApp']", timeout=90000)
    page.wait_for_timeout(1000)
    t0, quiet = time.time(), 0.0
    while time.time() - t0 < timeout:
        busy = page.locator("[data-testid='stStatusWidget']").count() > 0 or page.locator("[data-testid='stSpinner']").count() > 0
        quiet = 0.0 if busy else quiet + 0.5
        if quiet >= 2.0:
            return
        page.wait_for_timeout(500)
    raise AssertionError("the page did not settle")


def _open(browser, base, name):
    page = browser.new_context(viewport={"width": 1440, "height": 1500}).new_page()
    page.set_default_timeout(120000)
    page.goto(base + "/", wait_until="domcontentloaded")  # the root first (direct deep links can miss the session)
    _settle(page)
    if name != "overview":
        page.goto(f"{base}/{name}", wait_until="domcontentloaded")
    # wait until the page has rendered something: on the slower Windows runner the status widget may not have appeared
    # yet when _settle starts, and the main area was read empty (first CI run of this job, 2026-12-01)
    page.wait_for_function("() => { const m = document.querySelector(\"[data-testid='stMain']\"); return m && m.innerText.trim().length > 40; }",
                           timeout=120000)
    _settle(page)
    return page


def _button(page, label):
    """A button by its visible label; a Material icon, when the button has one, is part of the accessible name."""
    return page.get_by_role("button", name=re.compile(rf"(^|\s){re.escape(label)}$")).first


def _main_text(page) -> str:
    return page.locator("[data-testid='stMain']").first.inner_text()


def _exceptions(page) -> list[str]:
    return [e.inner_text()[:400] for e in page.locator("[data-testid='stException']").all()]


def test_the_table_covers_every_page():
    sys.path.insert(0, str(ROOT / "src"))
    from driveflow.viz.app import PAGES

    stems = [Path(f).stem for items in PAGES.values() for f, _, _ in items]
    assert len(stems) == 19 and set(stems) == set(ACTIONS)


@pytest.mark.parametrize("name", list(ACTIONS))
def test_every_page_opens_and_simulates(browser, gui, name):
    page = _open(browser, gui, name)
    try:
        assert page.get_by_text("does not seem to exist").count() == 0, f"{name}: page not found"
        assert not _exceptions(page), f"{name} on open: {_exceptions(page)}"
        assert "simulated" in _main_text(page).lower(), f"{name}: no SIMULATED label on the page"
        button = ACTIONS[name]
        if button is None:
            return
        tab, button = button if isinstance(button, tuple) else (None, button)
        if tab:
            page.get_by_role("tab", name=tab).click()
            _settle(page)
        _button(page, button).click()
        _settle(page)
        assert not _exceptions(page), f"{name} after '{button}': {_exceptions(page)}"
        if name == "dc_motor":
            page.get_by_role("tab", name="AI diagnosis").click()
            _settle(page)
        text = _main_text(page)
        assert "simulated" in text.lower(), f"{name}: the result is not labelled SIMULATED"
        if name in WITH_PREDICTION:
            assert SUGGESTION in text, f"{name}: the prediction is not labelled '{SUGGESTION}'"
            assert OUTSIDE not in text, f"{name}: the default values must be inside the trained envelope (A1)"
    finally:
        page.context.close()


def test_outside_the_envelope_there_is_no_diagnosis(browser, gui):
    page = _open(browser, gui, "ai_diagnostics")
    try:
        page.get_by_text("Custom value").first.click()
        _settle(page)
        num = page.locator("[data-testid='stNumberInput'] input").first
        num.fill("350")
        num.press("Enter")
        _settle(page)
        _button(page, "Generate").click()
        _settle(page)
        text = _main_text(page)
        assert OUTSIDE in text and "no diagnosis" in text, "no 'Outside the trained range … no diagnosis' box at 350 rad/s"
        assert "Classifier output" not in text, "a prediction is shown outside the envelope"
        assert not _exceptions(page)
    finally:
        page.context.close()


def _call(name, **a):
    return {"function": {"name": name, "arguments": a}}


def _reply(content="", *calls):
    msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
    return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}


OPS = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set_controller", "controller_type": "PI"},
       {"op": "set", "field": "omega_ref_rad_s", "value": 100, "unit": "rad/s"}, {"op": "set", "field": "duration_s", "value": 0.1, "unit": "s"}]


@pytest.fixture(scope="module")
def replay_gui(env, tmp_path_factory):
    cas = tmp_path_factory.mktemp("cassette") / "turn.json"
    # proposal_fixed_text and auto_propose are on in configs/assistant.yaml (Luciano's OK of 2026-12-07, in dev with the v5 merge):
    # a proposal or a launch ends the turn with SPADE's fixed sentence, so no model reply follows propose / run
    exchanges = [_reply("", _call("set_mode", mode="configuration"), _call("update_draft", ops=OPS)), _reply("", _call("propose_experiments")),
                 _reply("", _call("run_experiments"))]
    cas.write_text(json.dumps({"format": 1, "exchanges": exchanges}), encoding="utf-8")
    proc, base = _start([sys.executable, str(ROOT / "tests" / "browser" / "replay_server.py"), str(cas), str(_free_port())], env)
    yield base
    _stop(proc)


def test_a_whole_assistant_turn_in_the_browser(browser, replay_gui):
    page = _open(browser, replay_gui, "assistant")
    try:
        page.wait_for_selector(".rad-root", state="attached", timeout=120000)  # the avatar component (raises if it never renders)
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill("Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s.")
        box.press("Enter")
        t0 = time.time()
        while time.time() - t0 < 180 and "Proposal: 1 experiment(s)" not in _main_text(page):
            page.wait_for_timeout(1000)
        _settle(page)
        text = _main_text(page)
        assert "Proposal: 1 experiment(s) on dc_perm_ex_v2 (PI)" in text, "the turn did not finish in the browser (AI-N39)"
        assert page.locator("[data-testid='stChatMessage']").count() >= 2
        run = _button(page, "Run")
        assert run.is_enabled(), "the Run button stays disabled after the proposal"
        # nothing is launched before the confirmation: no job card, no job in the store, and the scripted run_experiments
        # reply (the third) has not been requested
        assert not re.search(r"Job job-\S+ submitted", text) and "queued" not in text, "a job was launched before Run"
        page.wait_for_timeout(3000)
        assert not re.search(r"Job job-\S+ submitted", _main_text(page)), "a job was launched before Run"
        run.click()  # the confirmation comes from the interface only
        t0 = time.time()
        while time.time() - t0 < 180 and not re.search(r"Job job-\S+ submitted", _main_text(page)):
            page.wait_for_timeout(1000)
        _settle(page)
        assert re.search(r"Job job-\S+ submitted", _main_text(page)), "the turn after Run did not finish (no submitted-job card)"
        assert page.locator(".rad-root").count() > 0 and not _exceptions(page)
    finally:
        page.context.close()


@pytest.fixture(scope="module")
def confirm_gui(env, tmp_path_factory):
    """AI-N70 (hotfix v0.4.1, H4): the cases of docs/audit/assistant/conversations_2026-12 after a launch (cv02, cv08,
    cv12, cv13). After the proposal no model reply is scripted: every text after it comes from SPADE's templates."""
    cas = tmp_path_factory.mktemp("cassette_n70") / "turn.json"
    exchanges = [_reply("", _call("set_mode", mode="configuration"), _call("update_draft", ops=OPS)), _reply("", _call("propose_experiments"))]
    cas.write_text(json.dumps({"format": 1, "exchanges": exchanges}), encoding="utf-8")
    proc, base = _start([sys.executable, str(ROOT / "tests" / "browser" / "replay_server.py"), str(cas), str(_free_port())], env)
    yield base
    _stop(proc)


def test_ai_n70_confirmation_texts_follow_the_state_in_the_browser(browser, confirm_gui):
    from driveflow.assistant import confirmation_text as ct

    page = _open(browser, confirm_gui, "assistant")

    def send(msg, expect, before):
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill(msg)
        box.press("Enter")
        t0 = time.time()
        while time.time() - t0 < 180 and _main_text(page).count(expect) <= before:
            page.wait_for_timeout(1000)
        _settle(page)
        assert _main_text(page).count(expect) > before, f"no {expect!r} after {msg!r}"

    try:
        page.wait_for_selector(".rad-root", state="attached", timeout=120000)
        send("Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s.", "Proposal: 1 experiment(s)", 0)
        # cv08: a yes outside the fixed D2 list is not a confirmation; nothing runs ("go ahead" joined the list on 2026-12-21)
        send("sounds good", ct.TEXT["pending"]["en"], 0)
        assert not re.search(r"Job job-\S+ submitted", _main_text(page))
        _button(page, "Run").click()
        t0 = time.time()
        while time.time() - t0 < 180 and "Launched: job-" not in _main_text(page):
            page.wait_for_timeout(1000)
        _settle(page)
        text = _main_text(page)
        assert re.search(r"Launched: job-\S+\. You will see it in Experiment Runs\.", text) and "Proposal ready:" not in text.split("Launched: job-")[-1]
        n = text.count(ct.TEXT["nothing"]["en"])
        send("yes", ct.TEXT["nothing"]["en"], n)  # cv02 / cv12: a repeated yes after the launch
        send("go ahead", ct.TEXT["nothing"]["en"], n + 1)
        send("mejor no", ct.TEXT["nothing"]["en"], n + 2)  # cv13
        assert len(re.findall(r"Job job-\S+ submitted", _main_text(page))) == 1 and not _exceptions(page)
    finally:
        page.context.close()


STOCK = ["motor_parameter_overrides", "load_torque_nm", "dc_supply_v", "dc_limit_overrides"]


@pytest.fixture(scope="module")
def defaults_gui(env, tmp_path_factory):
    """AI-N52 in the GUI (D1 of 2026-12-05): a turn that accepts the stock motor with use_defaults, then proposes."""
    cas = tmp_path_factory.mktemp("cassette_n52") / "turn.json"
    exchanges = [_reply("", _call("set_mode", mode="configuration"), _call("update_draft", ops=OPS + [{"op": "use_defaults", "fields": STOCK}])),
                 _reply("", _call("propose_experiments"))]
    cas.write_text(json.dumps({"format": 1, "exchanges": exchanges}), encoding="utf-8")
    proc, base = _start([sys.executable, str(ROOT / "tests" / "browser" / "replay_server.py"), str(cas), str(_free_port())], env)
    yield base
    _stop(proc)


def test_ai_n52_defaults_used_in_the_browser(browser, defaults_gui):
    """The proposal card's "Defaults used (N)" section is collapsed; opened, it shows each default with its value and
    origin, including those accepted with use_defaults."""
    page = _open(browser, defaults_gui, "assistant")
    try:
        page.wait_for_selector(".rad-root", state="attached", timeout=120000)
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill("Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s.")
        box.press("Enter")
        t0 = time.time()
        while time.time() - t0 < 180 and "Proposal: 1 experiment(s)" not in _main_text(page):
            page.wait_for_timeout(1000)
        _settle(page)
        assert "Proposal: 1 experiment(s) on dc_perm_ex_v2 (PI)" in _main_text(page)
        exp = page.locator("[data-testid='stExpander']").filter(has_text="Defaults used (")
        assert exp.count() == 1, "no 'Defaults used (N)' section on the proposal card"
        assert "accepted with use_defaults" not in _main_text(page), "the section must start collapsed"
        exp.locator("summary").first.click()
        page.wait_for_timeout(1500)
        inner = exp.first.inner_text()
        from driveflow.assistant import field_names  # plan 2026-12-19 F0.3: fields shown by their human name, never the identifier

        for f in STOCK:
            assert field_names.label(f, "en") + ":" in inner and f + ":" not in inner, f
        assert "r_a 0.016" in inner and inner.count("origin DEFAULT (accepted with use_defaults)") == len(STOCK)
        assert not re.search(r"Job job-\S+ submitted", _main_text(page)), "a proposal launched without confirmation"
        if os.environ.get("SPADE_BROWSER_SHOTS"):  # evidence screenshot, only when asked for
            page.screenshot(path=str(Path(os.environ["SPADE_BROWSER_SHOTS"]) / "ai_n52_defaults_used.png"), full_page=True)
        assert not _exceptions(page)
    finally:
        page.context.close()


@pytest.fixture(scope="module")
def recovered_error_gui(env, tmp_path_factory):
    """AI-N49 (round 2026-12-02, D3): a turn where one update_draft call fails and the model recovers."""
    cas = tmp_path_factory.mktemp("cassette_n49") / "turn.json"
    bad = [{"op": "set_plant", "plant": "dc_perm_ex_v2"}, {"op": "set", "field": "controller_type", "value": "PI"}]
    exchanges = [_reply("", _call("set_mode", mode="configuration"), _call("update_draft", ops=bad)), _reply("", _call("update_draft", ops=OPS)),
                 _reply("The draft is ready; check it on the right.")]
    cas.write_text(json.dumps({"format": 1, "exchanges": exchanges}), encoding="utf-8")
    proc, base = _start([sys.executable, str(ROOT / "tests" / "browser" / "replay_server.py"), str(cas), str(_free_port())], env)
    yield base
    _stop(proc)


def test_ai_n49_the_avatar_drops_a_recovered_tool_error_in_the_browser(browser, recovered_error_gui):
    """AI-N49 / D3: after the turn ends normally, no avatar on the page (side and compact header) is in the error state
    or shows the tool error's text."""
    page = _open(browser, recovered_error_gui, "assistant")
    try:
        page.wait_for_selector(".rad-root", state="attached", timeout=120000)
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill("Set up the stock DC motor with a PI controller at 100 rad/s for 0.1 s.")
        box.press("Enter")
        t0 = time.time()
        # the draft is complete, so SPADE proposes it (auto_propose) and the turn ends with the fixed proposal sentence
        # plan 2026-12-19 (F2): the proposal is shown with SPADE's template (defining.TEMPLATE), no longer the fixed sentence
        lead = "I propose this simulation of the DC motor (v2) with PI"
        while time.time() - t0 < 180 and lead not in _main_text(page):
            page.wait_for_timeout(1000)
        _settle(page)
        assert lead in _main_text(page), "the turn did not finish in the browser"
        page.wait_for_timeout(1500)  # the component applies its last props
        states = page.eval_on_selector_all(".rad-root", "els => els.map(e => [e.dataset.state, e.querySelector('.rad-status-text').textContent])")
        assert states, "no avatar on the page"
        assert all(s != "error" and "controller_type" not in t for s, t in states), states
        assert not re.search(r"Job job-\S+ submitted", _main_text(page)), "SPADE's own proposal launched without confirmation"
        assert not _exceptions(page)
    finally:
        page.context.close()


@pytest.fixture(scope="module")
def cloud_gui(env):
    """C9 (2026-12-02): a simulated cloud provider; a fake key in the environment (never a real one, never sent)."""
    e = {**env, "ANTHROPIC_API_KEY": "sk-ant-browser-test-" + "0" * 24}
    proc, base = _start([sys.executable, str(ROOT / "tests" / "browser" / "cloud_replay_server.py"), str(_free_port())], e)
    yield base
    _stop(proc)


def test_cloud_mode_in_the_browser(browser, cloud_gui):
    """C7/C9: the local model is the default; cloud mode only after the notice is confirmed; then a permanent badge, a
    cloud caption, a whole turn, and tokens with an estimated cost. The fake key never appears on the page."""
    page = _open(browser, cloud_gui, "assistant")
    try:
        page.wait_for_selector(".rad-root", state="attached", timeout=120000)
        assert "CLOUD MODE ·" not in _main_text(page) and "Local model" in _main_text(page)
        page.get_by_text("Language model: local (Ollama)").first.click()
        page.wait_for_timeout(1500)
        page.locator("[data-testid='stSelectbox']").first.click()
        page.wait_for_timeout(1000)
        page.get_by_role("option").filter(has_text="Anthropic (Claude API)").first.click()
        _settle(page)
        text = _main_text(page)
        assert "CLOUD MODE — your chat messages, SPADE configurations and simulated results are sent to Anthropic (Claude API) (claude-sonnet-5-5)" in text
        assert "CLOUD MODE ·" not in text  # not active before the confirmation
        _button(page, "I understand: use cloud mode for this session").click()
        _settle(page)
        assert "☁ CLOUD MODE · Anthropic (Claude API) · claude-sonnet-5-5" in _main_text(page)
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill("Simulate the stock DC motor with a PI controller at 100 rad/s for 0.1 s.")
        box.press("Enter")
        t0 = time.time()
        while time.time() - t0 < 180 and "Proposal: 1 experiment(s)" not in _main_text(page):
            page.wait_for_timeout(1000)
        _settle(page)
        text = _main_text(page)
        assert "Proposal: 1 experiment(s) on dc_perm_ex_v2 (PI)" in text and "cloud: anthropic/claude-sonnet-5-5" in text and "estimate, prices of 2026-12-02" in text
        assert "☁ CLOUD MODE" in text and "runs on this machine" not in text
        assert "sk-ant-browser-test" not in page.content() and not _exceptions(page)
    finally:
        page.context.close()


@pytest.mark.parametrize("stem", sorted(ACTIONS))
def test_each_page_opens_by_its_direct_url_on_a_fresh_server(env, browser, stem):
    """v0.3.1 (Luciano 2026-12-08): /assistant opened first after a server start showed Streamlit's flat page list and a
    narrow layout: a folder named pages/ next to app.py made Streamlit run the page without app.py until st.navigation
    was first called. The pages live in app_pages/ now. Each page is the FIRST URL its own fresh server sees."""
    exe = shutil.which("spade")
    port = str(_free_port())
    cmd = [exe, "gui", "--port", port] if exe else [sys.executable, "-m", "driveflow.spade_cli", "gui", "--port", port]
    proc, base = _start(cmd, env)
    try:
        page = browser.new_page()
        page.goto(f"{base}/{stem}")
        page.wait_for_selector("[data-testid='stApp']", timeout=90000)
        page.wait_for_selector("[data-testid='stNavSectionHeader']", timeout=60000)  # app.py's grouped menu, not the flat one
        assert page.title() == "SPADE · Engineering Workbench"  # set_page_config of app.py ran
        assert page.url.rstrip("/").endswith("" if stem == "overview" else f"/{stem}")  # overview is the default page: /
        page.close()
    finally:
        _stop(proc)



# ------------------------------------------------------------------------------------------- plan 2026-12-19 F4
HANDOFF_PAGES = [("dc_motor", "dc_near_rated", "280"), ("pmsm", "pmsm_mtpa", None), ("dcdc_converters", "buck_12v", "12"),
                 ("vsc_dpc", "vsc_dpc_80v", "80"), ("tuning_studio", "tune_pi_overshoot", None), ("ai_diagnostics", "diag_outer_race", "outer_race")]


@pytest.fixture(scope="module")
def examples_gui(env, tmp_path_factory):
    """The interface with an empty cassette: requests for examples are answered without a model call."""
    cas = tmp_path_factory.mktemp("cassette_f4") / "turn.json"
    cas.write_text(json.dumps({"format": 1, "exchanges": []}), encoding="utf-8")
    proc, base = _start([sys.executable, str(ROOT / "tests" / "browser" / "replay_server.py"), str(cas), str(_free_port())], env)
    yield base
    _stop(proc)


@pytest.mark.parametrize("name,example,shown", HANDOFF_PAGES, ids=[p[0] for p in HANDOFF_PAGES])
def test_f4_a_page_opened_with_an_example_is_configured_and_runs_nothing(browser, examples_gui, name, example, shown):
    """?example=<id> (the only thing a URL may carry): the notice, the example's values, nothing run; Back to my values."""
    from driveflow.assistant import examples as X

    page = browser.new_context(viewport={"width": 1440, "height": 1500}).new_page()
    page.set_default_timeout(120000)
    try:
        page.goto(examples_gui + "/", wait_until="domcontentloaded")
        _settle(page)
        page.goto(f"{examples_gui}/{name}?example={example}", wait_until="domcontentloaded")
        page.wait_for_function("() => { const m = document.querySelector(\"[data-testid='stMain']\"); return m && m.innerText.includes('Configured by the assistant'); }",
                               timeout=120000)
        _settle(page)
        text = _main_text(page)
        assert "Configured by the assistant: " + X.get(example)["title"]["en"] in text
        assert not _exceptions(page)
        if shown:  # a select box holds its value in an input, which innerText does not include
            on_page = page.evaluate("v => document.querySelector(\"[data-testid='stMain']\").innerText.includes(v) || "
                                    "[...document.querySelectorAll('input')].some(i => (i.value || '').includes(v))", shown)
            assert on_page, f"{name}: the example's value {shown} is not on the page"
        assert SUGGESTION not in text and "Classifier output" not in text, f"{name}: something ran on opening"
        _button(page, "Back to my values").click()
        _settle(page)
        assert "Configured by the assistant" not in _main_text(page) and not _exceptions(page)
    finally:
        page.context.close()


def test_f4_open_in_the_page_from_the_assistant(browser, examples_gui):
    page = _open(browser, examples_gui, "assistant")
    try:
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill("algo preconfigurado del DC-DC buck para probar")
        box.press("Enter")
        t0 = time.time()
        while time.time() - t0 < 120 and "Abrir en la página" not in _main_text(page):
            page.wait_for_timeout(1000)
        _settle(page)
        page.get_by_role("button", name=re.compile(r"Abrir en la página: Buck con escalón de carga")).first.click()
        page.wait_for_function("() => { const m = document.querySelector(\"[data-testid='stMain']\"); return m && m.innerText.includes('Configured by the assistant'); }",
                               timeout=120000)
        _settle(page)
        assert "/dcdc_converters" in page.url
        text = _main_text(page)
        assert "Configured by the assistant: Buck with a load step" in text and not _exceptions(page)
        if os.environ.get("SPADE_BROWSER_SHOTS"):
            page.screenshot(path=str(Path(os.environ["SPADE_BROWSER_SHOTS"]) / "f4_open_in_page.png"), full_page=True)
    finally:
        page.context.close()


# ------------------------------------------------------------------------------------------- plan 2026-12-19 F5
def _dock(page):
    return page.locator(".spade-dock").first  # Playwright's CSS locators pierce the component's open shadow root


def _configured(base, browser, name, example, width=1440, reduced=False):
    ctx = browser.new_context(viewport={"width": width, "height": 900}, reduced_motion="reduce" if reduced else "no-preference")
    page = ctx.new_page()
    page.set_default_timeout(120000)
    page.goto(base + "/", wait_until="domcontentloaded")
    _settle(page)
    page.goto(f"{base}/{name}?example={example}", wait_until="domcontentloaded")
    page.wait_for_function("() => { const m = document.querySelector(\"[data-testid='stMain']\"); return m && m.innerText.includes('Configured by the assistant'); }",
                           timeout=120000)
    _settle(page)
    _dock(page).wait_for(state="visible", timeout=60000)
    return page


def test_f5_the_dock_explains_the_example_and_the_page_still_simulates_with_it_open(browser, examples_gui):
    page = _configured(examples_gui, browser, "dc_motor", "dc_load_20pct")
    try:
        dock = _dock(page)
        assert "Load at 20 % of rated torque" in dock.inner_text() and "SIMULATED" in dock.inner_text()
        _button(page, "Run simulation").click()  # the panel is open and must not block the page
        _settle(page)
        assert not _exceptions(page)
        page.get_by_role("tab", name="AI diagnosis").click()
        _settle(page)
        assert SUGGESTION in _main_text(page)
        if os.environ.get("SPADE_BROWSER_SHOTS"):
            page.screenshot(path=str(Path(os.environ["SPADE_BROWSER_SHOTS"]) / "f5_dock_dc_motor.png"), full_page=False)
    finally:
        page.context.close()


def test_f5_minimize_persists_across_pages_close_hides_back_opens_the_chat(browser, examples_gui):
    page = _configured(examples_gui, browser, "vsc_dpc", "vsc_dpc_default")
    try:
        dock = _dock(page)
        dock.locator(".dock-min").click()
        page.wait_for_timeout(1500)
        assert dock.locator(".dock-bubble").is_visible() and not dock.locator(".dock-panel").is_visible()
        page.get_by_role("link", name=re.compile("DC Motor")).first.click()  # another page: the panel keeps its mode
        _settle(page)
        assert _dock(page).locator(".dock-bubble").is_visible()
        _dock(page).locator(".dock-bubble").click()
        page.wait_for_timeout(1000)
        _dock(page).locator(".dock-close").click()
        page.wait_for_timeout(1000)
        assert not _dock(page).is_visible()
        page.goto(f"{examples_gui}/vsc_dpc?example=vsc_dpc_80v", wait_until="domcontentloaded")  # new content opens it again
        _dock(page).wait_for(state="visible", timeout=60000)
        _dock(page).locator(".dock-back").click()
        page.wait_for_url(re.compile(r"/assistant"), timeout=60000)
    finally:
        page.context.close()


def test_f5_dock_on_a_390px_screen_with_keyboard_and_reduced_motion(browser, examples_gui):
    page = _configured(examples_gui, browser, "dcdc_converters", "buck_default", width=390, reduced=True)
    try:
        panel = _dock(page).locator(".dock-panel")
        box = panel.bounding_box()
        assert box and box["x"] >= 0 and box["x"] + box["width"] <= 390, box
        assert panel.evaluate("e => getComputedStyle(e).transitionDuration").split(",")[0].strip() in ("0s", "0ms")
        _dock(page).locator(".dock-min").focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(800)
        assert _dock(page).locator(".dock-bubble").is_visible()
        page.keyboard.press("Enter")  # the bubble has the focus: Enter opens the panel again
        page.wait_for_timeout(800)
        assert panel.is_visible()
        _dock(page).locator(".dock-body").focus()
        page.keyboard.press("Escape")
        page.wait_for_timeout(800)
        assert _dock(page).locator(".dock-bubble").is_visible()
    finally:
        page.context.close()
