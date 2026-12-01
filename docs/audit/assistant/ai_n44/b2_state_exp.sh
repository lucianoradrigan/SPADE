#!/bin/bash
# AI-N44 B2, post-hoc: does the outcome of m03 depend on the commit or on the server's state? Same payloads (verified).
PY=~/post_doc/plataform_proposed/SPADE-dev/.venv/bin/python; B=/mnt/datos/spade/r1201/b
unload() { curl -s 127.0.0.1:11434/api/generate -d '{"model":"qwen3.5:9b","keep_alive":0}' >/dev/null; sleep 3; }
for w in f113 dev f113 dev; do
  cd $B/wt_$w; unload; n=$((n+1))
  PYTHONPATH=src:. TF_CPP_MIN_LOG_LEVEL=3 $PY $B/b1_driver.py $B/exp_cold_m03_${w}_$n.json m03 1,2,3 2>/dev/null | grep seed
  echo "== cold m03 alone, $w, rep $n"
done
for w in f113 dev; do
  cd $B/wt_$w; unload
  PYTHONPATH=src:. TF_CPP_MIN_LOG_LEVEL=3 $PY $B/b1_driver.py $B/exp_seq_${w}.json i01,i05,m02,m03,m04 1 2>/dev/null | grep seed
  echo "== cold B1-like sequence (seed 1), $w"
done
echo EXPDONE
