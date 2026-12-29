#!/bin/bash
# Checks an installed SPADE as its user: check_installed.sh <the program that starts it>
# (/usr/bin/spade, or .../SPADE.app/Contents/MacOS/SPADE). Used by .github/workflows/installers.yml.
set -euo pipefail
SPADE="$1"; RUN=(); PY=/opt/spade/python/bin/python3.12
case "$SPADE" in *.app/*) RUN=(--run); PY="$(dirname "$SPADE")/../Resources/python/bin/python3.12";; esac
REPO="$("$SPADE" --prepare | tail -1)"
echo "user's copy: $REPO"
export PYTHONDONTWRITEBYTECODE=1
cd "$REPO"
PYTHONPATH=src "$PY" -c "import sys, driveflow, tensorflow, streamlit, fmpy; print(sys.executable, driveflow.__file__, 'tensorflow', tensorflow.__version__)"
"$SPADE" --version
PYTHONPATH=src "$PY" scripts/smoke_test.py
if ls data/fmu/*.fmu >/dev/null 2>&1; then
  PYTHONPATH=src "$PY" -c "from driveflow.envs.registry import make; e = make('SPADE/OmBuck-v0'); e.reset(seed=0); [e.step(e.action_space.sample()) for _ in range(50)]; print('OmBuck-v0 ok')"
else echo "no FMU for this computer"; fi
# in a terminal (pty), as a person opens it: without one, Streamlit's first-run question is never asked (AI-N95)
BROWSER=true "$PY" -c "import pty, sys; pty.spawn(sys.argv[1:])" "$SPADE" ${RUN[@]+"${RUN[@]}"} < /dev/null > "${TMPDIR:-/tmp}/spade_app.log" 2>&1 & APP=$!
ok=0; for _ in $(seq 90); do sleep 2; if "$PY" -c "import urllib.request as u; assert u.urlopen('http://localhost:8501/_stcore/health', timeout=2).read() == b'ok'" 2>/dev/null; then ok=1; break; fi; done
[ $ok = 1 ] || { cat "${TMPDIR:-/tmp}/spade_app.log"; echo "the app did not answer on :8501"; exit 1; }
echo "app answered on :8501"
kill -HUP $APP; wait $APP || true; sleep 3        # what closing the terminal window does
if "$PY" -c "import socket; s = socket.socket(); s.settimeout(2); raise SystemExit(s.connect_ex(('127.0.0.1', 8501)) != 0)"; then echo "the app is still running after the window was closed"; exit 1; fi
echo "closing the window stopped it"
