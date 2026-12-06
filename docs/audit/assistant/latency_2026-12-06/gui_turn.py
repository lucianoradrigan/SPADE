"""GUI overhead of an assistant turn in a real browser: time from Enter to the reply bubble appearing, to the
'Answered in X s' caption appearing, against X (the agent's own wall time). Usage: <python-with-playwright> gui_turn.py <base_url> <out.json>"""
import json, re, sys, time
from playwright.sync_api import sync_playwright
base, out = sys.argv[1], sys.argv[2]
MSGS = ["Simulate the stock DC motor with a PI controller at 100 rad/s for 0.5 s.", "What is S-21 and which plants does it affect?"]
rows = []
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox"], executable_path="/usr/bin/google-chrome")
    page = b.new_context(viewport={"width": 1440, "height": 1300}).new_page()
    page.goto(base + "/", wait_until="domcontentloaded"); page.wait_for_timeout(4000)
    page.goto(base + "/assistant", wait_until="domcontentloaded")
    page.wait_for_selector("[data-testid='stChatInputTextArea'], textarea", timeout=90000); page.wait_for_timeout(3000)
    for text in MSGS:
        n0 = page.locator("[data-testid='stChatMessage']").count()
        c0 = page.get_by_text(re.compile(r"Answered in")).count()
        box = page.locator("[data-testid='stChatInputTextArea'], textarea").first
        box.fill(text); t0 = time.time(); box.press("Enter")
        t_bubble = t_caption = None
        while time.time() - t0 < 300:
            if t_bubble is None and page.locator("[data-testid='stChatMessage']").count() >= n0 + 2:
                t_bubble = time.time() - t0
            if page.get_by_text(re.compile(r"Answered in")).count() > c0:
                t_caption = time.time() - t0; break
            page.wait_for_timeout(100)
        cap = page.get_by_text(re.compile(r"Answered in")).last.inner_text()
        agent_s = float(re.search(r"Answered in ([\d.]+) s", cap).group(1))
        words = len(page.locator("[data-testid='stChatMessage']").last.inner_text().split())
        rows.append({"user": text, "agent_wall_s": agent_s, "bubble_s": t_bubble, "caption_s": t_caption,
                     "gui_overhead_s": round(t_caption - agent_s, 2) if t_caption else None, "words_in_last_message": words})
        print(rows[-1], flush=True)
        page.wait_for_timeout(3000)
    b.close()
json.dump(rows, open(out, "w"), indent=1)
