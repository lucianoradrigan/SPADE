"""T5 (round 2026-12-05): β11-local-proxy. Cloud mode of the Assistant page with the OpenAI-compatible provider pointed
at the LOCAL Ollama (no key, no cost), driven in a real Chromium (Playwright). A logging pass-through proxy sits between
SPADE and Ollama's /v1 endpoint so that the context the model receives can be checked (system prompt, AI-N50); it
forwards every byte unchanged and never logs the Authorization header's value.

    <python with playwright> t5_driver.py
"""
import http.client
import http.server
import json
import os
import re
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

B = Path("/mnt/datos/spade/r1205/b11")
DEV_PY = "<SPADE venv python>"
SRC = os.environ.get("T5_SRC", str(B / "wt" / "src"))
FAKE_KEY = "sk-test-FAKE-" + secrets.token_hex(12)
OUT = {"fake_key_shape": "sk-test-FAKE-<24 hex>", "steps": []}
PROXY_LOG = B / os.environ.get("T5_PROXYLOG", "proxy_requests.jsonl")


def step(name, ok, **kw):
    OUT["steps"].append({"step": name, "ok": bool(ok), **kw})
    print(("OK  " if ok else "FAIL") + " " + name, kw if kw else "", flush=True)


# ------------------------------------------------------------------ logging proxy to Ollama's OpenAI-compatible API
class Proxy(http.server.BaseHTTPRequestHandler):
    def _fwd(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        auth = self.headers.get("Authorization")
        rec = {"t": time.strftime("%H:%M:%S"), "method": method, "path": self.path,
               "authorization": ("Bearer <redacted, " + str(len(auth) - 7) + " chars>") if auth else None}
        if body and self.path.endswith("/chat/completions"):
            try:
                d = json.loads(body)
                sys_msg = next((m.get("content") for m in d.get("messages", []) if m.get("role") == "system"), "") or ""
                rec.update(model=d.get("model"), n_messages=len(d.get("messages", [])), n_tools=len(d.get("tools") or []),
                           system_first_200=sys_msg[:200], system_has_cloud_phrase="running on a cloud model (" in sys_msg,
                           system_has_local_phrase="running on a local model" in sys_msg)
            except Exception as exc:  # noqa: BLE001
                rec["parse_error"] = str(exc)
        c = http.client.HTTPConnection("127.0.0.1", 11434, timeout=900)
        hdrs = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length")}
        c.request(method, self.path, body=body, headers=hdrs)
        r = c.getresponse()
        data = r.read()
        rec["status"] = r.status
        if self.path.endswith("/chat/completions") and r.status == 200:
            try:
                rec["usage"] = json.loads(data).get("usage")
            except Exception:  # noqa: BLE001
                pass
        with PROXY_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._fwd("GET")

    def do_POST(self):
        self._fwd("POST")

    def log_message(self, *a):
        pass


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def settle(page, timeout=600):
    page.wait_for_selector("[data-testid='stApp']", timeout=90000)
    page.wait_for_timeout(1000)
    t0, quiet = time.time(), 0.0
    while time.time() - t0 < timeout:
        busy = page.locator("[data-testid='stStatusWidget']").count() > 0 or page.locator("[data-testid='stSpinner']").count() > 0
        quiet = 0.0 if busy else quiet + 0.5
        if quiet >= 3.0:
            return
        page.wait_for_timeout(500)


def main_text(page):
    return page.locator("[data-testid='stMain']").first.inner_text()


def chat(page, text, until, timeout=900):
    n0 = main_text(page).count("Answered in")
    box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
    box.fill(text)
    box.press("Enter")
    t0 = time.time()
    while time.time() - t0 < timeout:
        page.wait_for_timeout(2000)
        t = main_text(page)
        if t.count("Answered in") > n0 or "Assistant unavailable" in t or "provider refused" in t:
            break
    page.wait_for_timeout(3000)
    return time.time() - t0


def ps():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=5) as r:
            m = (json.loads(r.read()).get("models") or [])
        return [{"name": x.get("name"), "size": x.get("size"), "size_vram": x.get("size_vram"), "context_length": x.get("context_length")} for x in m]
    except Exception as exc:  # noqa: BLE001
        return str(exc)


def main():
    PROXY_LOG.unlink(missing_ok=True)
    pport = free_port()
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", pport), Proxy)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{pport}/v1"
    OUT["endpoint"] = {"spade_base_url": base_url, "forwards_to": "http://127.0.0.1:11434/v1 (the local Ollama, unchanged)"}
    gport = free_port()
    env = {**os.environ, "PYTHONPATH": SRC, "SPADE_WORKSPACE": str(B / os.environ.get("T5_WS", "ws")), "OPENAI_COMPATIBLE_API_KEY": FAKE_KEY, "TF_CPP_MIN_LOG_LEVEL": "3"}
    log = open(B / os.environ.get("T5_GUILOG", "gui.log"), "w", encoding="utf-8")
    gui = subprocess.Popen([DEV_PY, "-m", "driveflow.spade_cli", "gui", "--port", str(gport)], env=env, stdout=log, stderr=subprocess.STDOUT, cwd=str(B / "wt"))
    base = f"http://127.0.0.1:{gport}"
    for _ in range(240):
        try:
            urllib.request.urlopen(base + "/_stcore/health", timeout=2)
            break
        except OSError:
            time.sleep(1)
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    page = br.new_context(viewport={"width": 1440, "height": 1600}).new_page()
    page.set_default_timeout(120000)
    try:
        page.goto(base + "/", wait_until="domcontentloaded"); settle(page)
        page.goto(base + "/assistant", wait_until="domcontentloaded"); settle(page)
        page.wait_for_selector(".rad-root", state="attached", timeout=120000)
        t = main_text(page)
        step("default is the local model", "Local model" in t and "CLOUD MODE ·" not in t)
        page.get_by_text("Language model: local (Ollama)").first.click(); page.wait_for_timeout(1500)
        page.locator("[data-testid='stSelectbox']").first.click(); page.wait_for_timeout(1000)
        page.get_by_role("option").filter(has_text="OpenAI-compatible endpoint").first.click(); settle(page)
        page.get_by_label("Model name (as the endpoint names it)").fill("qwen3.5:9b"); page.keyboard.press("Enter"); settle(page)
        page.get_by_label("Base URL of the endpoint").fill(base_url); page.keyboard.press("Enter"); settle(page)
        t = main_text(page)
        step("key from the environment is shown masked only", "API key: from the environment (OPENAI_COMPATIBLE_API_KEY)" in t and FAKE_KEY not in page.content())
        notice = next((ln for ln in t.splitlines() if ln.startswith("CLOUD MODE —")), "")
        step("cloud notice shown before confirming, mode not active yet", bool(notice) and "CLOUD MODE ·" not in t, notice=notice)
        page.screenshot(path=str(B / os.environ.get("T5_SHOTS", "shots") / "1_notice.png"), full_page=True)
        page.get_by_role("button", name="I understand: use cloud mode for this session").click(); settle(page)
        t = main_text(page)
        badge = next((ln for ln in t.splitlines() if "CLOUD MODE ·" in ln), "")
        step("permanent badge after confirming", "☁ CLOUD MODE · OpenAI-compatible endpoint" in t and "qwen3.5:9b" in badge, badge=badge)
        page.screenshot(path=str(B / os.environ.get("T5_SHOTS", "shots") / "2_badge.png"), full_page=True)

        # --- BETA_TESTING task 4 (configuration mode) ---------------------------------------------------------
        wall = chat(page, "Run the standard DC motor with a PI controller at 120 rad/s for 0.3 s", ["Proposal:", "?"])
        t = main_text(page)
        for follow in ("yes, propose it", "Use plant dc_perm_ex_v2 with a PI controller, speed reference 120 rad/s, duration 0.3 s, stock motor values. Propose it now.",
                       "Call propose_experiments now."):
            if "Proposal:" in t:
                break
            wall += chat(page, follow, ["Proposal:"])  # BETA_TESTING: answer the assistant's question in the chat
            t = main_text(page)
        step("task 4: a proposal in cloud mode", "Proposal:" in t, seconds=round(wall, 1), ollama_ps=ps())
        cap = [ln for ln in t.splitlines() if ln.startswith("Answered in")]
        step("tokens and cost caption without an invented price", bool(cap) and "cloud: openai_compatible/qwen3.5:9b" in cap[-1] and "cost unknown (no price for this model)" in cap[-1] and "$" not in cap[-1], caption=cap[-1] if cap else None)
        step("still the badge, no 'local' claim", "☁ CLOUD MODE" in t and "runs on this machine" not in t and "· local model" not in t)
        page.screenshot(path=str(B / os.environ.get("T5_SHOTS", "shots") / "3_task4_proposal.png"), full_page=True)
        run = page.get_by_role("button", name="Run", exact=True)
        step("Run enabled after the proposal", run.count() > 0 and run.first.is_enabled())
        if run.count() and run.first.is_enabled():
            run.first.click(); settle(page)
            t0 = time.time()
            while time.time() - t0 < 600 and page.locator("[data-testid='stStatusWidget']").count() > 0:
                page.wait_for_timeout(2000)
            settle(page)
        page.screenshot(path=str(B / os.environ.get("T5_SHOTS", "shots") / "4_task4_launched.png"), full_page=True)

        # --- BETA_TESTING task 5 (objective mode) ---------------------------------------------------------------
        wall = chat(page, "I want the DC motor's speed overshoot below 4 %; tune the PI", ["Tuning proposal", "?"])
        t = main_text(page)
        for follow in ("yes, propose it", "Tune the speed PI of dc_perm_ex_v2: overshoot below 4 %, default algorithm and budget. Propose the tuning now."):
            if "Tuning proposal" in t:
                break
            wall += chat(page, follow, ["Tuning proposal"])
            t = main_text(page)
        step("task 5: a tuning proposal in cloud mode (records whether it came)", "Tuning proposal" in t, seconds=round(wall, 1))
        page.screenshot(path=str(B / os.environ.get("T5_SHOTS", "shots") / "5_task5.png"), full_page=True)
        OUT["page_has_fake_key"] = FAKE_KEY in page.content()
    finally:
        page.context.close()
    # --- run the queued job(s) once, then the origin label in Experiment Runs ---------------------------------
    w = subprocess.run([DEV_PY, "-m", "driveflow.jobs.worker", "serve", "--once"], env=env, capture_output=True, text=True, timeout=1800, cwd=str(B / "wt"))
    OUT["worker"] = (w.stdout + w.stderr)[-800:]
    page = br.new_context(viewport={"width": 1440, "height": 1600}).new_page()
    page.set_default_timeout(120000)
    page.goto(base + "/experiment_runs", wait_until="domcontentloaded"); settle(page)
    t = main_text(page)
    step("origin label of the confirmed run", "SIMULATED · AI-PLANNED (cloud: openai_compatible/qwen3.5:9b)" in t)
    page.screenshot(path=str(B / os.environ.get("T5_SHOTS", "shots") / "6_experiment_runs.png"), full_page=True)
    OUT["experiment_runs_has_fake_key"] = FAKE_KEY in page.content()
    page.context.close(); br.close(); pw.stop()
    gui.terminate(); gui.wait(timeout=30); srv.shutdown()
    # --- the fake key is nowhere in what SPADE wrote --------------------------------------------------------------
    hits = []
    for root in (B / os.environ.get("T5_WS", "ws"), Path(SRC).parent):
        for p in root.rglob("*"):
            if p.is_file() and p.stat().st_size < 50_000_000:
                try:
                    if FAKE_KEY.encode() in p.read_bytes():
                        hits.append(str(p))
                except OSError:
                    pass
    for p in (B / os.environ.get("T5_GUILOG", "gui.log"), PROXY_LOG):
        if FAKE_KEY in p.read_text(encoding="utf-8", errors="replace"):
            hits.append(str(p))
    step("the fake key is in no file SPADE wrote (workspace, checkout, GUI log) nor in the page", not hits and not OUT.get("page_has_fake_key") and not OUT.get("experiment_runs_has_fake_key"), hits=hits)
    reqs = [json.loads(l) for l in PROXY_LOG.read_text(encoding="utf-8").splitlines()]
    chats = [r for r in reqs if r.get("path", "").endswith("/chat/completions")]
    step("AI-N50: the model received the cloud phrase, never the local one", bool(chats) and all(r.get("system_has_cloud_phrase") and not r.get("system_has_local_phrase") for r in chats),
         n_calls=len(chats), first_200=chats[0].get("system_first_200") if chats else None)
    OUT["proxy_summary"] = {"requests": len(reqs), "chat_calls": len(chats), "statuses": sorted({r.get("status") for r in reqs}),
                            "authorization_sent": sorted({str(r.get("authorization"))[:30] for r in chats}),
                            "tokens": [r.get("usage") for r in chats]}
    (B / os.environ.get("T5_RESULT", "t5_result.json")).write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in OUT.items() if k != "steps"}, indent=1)[:2000])


if __name__ == "__main__":
    main()
