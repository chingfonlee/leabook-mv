"""Japanese-style layered parallax with SAM2 box prompts (people stay whole in one layer).
usage: compare_layers.py IMG PROMPTS.json OUT_DIR SEC FPS
PROMPTS.json: {"fg": [[x0,y0,x1,y1],...], "mid": [[...]]}  boxes in image pixels; everything else = bg.
fg = union of fg masks; mid = union of mid masks minus fg; bg = rest. LaMa (Apache 2.0) fills what is hidden.
Camera = same vertical drift + light dolly-in as the DepthFlow clip; layers move by different amounts."""
import sys, json, time, subprocess
from pathlib import Path
import numpy as np, torch, cv2
from PIL import Image

img_path, prm, out, sec, fps = sys.argv[1], json.load(open(sys.argv[2])), Path(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
out.mkdir(parents=True, exist_ok=True)
img = Image.open(img_path).convert("RGB"); rgb = np.array(img); H, W = rgb.shape[:2]

t = time.time()
from sam2.sam2_image_predictor import SAM2ImagePredictor
pred = SAM2ImagePredictor.from_pretrained("facebook/sam2.1-hiera-large", device="cuda")


def union(boxes):
    m = np.zeros((H, W), bool)
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        pred.set_image(rgb)
        for b in boxes:
            ms, sc, _ = pred.predict(box=np.array(b, np.float32), multimask_output=False)
            m |= ms[0].astype(bool)
    return m


fg = union(prm["fg"]); mid = union(prm.get("mid", [])) & ~fg
print(f"sam2 {time.time()-t:.1f}s fg={fg.mean():.2f} mid={mid.mean():.2f}", flush=True)


def clean(m):   # close pin-holes
    return cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)).astype(bool)


fg = clean(fg); mid = clean(mid) & ~fg
k = lambda n: np.ones((n, n), np.uint8)

t = time.time()
from simple_lama_inpainting import SimpleLama
lama = SimpleLama()


def fill(image, hole):
    return np.array(lama(Image.fromarray(image), Image.fromarray(hole.astype(np.uint8) * 255)).crop((0, 0, W, H)).convert("RGB"))


both = cv2.dilate((fg | mid).astype(np.uint8), k(31)) > 0
bg = fill(rgb, both)                                   # bg layer: people and mid objects removed
mid_rgb = fill(rgb, cv2.dilate(fg.astype(np.uint8), k(21)) > 0) if mid.any() else rgb   # mid layer with people removed
mid_alpha = (mid | (fg & (cv2.dilate(mid.astype(np.uint8), k(41)) > 0))) if mid.any() else mid
fg_alpha = cv2.GaussianBlur(fg.astype(np.float32), (3, 3), 0)
print(f"lama {time.time()-t:.1f}s", flush=True)
for n, a in (("bg", bg), ("mid", mid_rgb), ("fg", rgb)):
    Image.fromarray(a).save(out / f"layer_{n}_rgb.png")
Image.fromarray((fg * 255).astype(np.uint8)).save(out / "mask_fg.png")
Image.fromarray((mid * 255).astype(np.uint8)).save(out / "mask_mid.png")
ov = (0.55 * rgb + 0.45 * np.where(fg[..., None], [220, 40, 40], np.where(mid[..., None], [40, 200, 40], [60, 60, 220]))).astype(np.uint8)
Image.fromarray(np.concatenate([rgb, ov, bg], 1)).save(out / "preview.png")

layers = [(bg.astype(np.float32), np.ones((H, W), np.float32), 3.0),
          (mid_rgb.astype(np.float32), cv2.GaussianBlur(mid_alpha.astype(np.float32), (3, 3), 0), 9.0),
          (rgb.astype(np.float32), fg_alpha, 16.0)]
layers = [(c * a[..., None], a, amp) for c, a, amp in layers]           # premultiplied
N = int(round(sec * fps))
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                       "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(out / "layers.mp4")], stdin=subprocess.PIPE)
t = time.time()
for i in range(N):
    u = i / max(N - 1, 1); p = -1 + 2 * u; s = 1.06 + 0.03 * u        # headroom so no edge shows
    acc = np.zeros((H, W, 3), np.float32)
    for c, a, amp in layers:
        M = np.float32([[s, 0, (1 - s) * W / 2], [0, s, (1 - s) * H / 2 + amp * p]])
        cw = cv2.warpAffine(c, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        aw = cv2.warpAffine(a, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        acc = cw + acc * (1 - aw[..., None])
    ff.stdin.write(np.clip(acc, 0, 255).astype(np.uint8).tobytes())
ff.stdin.close(); ff.wait()
print(f"render {N} frames {time.time()-t:.1f}s")
print("LAYERS_OK", out / "layers.mp4")
