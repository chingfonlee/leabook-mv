#!/bin/bash
# Real-ESRGAN anime install + load check on a Colab T4. No image is processed.
# basicsr does not build on Colab's Python 3.13, so the model is loaded through spandrel (pure torch).
set -u
echo "== GPU"; nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
echo "== pip install spandrel"
# pinned 2026-11-28: the version that produced the existing _hires_stage outputs (Colab Python 3.13, torch 2.14.1+cu130)
pip install -q spandrel==0.4.2 2>&1 | tail -3
python -c "import spandrel, torch; print('spandrel', spandrel.__version__, 'torch', torch.__version__); assert spandrel.__version__ == '0.4.2', 'spandrel version drift'"
echo "== weights"
mkdir -p /content/weights
[ -s /content/weights/RealESRGAN_x4plus_anime_6B.pth ] || wget -q -O /content/weights/RealESRGAN_x4plus_anime_6B.pth \
  https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth
ls -l /content/weights
# verify the weights BEFORE torch loads them (a .pth is a pickle): expected sha256 is passed as $1 by upscale_book.py
GOT=$(sha256sum /content/weights/RealESRGAN_x4plus_anime_6B.pth | cut -d' ' -f1)
echo "sha256 $GOT"
if [ -z "${1:-}" ] || [ "$GOT" != "$1" ]; then
  echo "SHA256_MISMATCH got $GOT want ${1:-<none given>}: weights NOT loaded"
  rm -f /content/weights/RealESRGAN_x4plus_anime_6B.pth
  exit 1
fi
echo "SHA256_OK"
echo "== load model (no inference)"
python - <<'PY'
import torch
from spandrel import ModelLoader
d = ModelLoader().load_from_file("/content/weights/RealESRGAN_x4plus_anime_6B.pth")
print("architecture:", d.architecture.name, "scale:", d.scale, "in/out ch:", d.input_channels, d.output_channels)
d.cuda().eval().half()
print("half supported:", d.supports_half, "| vram used MB:", round(torch.cuda.memory_allocated() / 1e6))
print("REALESRGAN_LOAD_OK")
PY
