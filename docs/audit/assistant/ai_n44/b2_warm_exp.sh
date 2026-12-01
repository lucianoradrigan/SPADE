#!/bin/bash
# AI-N44 B2, post-hoc: warm the server with B1's sequence on dev (seeds 0-2), then F1.13's code on m03 (seeds 1-3), no reload.
PY=~/post_doc/plataform_proposed/SPADE-dev/.venv/bin/python; B=/mnt/datos/spade/r1201/b
cd $B/wt_dev && PYTHONPATH=src:. TF_CPP_MIN_LOG_LEVEL=3 $PY $B/b1_driver.py $B/exp_warmup_dev.json i01,i05,m02,m03,m04 0,1,2 >/dev/null 2>&1
cd $B/wt_f113 && PYTHONPATH=src:. TF_CPP_MIN_LOG_LEVEL=3 $PY $B/b1_driver.py $B/exp_warm_m03_f113.json m03 1,2,3 >/dev/null 2>&1
echo WARMDONE
