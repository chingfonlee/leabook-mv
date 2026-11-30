#!/usr/bin/env bash
# DepthFlow for a whole book on the L4 GPU (EGL). Run via tools/colab_depthflow_book.py (or by hand):
#   bash /content/colab_setup/depthflow_book.sh prep      # depthflow venv + NVIDIA EGL, verifies the GL renderer is the GPU
#   bash /content/colab_setup/depthflow_book.sh run       # every row of /content/book/jobs.tsv -> /content/deliver/depth/shot_XX.mp4
# run = depth maps once (model loaded once) -> PAR parallel clean render processes -> <=20 MB packs (deliver/pack_NN.tgz + packs.txt)
# jobs.tsv columns: idx  image  dur  fps  dx  dy  zin  ssaa  strength     (skip-existing, 2 tries per shot)
# Logs end with ALL_DONE (ok) or FAILED ... (stop). Per shot: "[done] NN <seconds>s".
H=/content/colab_setup
case "${1:-run}" in
prep)
  NAME=depthflow; . $H/common.sh
  # both start at once; each logs its own seconds so the next optimisation is chosen from numbers, not guesses
  ( ts=$(date +%s); { bash $H/depthflow.sh fast || { echo "fast install failed -> full venv"; bash $H/depthflow.sh install; }; } > /content/df_install.log 2>&1
    echo "[prep-time] depthflow env $(( $(date +%s)-ts ))s" >> /content/prep_times.log ) & IP=$!
  ts=$(date +%s); ( . $H/egl_nvidia.sh ) > /content/egl_setup.log 2>&1 || fail "egl setup (see /content/egl_setup.log)"
  echo "[prep-time] egl libs $(( $(date +%s)-ts ))s" >> /content/prep_times.log
  wait $IP; tail -n1 /content/df_install.log | grep -q ALL_DONE || { tail -n5 /content/df_install.log; fail "depthflow install"; }
  ts=$(date +%s); . $H/egl_nvidia.sh >/dev/null 2>&1
  R=$(/content/venv-depthflow/bin/python - <<'PY'
import moderngl
print(moderngl.create_standalone_context(backend="egl").info["GL_RENDERER"])
PY
)
  echo "[prep-time] gl check $(( $(date +%s)-ts ))s" >> /content/prep_times.log; cat /content/prep_times.log
  echo "GL renderer: $R"; rep gl_renderer "$R"
  case "$R" in *llvmpipe*|*Mesa*) fail "OpenGL is software (llvmpipe) - NVIDIA EGL not active" ;; esac
  done_ok ;;
run)
  . $H/egl_nvidia.sh >/dev/null 2>&1
  [ -s /content/book/jobs.tsv ] || { echo "FAILED jobs.tsv missing/empty (upload broken)"; exit 1; }
  exec python3 -u $H/depthflow_run.py ;;
esac
