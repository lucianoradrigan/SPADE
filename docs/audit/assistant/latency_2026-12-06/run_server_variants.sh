#!/bin/bash
# For each server setting: start the private instance, run the 5 turns, stop it (only this instance's PID).
cd <SPADE-dev>
L=/mnt/datos/spade/r1206/latency
for spec in "default" "fa OLLAMA_FLASH_ATTENTION=1" "fa_q8 OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0"; do
  set -- $spec; name=$1; shift
  $L/serve.sh $name "$@" & SPID=$!
  until curl -s 127.0.0.1:11500/api/version >/dev/null; do sleep 1; done
  echo "== $name"
  LAT_BASE_URL=http://127.0.0.1:11500 timeout 1200 .venv/bin/python $L/measure.py $L/server_$name.json baseline 2>&1 | grep -E "^(config|objective|docs)"
  curl -s 127.0.0.1:11500/api/ps | head -c 400; echo
  for p in $(pgrep -f "^/usr/local/bin/ollama serve"); do grep -qz "OLLAMA_HOST=127.0.0.1:11500" /proc/$p/environ 2>/dev/null && kill -TERM $p; done
  wait $SPID 2>/dev/null; sleep 5
done
