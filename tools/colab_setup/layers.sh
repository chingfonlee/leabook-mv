#!/usr/bin/env bash
# Japanese-style layer split: SAM2.1 (Apache 2.0) masks + Depth Anything V2 Small (Apache 2.0) to sort masks into
# fg / mid / bg, LaMa big-lama (Apache 2.0, via simple-lama-inpainting) to fill the background behind them.
#   bash layers.sh install
#   bash layers.sh test IMG     -> /content/out/layers/{layer_fg,layer_mid,layer_bg,layer_bg_raw,preview}.png
NAME=layers; . "$(dirname "$0")/common.sh"
V=/content/venv-layers; R=/content/sam2
case "${1:-install}" in
install)
  t=$(date +%s)
  [ -d $R ] || git clone -q https://github.com/facebookresearch/sam2 $R || fail "sam2 clone"
  rep sam2_commit "$(git -C $R rev-parse HEAD)"
  [ -x $V/bin/python ] || uv venv -q --python 3.13 $V || fail "uv venv"
  vpip $V -q torch==2.8.0 torchvision==0.23.0 "transformers<5" huggingface_hub setuptools wheel opencv-python-headless pillow numpy scipy || fail "base deps"
  # SAM2_BUILD_CUDA=0: skip the optional connected-components CUDA extension (only used for mask post-processing)
  (cd $R && SAM2_BUILD_CUDA=0 vpip $V -q --no-build-isolation -e .) || fail "sam2 install"
  # simple-lama-inpainting pins pillow<10 / numpy<2 (no py3.13 wheels); the code only needs torch+cv2+PIL
  vpip $V -q --no-deps simple-lama-inpainting || fail "simple-lama install"
  rep install_sec "$(since $t)"; rep venv_size "$(size $V)"
  $V/bin/python -c "import sam2, simple_lama_inpainting, torch; print('ok', torch.__version__)" || fail "import"
  done_ok ;;
test)
  IMG=${2:-/content/test/test.png}
  t=$(date +%s)
  $V/bin/python -X utf8 "$(dirname "$0")/layers_test.py" "$IMG" "$OUT" || fail "layers_test.py"
  rep test_sec "$(since $t)"
  rep model_size "$(size ~/.cache/huggingface/hub/models--facebook--sam2.1-hiera-large ~/.cache/huggingface/hub/models--depth-anything--Depth-Anything-V2-Small-hf ~/.cache/torch/hub/checkpoints/big-lama.pt)"
  done_ok ;;
esac
