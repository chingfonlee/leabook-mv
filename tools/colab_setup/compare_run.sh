#!/usr/bin/env bash
# DepthFlow + layered parallax for the 3 comparison shots (3.06 s @30fps, same size as the source png). Needs depthflow.sh/layers.sh install.
cd /content/colab_setup; export MPLBACKEND=Agg; mkdir -p /content/out/cmp
python3 - <<'PY'
import json
for k, v in json.load(open("compare_prompts.json")).items(): json.dump(v, open(f"compare_prompts_{k}.json", "w"))
PY
for k in p02 p07 p05; do
  s=$(date +%s); /content/venv-depthflow/bin/python -X utf8 compare_depthflow.py /content/compare/src/$k.png /content/out/cmp/${k}_depthflow.mp4 3.06 30 2>&1 | tail -3; echo "[time] depthflow $k $(( $(date +%s)-s ))s"
done
for k in p02 p07 p05; do
  s=$(date +%s); /content/venv-layers/bin/python -X utf8 compare_layers.py /content/compare/src/$k.png compare_prompts_$k.json /content/out/cmp/layers_$k 3.06 30 2>&1 | grep -v -i warn | tail -6; echo "[time] layers $k $(( $(date +%s)-s ))s"
  cp /content/out/cmp/layers_$k/layers.mp4 /content/out/cmp/${k}_layers.mp4
done
echo DF_LAYERS_DONE
