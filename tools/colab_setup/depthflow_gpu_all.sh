#!/usr/bin/env bash
# One shot: install DepthFlow venv, NVIDIA EGL, render the 3 comparison shots at ssaa 2.0 (+ p07 1.5 speed ref) on the GPU.
H=/content/colab_setup; cd $H
bash depthflow.sh install > /content/df_install.log 2>&1 &
source /content/colab_setup/egl_nvidia.sh > /content/egl_setup.log 2>&1; wait
bash $H/gl_diag.sh 2>&1 | tail -2 > /content/gl_after.txt
bash $H/depthflow_gpu_run.sh > /content/gpu_run.log 2>&1
cd /content/out/gpu && tar czf /content/gpu.tgz * && sha256sum /content/gpu.tgz > /content/gpu.sha && echo ALL_GPU_DONE >> /content/gpu_run.log
