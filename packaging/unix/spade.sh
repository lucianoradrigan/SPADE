#!/bin/sh
# The `spade` command of the .deb: no argument starts the app; `spade doctor`, `spade mcp` ... as in a clone.
unset PYTHONHOME PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
exec /opt/spade/python/bin/python3.12 /opt/spade/SPADE/packaging/unix/launch.py "$@"
