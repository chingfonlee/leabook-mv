"""Local GPU proxy test (RTX 3050 Laptop 4GB). torch/cupy NOT installed -> only ffmpeg cuda filters can be tried.
Static integer crop box (cuda filters cannot take per-frame sub-pixel EXTENT), so this is a throughput PROXY, not the same output as PIL transform.
usage: python -X utf8 gpu_proxy.py <image.webp> <tag>"""
import subprocess, sys, time, re
from pathlib import Path
import numpy as np
from PIL import Image
src, tag = sys.argv[1], sys.argv[2]; N = 120
out = Path(__file__).resolve().parent / "s9v" / f"gpu_{tag}"; out.mkdir(parents=True, exist_ok=True)
img = Image.open(src).convert("RGB"); bw, bh = img.size; ar = 1920 / 1080
fw, fh = (bw, int(bw / ar)) if bw / bh <= ar else (int(bh * ar), bh); x0, y0 = (bw - fw) // 2, (bh - fh) // 2
fw -= fw % 2; fh -= fh % 2
def ff(vf, n, extra=()):
    t = time.perf_counter(); r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", vf, "-frames:v", str(n), *extra], capture_output=True, text=True)
    return time.perf_counter() - t, r.returncode, r.stderr[-300:]
res = {}
base = f"crop={fw}:{fh}:{x0}:{y0},format=nv12"
# baseline: decode+crop+convert only (no GPU), 1 frame, to subtract
t1, rc1, e1 = ff(base, 1, ("-f", "null", "-")); print("setup (decode+crop+nv12, 1 frame):", round(t1, 2), rc1, e1)
for name, vf in (("cpu_swscale_bicubic", f"{base},loop=loop={N-1}:size=1,scale=1920:1080:flags=bicubic"),
                 ("cuda_scale_bicubic_with_upload+download", f"{base},loop=loop={N-1}:size=1,hwupload_cuda,scale_cuda=1920:1080:interp_algo=2,hwdownload,format=nv12"),
                 ("cuda_scale_lanczos_with_upload+download", f"{base},loop=loop={N-1}:size=1,hwupload_cuda,scale_cuda=1920:1080:interp_algo=4,hwdownload,format=nv12")):
    ts = []
    for _ in range(3):
        t, rc, e = ff(vf, N, ("-f", "null", "-")); ts.append(t)
        if rc: print(name, "rc", rc, e); break
    med = sorted(ts)[len(ts) // 2]
    res[name] = dict(total_s=med, ms_per_frame=(med - t1) / N * 1000, rc=rc, err=e if rc else "")
    print(name, [round(x, 2) for x in ts], f"median {med:.2f}s => {(med - t1) / N * 1000:.1f} ms/frame (setup {t1:.2f}s subtracted)", flush=True)
# quality of the static box: PIL transform vs ffmpeg cuda (single frame, rgb PNG)
pil = img.transform((1920, 1080), Image.EXTENT, (x0, y0, x0 + fw, y0 + fh), Image.BICUBIC); pil.save(out / "pil.png")
for name, vf in (("cuda_bicubic", f"{base},hwupload_cuda,scale_cuda=1920:1080:interp_algo=2,hwdownload,format=nv12,format=rgb24"),
                 ("cpu_swscale_bicubic", f"crop={fw}:{fh}:{x0}:{y0},scale=1920:1080:flags=bicubic")):
    t, rc, e = ff(vf, 1, (str(out / f"{name}.png"),));
    if rc: print(name, "rc", rc, e); continue
    A = np.asarray(pil).astype(np.float64); B = np.asarray(Image.open(out / f"{name}.png").convert("RGB")).astype(np.float64)
    mse = ((A - B) ** 2).mean(); ps = 10 * np.log10(255 ** 2 / mse)
    s = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out / "pil.png"), "-i", str(out / f"{name}.png"), "-lavfi", "ssim", "-f", "null", "-"], capture_output=True, text=True).stderr
    res[name + "_vs_pil"] = dict(psnr=ps, ssim=re.findall(r"All:(\S+)", s)[-1]); print(name, "vs PIL transform on same static box: PSNR %.1f SSIM %s" % (ps, res[name + "_vs_pil"]["ssim"]))
import json; (out / "results.json").write_text(json.dumps(res, indent=1))
