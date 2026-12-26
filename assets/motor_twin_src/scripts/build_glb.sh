#!/bin/sh
# out/*.glb (Blender) -> glb/*.glb (deduplicated, quantized; no decoder needed in three.js)
set -e; cd "$(dirname "$0")"; mkdir -p glb
for m in ${*:-motor_industrial drive_vfd control_c2000 control_esp32s3}; do
  npx gltf-transform dedup out/$m.glb out/$m.tmp1.glb; npx gltf-transform weld out/$m.tmp1.glb out/$m.tmp2.glb
  npx gltf-transform quantize out/$m.tmp2.glb glb/$m.glb --quantize-position 14 --quantize-normal 10 --quantize-texcoord 12; rm out/$m.tmp?.glb
done
