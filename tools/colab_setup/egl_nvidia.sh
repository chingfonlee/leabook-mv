#!/usr/bin/env bash
# Colab VMs expose the NVIDIA driver with capabilities compute,utility only: no libEGL_nvidia, so OpenGL falls back to Mesa llvmpipe
# (CPU). Fetch the user-space GL/EGL libs of the SAME driver version from NVIDIA's .run and register an EGL vendor file.
#   source egl_nvidia.sh   -> exports __EGL_VENDOR_LIBRARY_FILENAMES / LD_LIBRARY_PATH (idempotent)
V=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)
D=/content/nvegl; mkdir -p $D
if [ ! -f $D/libEGL_nvidia.so.$V ]; then
  (cd $D
  curl -sfL -o drv.run https://us.download.nvidia.com/XFree86/Linux-x86_64/$V/NVIDIA-Linux-x86_64-$V.run || curl -sfL -o drv.run https://download.nvidia.com/XFree86/Linux-x86_64/$V/NVIDIA-Linux-x86_64-$V.run || { echo "download driver run failed"; return 1 2>/dev/null || exit 1; }
  sh drv.run --extract-only --target $D/x >/dev/null 2>&1 || { echo "extract failed"; return 1 2>/dev/null || exit 1; }
  cp -a $D/x/libEGL_nvidia.so.$V $D/x/libGLX_nvidia.so.$V $D/x/libnvidia-eglcore.so.$V $D/x/libnvidia-glcore.so.$V $D/x/libnvidia-glsi.so.$V \
        $D/x/libnvidia-tls.so.$V $D/x/libnvidia-gpucomp.so.$V $D/x/libnvidia-glvkspirvcache.so.$V $D/ 2>/dev/null
  ln -sf libEGL_nvidia.so.$V $D/libEGL_nvidia.so.0; ln -sf libGLX_nvidia.so.$V $D/libGLX_nvidia.so.0
  rm -rf $D/x drv.run) || return 1 2>/dev/null || exit 1
fi
cat > $D/10_nvidia.json <<J
{"file_format_version":"1.0.0","ICD":{"library_path":"$D/libEGL_nvidia.so.0"}}
J
export __EGL_VENDOR_LIBRARY_FILENAMES=$D/10_nvidia.json
export LD_LIBRARY_PATH=$D:${LD_LIBRARY_PATH:-}
export NVIDIA_DRIVER_CAPABILITIES=all
ls $D
