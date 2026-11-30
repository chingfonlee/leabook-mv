"""Real-ESRGAN anime (via spandrel) on a Colab T4: upscale every image in IN_DIR into OUT_DIR.
Writes <name>_x4.png (native 4x) and <name>_x2.png (4x result Lanczos-downscaled to 2x).
Tiled with overlap so VRAM stays small. Prints UPSCALE_DONE n=<count> when finished."""
import sys, time, glob, os
import numpy as np, torch
from PIL import Image
from spandrel import ModelLoader

IN_DIR, OUT_DIR = sys.argv[1], sys.argv[2]
X2_ONLY = "--x2only" in sys.argv   # write only <name>.webp (lossless, model 4x downscaled to 2x)
X4_ONLY = "--x4only" in sys.argv   # write only <name>.webp (lossless 4x), skip files that already exist
TILE, PAD = 256, 16
os.makedirs(OUT_DIR, exist_ok=True)
d = ModelLoader().load_from_file("/content/weights/RealESRGAN_x4plus_anime_6B.pth")
model = d.cuda().eval().half()
S = d.scale


@torch.no_grad()
def up(im):
    a = torch.from_numpy(np.asarray(im.convert("RGB"))).permute(2, 0, 1).float().div(255)[None].cuda().half()
    _, _, h, w = a.shape
    out = torch.zeros(1, 3, h * S, w * S, device="cuda", dtype=torch.float16)
    for y in range(0, h, TILE):
        for x in range(0, w, TILE):
            y0, x0 = max(y - PAD, 0), max(x - PAD, 0)
            y1, x1 = min(y + TILE + PAD, h), min(x + TILE + PAD, w)
            t = model(a[:, :, y0:y1, x0:x1])
            cy, cx = (y - y0) * S, (x - x0) * S
            hh, ww = min(TILE, h - y) * S, min(TILE, w - x) * S
            out[:, :, y * S:y * S + hh, x * S:x * S + ww] = t[:, :, cy:cy + hh, cx:cx + ww]
    r = out[0].float().clamp(0, 1).mul(255).round().byte().permute(1, 2, 0).cpu().numpy()
    return Image.fromarray(r)


n = 0
for p in sorted(glob.glob(os.path.join(IN_DIR, "*"))):
    try:
        im = Image.open(p)
    except Exception:
        continue
    t0 = time.time()
    base = os.path.splitext(os.path.basename(p))[0]
    if (X4_ONLY or X2_ONLY) and os.path.exists(os.path.join(OUT_DIR, base + ".webp")):
        continue
    big = up(im)
    if X2_ONLY:
        big.resize((im.width * 2, im.height * 2), Image.LANCZOS).save(os.path.join(OUT_DIR, base + ".webp"), lossless=True, quality=100, method=3)
    elif X4_ONLY:
        big.save(os.path.join(OUT_DIR, base + ".webp"), lossless=True, quality=100, method=3)
    else:
        big.save(os.path.join(OUT_DIR, base + "_x4.png"))
        big.resize((im.width * 2, im.height * 2), Image.LANCZOS).save(os.path.join(OUT_DIR, base + "_x2.png"))
    print(f"{base}: {im.size} -> {big.size} in {time.time() - t0:.1f}s, peak VRAM {torch.cuda.max_memory_allocated() / 1e9:.2f} GB", flush=True)
    n += 1
print(f"UPSCALE_DONE n={n}")
