#!/usr/bin/env bash
# DepthFlow on the NVIDIA GPU via EGL, ssaa 2.0, for the 3 comparison shots (+ p07 at ssaa 1.5 for a speed reference).
source /content/colab_setup/egl_nvidia.sh >/dev/null
cd /content/colab_setup; mkdir -p /content/out/gpu
run() { k=$1; s=$2; t=$(date +%s.%N); /content/venv-depthflow/bin/python -X utf8 compare_depthflow.py /content/compare/src/$k.png /content/out/gpu/${k}_depthflow_ssaa$s.mp4 3.06 30 $s 2>&1 | grep -a "Stats\|DEPTHFLOW_OK\|Error\|Traceback"; echo "[time] depthflow $k ssaa=$s $(echo "$(date +%s.%N)-$t" | bc)s"; }
for k in p02 p07 p05; do run $k 2.0; done
run p07 1.5
nvidia-smi --query-gpu=name --format=csv,noheader
echo GPU_RUN_DONE
