#!/usr/bin/env bash
# Apple SHARP (ml-sharp) on Colab L4. Model license: non-commercial research only -> internal comparison only.
#   bash sharp.sh install                # clone, venv (py3.13) from requirements.txt, checkpoint from Apple CDN
#   bash sharp.sh gsplat [WHEEL_DIR]     # install prebuilt gsplat wheel from WHEEL_DIR if present, else build one (sm_89)
#   bash sharp.sh test IMG               # predict + render -> /content/out/sharp/
NAME=sharp; . "$(dirname "$0")/common.sh"
V=/content/venv-sharp; R=/content/ml-sharp; CK=/content/models/sharp_2572gikvuh.pt
WD=${2:-/content/wheels}
CUDA128_PKGS="cuda-nvcc-12-8 cuda-cudart-dev-12-8 cuda-cccl-12-8 cuda-nvrtc-dev-12-8 cuda-nvtx-12-8 cuda-profiler-api-12-8 libcublas-dev-12-8 libcusparse-dev-12-8 libcusolver-dev-12-8 libcurand-dev-12-8"
case "${1:-install}" in
install)
  t=$(date +%s)
  [ -d $R ] || git clone -q https://github.com/apple/ml-sharp $R || fail "clone"
  rep sharp_commit "$(git -C $R rev-parse HEAD)"
  [ -x $V/bin/python ] || uv venv -q --python 3.13 $V || fail "uv venv"
  (cd $R && vpip $V -q -r requirements.txt) || fail "uv pip install -r requirements.txt"
  rep install_sec "$(since $t)"; rep venv_size "$(size $V)"
  t=$(date +%s); mkdir -p /content/models
  [ -f $CK ] || wget -q -O $CK https://ml-site.cdn-apple.com/models/sharp/sharp_2572gikvuh.pt || fail "checkpoint download"
  rep ckpt_sec "$(since $t)"; rep ckpt_size "$(size $CK)"; rep ckpt_sha256 "$(sha256sum $CK | cut -c1-64)"
  $V/bin/sharp --help > $OUT/sharp_help.txt 2>&1 || fail "sharp --help"
  done_ok ;;
gsplat)
  t=$(date +%s)
  whl=$(ls $WD/gsplat-1.5.3-*cp313*linux*.whl 2>/dev/null | head -1)
  if [ -n "$whl" ]; then
    step "install prebuilt $whl"
  else
    step "build gsplat 1.5.3 wheel for sm_89 (L4)"
    [ -d /content/gsplat-src ] || git clone -q --recursive --depth 1 --branch v1.5.3 https://github.com/nerfstudio-project/gsplat /content/gsplat-src || fail "gsplat clone"
    vpip $V -q pip wheel setuptools ninja || fail "build deps"
    # torch 2.8.0 is cu128 but Colab ships CUDA 13 -> build with a CUDA 12.8 toolkit from NVIDIA's apt repo
    [ -x /usr/local/cuda-12.8/bin/nvcc ] || DEBIAN_FRONTEND=noninteractive apt-get install -y -qq -o DPkg::Lock::Timeout=900 $CUDA128_PKGS >/dev/null || fail "apt cuda 12.8"
    export CUDA_HOME=/usr/local/cuda-12.8 PATH=/usr/local/cuda-12.8/bin:$PATH
    nvcc --version | tail -2
    (cd /content/gsplat-src && TORCH_CUDA_ARCH_LIST=8.9 MAX_JOBS=$(nproc) $V/bin/python -m pip wheel . --no-build-isolation --no-deps -w $WD) || fail "gsplat wheel build"
    whl=$(ls $WD/gsplat-1.5.3-*.whl | head -1)
    rep gsplat_build_sec "$(since $t)"
  fi
  vpip $V -q --reinstall --no-deps "$whl" || fail "gsplat wheel install"
  $V/bin/python -c "import gsplat, gsplat.cuda._backend as b; print('gsplat', gsplat.__version__, 'compiled backend', b._C is not None)" || fail "gsplat import"
  rep gsplat_wheel "$(basename $whl)"; rep gsplat_wheel_size "$(size $whl)"
  done_ok ;;
test)
  IMG=${2:-/content/test/test.png}
  rm -rf /content/test_sharp_in; mkdir -p /content/test_sharp_in; cp "$IMG" /content/test_sharp_in/
  t=$(date +%s)
  $V/bin/sharp predict -i /content/test_sharp_in -o $OUT/gaussians -c $CK --render || fail "sharp predict --render"
  rep test_sec "$(since $t)"
  ls -la $OUT/gaussians; find $OUT -name '*.mp4' | head
  [ -n "$(find $OUT -name '*.mp4' | head -1)" ] || fail "no render mp4"
  done_ok ;;
esac
