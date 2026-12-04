"""β12 driver: runs the real Claude Code TUI in a pseudo-terminal and lets an operator (the agent) type into it.
Commands are read from CMDS (one per line, appended): 'text:<s>' types s; 'key:<name>' sends a key (enter, esc,
up, down, left, right, tab, space, ctrl-c); 'quit'. The rendered screen is written to SCREEN every second and every
change is appended to LOG with a timestamp."""
import os
import sys
import time

import pexpect
import pyte

R = "/mnt/datos/spade/r1204"
CMDS, SCREEN, LOG = f"{R}/cmds.txt", f"{R}/screen.txt", f"{R}/logs/claude_b12_screens.log"
KEYS = {"enter": "\r", "esc": "\x1b", "up": "\x1b[A", "down": "\x1b[B", "right": "\x1b[C", "left": "\x1b[D",
        "tab": "\t", "btab": "\x1b[Z", "space": " ", "ctrl-c": "\x03", "bs": "\x7f"}
COLS, ROWS = 150, 60

open(CMDS, "w").close()
screen = pyte.Screen(COLS, ROWS)
stream = pyte.ByteStream(screen)
env = dict(os.environ, TERM="xterm-256color", COLUMNS=str(COLS), LINES=str(ROWS))
child = pexpect.spawn("claude", ["--mcp-config", f"{R}/mcp.json", "--strict-mcp-config", "--allowedTools", "mcp__spade", "--permission-mode", "default"],
                      cwd=f"{R}/session", env=env, dimensions=(ROWS, COLS))
done, last = 0, None
log = open(LOG, "a", encoding="utf-8")
while child.isalive():
    try:
        data = child.read_nonblocking(65536, timeout=0.5)
        stream.feed(data)
    except pexpect.TIMEOUT:
        pass
    except pexpect.EOF:
        break
    text = "\n".join(line.rstrip() for line in screen.display).rstrip()
    if text != last:
        last = text
        open(SCREEN, "w", encoding="utf-8").write(text + "\n")
        log.write(f"\n===== {time.strftime('%H:%M:%S')} =====\n{text}\n")
        log.flush()
    lines = open(CMDS, encoding="utf-8").read().splitlines()
    for cmd in lines[done:]:
        log.write(f"\n>>>>> {time.strftime('%H:%M:%S')} SEND {cmd}\n")
        if cmd == "quit":
            child.sendcontrol("c"); time.sleep(0.5); child.sendcontrol("c")
        elif cmd.startswith("text:"):
            child.send(cmd[5:])
        elif cmd.startswith("key:"):
            child.send(KEYS[cmd[4:]])
        time.sleep(0.3)
    done = len(lines)
log.write(f"\n===== exit {child.exitstatus} =====\n")
