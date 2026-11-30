"""Full-resolution depth maps for DepthFlow (Depth Anything V2 always predicts at ~518 px on the short side).

  python depth_hires.py IMG_DIR OUT_DIR [--method fusion] [--model small] [--size 1036]
  (IMG_DIR/shot_XX.png -> OUT_DIR/shot_XX.npy, float32 0..1, near = 1, SAME size as the image; drop-in for depthflow_depth.py)

Methods
  df518   : what DepthFlow does today (518 px map, blur 0.6 + 5 px max filter at 518), upsampled bicubic for comparison
  hires   : run the model at --size px (multiple of 14, e.g. 1036) instead of 518 -> finer edges, can lose global layout
  guided  : 518 prediction upsampled with a guided filter that snaps depth edges to the drawing's own edges (cheap)
  fusion  : low frequencies (overall layout) from the 518 pass + high frequencies (edges, small parts) from the --size
            pass, aligned by least squares, then guided-filtered. Simplified "boosting monocular depth" idea.
The DepthFlow post-process (light blur + max filter = foreground edges fattened so the background stretches, not the
subject) is applied at full resolution with the radius scaled to match, so the look stays the same, only sharper.
"""
import argparse, sys, time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, maximum_filter, uniform_filter

_CACHE = {}


def load(model="small"):
    if model not in _CACHE:
        import torch
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
        name = f"depth-anything/Depth-Anything-V2-{model}-hf"
        dev = torch.accelerator.current_accelerator() or "cpu"
        m = AutoModelForDepthEstimation.from_pretrained(name).to(dev).eval()
        _CACHE[model] = (AutoImageProcessor.from_pretrained(name), m, dev)
    return _CACHE[model]


def infer(rgb, size=518, model="small"):
    """Raw relative inverse depth (near = high) resized to the image size. size = short side fed to the network."""
    import torch
    proc, m, dev = load(model)
    inp = proc(images=rgb, return_tensors="pt", size={"height": size, "width": size})
    with torch.no_grad():
        d = m(**{k: v.to(dev) for k, v in inp.items()}).predicted_depth[0].float().cpu().numpy()
    h, w = rgb.shape[:2]
    return np.asarray(Image.fromarray(d).resize((w, h), Image.BICUBIC), dtype=np.float32)


def norm01(d):
    lo, hi = np.percentile(d, 0.5), np.percentile(d, 99.5)
    return np.clip((d - lo) / (hi - lo + 1e-6), 0, 1).astype(np.float32)


def guided(I, p, r, eps):
    """He et al. guided filter, grey guide. I, p float32 HxW in 0..1."""
    mI, mp = uniform_filter(I, 2 * r + 1), uniform_filter(p, 2 * r + 1)
    cov = uniform_filter(I * p, 2 * r + 1) - mI * mp
    var = uniform_filter(I * I, 2 * r + 1) - mI * mI
    a = cov / (var + eps)
    b = mp - a * mI
    return uniform_filter(a, 2 * r + 1) * I + uniform_filter(b, 2 * r + 1)


def post(d, scale):
    """DepthFlow's DepthAnythingV2._post (sigma 0.6, max 5 px at 518) scaled to this resolution."""
    k = max(3, int(round(5 * scale)) | 1)
    return maximum_filter(gaussian_filter(d, 0.6 * scale), size=k)


def estimate(rgb, method="fusion", model="small", size=1036):
    h, w = rgb.shape[:2]
    scale = min(h, w) / 518.0
    grey = (rgb.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)) / 255.0
    if method == "df518":                       # reproduce DepthFlow at 518, then just enlarge
        small = np.asarray(Image.fromarray(rgb).resize((int(round(w / scale)), 518) if h <= w else (518, int(round(h / scale))),
                                                        Image.LANCZOS))
        d = norm01(infer(small, 518, model))
        d = post(d, 1.0)
        return np.asarray(Image.fromarray(d).resize((w, h), Image.BICUBIC), dtype=np.float32).clip(0, 1)
    lo = norm01(infer(rgb, 518, model))
    if method == "guided":
        d = guided(grey, lo, r=max(2, int(4 * scale)), eps=1e-3)
    elif method == "hires":
        d = norm01(infer(rgb, size, model))
    elif method == "fusion":
        hi = infer(rgb, size, model)
        A = np.stack([hi.ravel(), np.ones(hi.size, np.float32)], 1)          # align hi to lo (scale + shift)
        s, t = np.linalg.lstsq(A, lo.ravel(), rcond=None)[0]
        hi = hi * s + t
        sig = 3.0 * scale                                                    # split frequency ~ one 518-px feature
        d = gaussian_filter(lo, sig) + (hi - gaussian_filter(hi, sig))
        d = guided(grey, norm01(d), r=max(2, int(2 * scale)), eps=2e-4)
    else:
        raise ValueError(method)
    return post(norm01(d), scale).clip(0, 1).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--method", default="fusion", choices=["df518", "hires", "guided", "fusion"])
    ap.add_argument("--model", default="small", choices=["small", "base", "large"])
    ap.add_argument("--size", type=int, default=1036, help="network short side for hires/fusion (multiple of 14)")
    a = ap.parse_args()
    src, dst = Path(a.src), Path(a.dst); dst.mkdir(parents=True, exist_ok=True)
    t0, n = time.time(), 0
    for f in sorted(src.glob("shot_*.png")):
        out = dst / (f.stem + ".npy")
        if out.exists():
            continue
        np.save(out, estimate(np.array(Image.open(f).convert("RGB")), a.method, a.model, a.size)); n += 1
    print(f"DEPTH_OK {n} maps in {time.time()-t0:.1f}s ({a.method}/{a.model}/{a.size})")


if __name__ == "__main__":
    sys.exit(main())
