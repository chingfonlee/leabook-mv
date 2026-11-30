#!/usr/bin/env bash
# DepthFlow 1.0.1 + Depth Anything V2 Small (Apache 2.0) on Colab L4.
#   bash depthflow.sh install          # venv /content/venv-depthflow
#   bash depthflow.sh test IMG [SEC]   # 2 s clip -> /content/out/depthflow/
NAME=depthflow; . "$(dirname "$0")/common.sh"
V=/content/venv-depthflow
case "${1:-install}" in
install)
  step "apt EGL/GL libs"
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq -o DPkg::Lock::Timeout=900 libegl1 libgl1 libglvnd0 >/dev/null 2>&1 || echo "apt warn"
  t=$(date +%s)
  [ -x $V/bin/python ] || uv venv -q --python 3.13 $V || fail "uv venv"
  # torch 2.8.0 = same wheel as SHARP/layers -> shared uv cache
  vpip $V -q depthflow==1.0.1 torch==2.8.0 torchvision==0.23.0 || fail "uv pip install"
  rep install_sec "$(since $t)"; rep venv_size "$(size $V)"
  $V/bin/python -c "import depthflow,torch;print('depthflow ok torch',torch.__version__,torch.cuda.is_available())" || fail "import"
  done_ok ;;
fast)   # NO venv: `pip install depthflow` straight into Colab's own python (torch/torchvision/transformers/torchaudio stay as shipped, ~16 small wheels, ~6 s).
        # (uv + --system-site-packages does NOT see system packages and re-downloads 5.6 GB torch of a different CUDA build -> torchaudio mismatch -> AutoImageProcessor import error.)
        # /content/venv-depthflow/bin/python is a symlink to the system python so every caller keeps the same interpreter path.
  t=$(date +%s)
  if ! ldconfig -p | grep -q 'libGL\.so\.1'; then
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq -o DPkg::Lock::Timeout=120 libegl1 libgl1 libglvnd0 >/dev/null 2>&1 || echo "apt warn"
  fi
  rep apt_sec "$(since $t)"; t=$(date +%s)
  pip install -q depthflow==1.0.1 || fail "pip install depthflow (fast)"
  rep pip_sec "$(since $t)"; t=$(date +%s)
  rm -rf $V; mkdir -p $V/bin; ln -s "$(command -v python3)" $V/bin/python
  $V/bin/python -c "import depthflow,torch,moderngl;from transformers import AutoImageProcessor;print('depthflow ok torch',torch.__version__,'cuda',torch.cuda.is_available())" || fail "import (fast)"
  rep import_sec "$(since $t)"
  done_ok ;;
test)
  IMG=${2:-/content/test/test.png}; SEC=${3:-2}
  t=$(date +%s)
  # DepthFlow downloads depth-anything/Depth-Anything-V2-Small-hf on first use
  $V/bin/python -X utf8 "$(dirname "$0")/depthflow_test.py" "$IMG" "$OUT/depthflow_test.mp4" "$SEC" || fail "render"
  rep test_sec "$(since $t)"; rep hf_cache_size "$(size ~/.cache/huggingface/hub/models--depth-anything--Depth-Anything-V2-Small-hf)"
  done_ok ;;
esac
