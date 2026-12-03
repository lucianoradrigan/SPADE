#!/bin/bash
# AI-N48 block B: 3 fresh sessions of a user-level ollama serve (port 11600, same pinned model files), m03 x 10 seeds per
# block, F1.13 and dev interleaved (order alternated), warm and cold (unload before each conversation) blocks; in
# session 3 also a partial-offload experiment (num_gpu 16, dev). The model is unloaded with keep_alive=0 between blocks.
PY=~/post_doc/plataform_proposed/SPADE-dev/.venv/bin/python; B=/mnt/datos/spade/r1202/b; PORT=11600; SEEDS=1,2,3,4,5,6,7,8,9,10
export TF_CPP_MIN_LOG_LEVEL=3 OLLAMA_HOST=127.0.0.1:$PORT
unload() { curl -s 127.0.0.1:$PORT/api/generate -d '{"model":"qwen3.5:9b","keep_alive":0}' >/dev/null; sleep 3; }
block() { # session label commit mode [num_gpu]
  local wt=$B/wt_$3; ( cd $wt && PYTHONPATH=src:. $PY $B/n48_driver.py $B/s$1_$2.json $SEEDS $4 $5 ) >> $B/n48_progress.log 2>&1; unload; }
for S in 1 2 3; do
  echo "== session $S start $(date +%T)" >> $B/n48_progress.log
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader > $B/s${S}_gpu_apps_start.txt
  OLLAMA_HOST=127.0.0.1:$PORT OLLAMA_MODELS=/mnt/datos/spade/r1201/c4/models nohup ollama serve > $B/s${S}_serve.log 2>&1 & SP=$!
  sleep 5; curl -s 127.0.0.1:$PORT/api/version > $B/s${S}_version.json
  if [ $S = 2 ]; then O="dev f113"; else O="f113 dev"; fi
  for C in $O; do block $S ${C}_warm $C warm; done
  for C in $O; do block $S ${C}_cold $C cold; done
  if [ $S = 3 ]; then block $S dev_partial16 dev warm 16; fi
  kill $SP; wait $SP 2>/dev/null; sleep 3
  echo "== session $S end $(date +%T)" >> $B/n48_progress.log
done
echo N48DONE >> $B/n48_progress.log
