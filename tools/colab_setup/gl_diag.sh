#!/usr/bin/env bash
# Is DepthFlow rendering on the NVIDIA GPU (EGL) or on Mesa software (llvmpipe)?
echo "== nvidia-smi"; nvidia-smi --query-gpu=name,driver_version --format=csv,noheader
echo "== egl vendor files"; ls -la /usr/share/glvnd/egl_vendor.d/ 2>&1
echo "== libs"; ldconfig -p | grep -i "libEGL\|libGLX_nvidia\|libnvidia-egl\|libnvidia-glcore\|libOpenGL" | head -20
echo "== env"; env | grep -i "EGL\|WINDOW_BACKEND\|NVIDIA\|MESA\|LIBGL" 
echo "== moderngl egl context"
/content/venv-depthflow/bin/python - <<'PY'
import moderngl
for lib in (None,):
    try:
        ctx = moderngl.create_standalone_context(backend="egl")
        print("RENDERER:", ctx.info["GL_RENDERER"], "| VENDOR:", ctx.info["GL_VENDOR"], "| VERSION:", ctx.info["GL_VERSION"])
    except Exception as e: print("EGL context failed:", e)
PY
