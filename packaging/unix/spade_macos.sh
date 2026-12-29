#!/bin/bash
# SPADE.app: opens a Terminal window that runs SPADE (closing it stops SPADE). With an argument it runs here, without
# Terminal: `SPADE.app/Contents/MacOS/SPADE --run`, `... doctor`.
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
if [ $# -gt 0 ]; then
  [ "$1" = "--run" ] && shift
  unset PYTHONHOME PYTHONPATH
  export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
  exec "$RES/python/bin/python3.12" "$RES/SPADE/packaging/unix/launch.py" "$@"
fi
HOME_DIR="$HOME/Library/Application Support/SPADE"
mkdir -p "$HOME_DIR"
printf '#!/bin/bash\nclear\nexec %q --run\n' "$RES/../MacOS/SPADE" > "$HOME_DIR/SPADE.command"
chmod +x "$HOME_DIR/SPADE.command"
exec /usr/bin/open -a Terminal "$HOME_DIR/SPADE.command"
